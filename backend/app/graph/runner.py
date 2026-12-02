"""Compilação com PostgresSaver e funções de start/resume."""

import logging
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from langgraph.types import Command
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy import select

from app import events
from app.config import settings
from app.db import SessionLocal
from app.domain.status import transition
from app.graph import builder
from app.models import Decision, Invoice, utcnow

graph = None
pool: ConnectionPool | None = None
# Duas BackgroundTasks no primeiro uso poderiam criar dois pools/grafos.
_init_lock = threading.Lock()
logger = logging.getLogger("app.runner")

# Caminhos absolutos (Windows ou POSIX) não devem vazar para o frontend.
_PATH_RE = re.compile(r"(?:[A-Za-z]:\\[^\s'\"]+|/(?:[^\s'\"]+/)+[^\s'\"]+)")

# Uma decisão "em voo" pode ser reclamada por outro worker depois deste tempo
# (ex.: processo morreu entre reclamar e aplicar). Evita retomada dupla.
DECISION_CLAIM_TIMEOUT = timedelta(minutes=10)


def init_graph() -> None:
    """Chamado no startup: cria o pool, roda setup() e compila o grafo."""
    global graph, pool
    if graph is not None:  # double-check fora do lock: caminho rápido
        return
    with _init_lock:
        if graph is not None:
            return
        pool = ConnectionPool(
            conninfo=settings.checkpoint_database_url,
            kwargs={
                "autocommit": True,
                "prepare_threshold": 0,
                "row_factory": dict_row,
            },
            open=True,
        )
        from langgraph.checkpoint.postgres import PostgresSaver

        checkpointer = PostgresSaver(pool)
        checkpointer.setup()  # cria as tabelas de checkpoints
        graph = builder.builder.compile(checkpointer=checkpointer)


def close_graph() -> None:
    global graph, pool
    with _init_lock:
        if pool is not None:
            pool.close()
            pool = None
        graph = None


def config_for(invoice_id: str) -> dict[str, Any]:
    return {
        "configurable": {"thread_id": str(invoice_id)},
        "recursion_limit": 50,
    }


def _public_error(exc: Exception) -> str:
    """Mensagem de negócio para o frontend: sem traceback nem caminho interno."""
    text = " ".join(str(exc).split())
    text = _PATH_RE.sub("<caminho interno>", text)
    return (text or "Erro inesperado no processamento.")[:500]


def _fail(invoice_id: str, exc: Exception, origin: str) -> None:
    # Detalhes completos ficam no log do servidor, nunca na API/linha do tempo.
    logger.exception(
        "Falha no processamento da nota %s (%s)", invoice_id, origin
    )
    error_message = _public_error(exc)
    events.log(
        invoice_id,
        origin,
        "error",
        f"Falha na execução: {error_message}",
        {"error_type": type(exc).__name__},
    )
    events.set_status(invoice_id, "FAILED", error_message=error_message)


def start_run(invoice_id: str) -> None:
    """Inicia o grafo. Chamado por BackgroundTasks ou pelo CLI."""
    init_graph()
    try:
        events.set_status(invoice_id, "PROCESSING")
        graph.invoke(
            {"invoice_id": str(invoice_id), "extraction_attempts": 0},
            config_for(invoice_id),
        )
    except Exception as exc:  # não deixa a nota presa em PROCESSING
        _fail(invoice_id, exc, "runner.start_run")


def _claim_decision(decision_id: str) -> dict | None:
    """Reclama uma decisão ainda não aplicada (outbox), de forma atômica.

    Devolve o payload ou None se a decisão já foi aplicada ou outro worker a
    reclamou recentemente. `SKIP LOCKED` + `claimed_at` evitam aplicação dupla
    mesmo com processos concorrentes.
    """
    with SessionLocal() as session:
        decision = session.scalar(
            select(Decision)
            .where(Decision.id == uuid.UUID(str(decision_id)))
            .with_for_update(skip_locked=True)
        )
        if decision is None or decision.applied_at is not None:
            return None
        now = utcnow()
        if decision.claimed_at is not None and decision.claimed_at > now - DECISION_CLAIM_TIMEOUT:
            return None
        decision.claimed_at = now
        session.commit()
        return decision.payload or {}


def _finish_decision(decision_id: str, error: str | None = None) -> None:
    """Marca a decisão como aplicada (sucesso) ou registra o erro."""
    with SessionLocal() as session:
        decision = session.get(Decision, uuid.UUID(str(decision_id)))
        if decision is None:
            return
        now = utcnow()
        if error is None:
            decision.applied_at = now
            decision.applied_error = None
        else:
            decision.applied_error = error[:1000]
        decision.claimed_at = None
        session.commit()


def resume_run(invoice_id: str, decision_id: str) -> None:
    """Aplica uma decisão persistida ao grafo, por id (outbox idempotente)."""
    init_graph()
    decision = _claim_decision(decision_id)
    if decision is None:
        return  # já aplicada (ou reclamada por outro worker): não reaplica
    try:
        events.set_status(invoice_id, "PROCESSING")
        graph.invoke(Command(resume=decision), config_for(invoice_id))
    except Exception as exc:
        _fail(invoice_id, exc, "runner.resume_run")
        _finish_decision(decision_id, error=str(exc) or "Erro inesperado.")
        return
    _finish_decision(decision_id)


# Tipo do payload do interrupt() → status que o frontend precisa ver.
INTERRUPT_STATUS = {
    "approval": "WAITING_APPROVAL",
    "email_review": "WAITING_EMAIL_REVIEW",
    "manual_review": "WAITING_MANUAL_REVIEW",
}


def _restore_waiting_status(invoice_id: str, result: Any) -> None:
    """Se a retomada parou de novo em um interrupt, volta o status para WAITING_*.

    Sem isso, uma nota retomada sem decisão pendente poderia ficar presa em
    PROCESSING mesmo com a pausa registrada no checkpoint.
    """
    interrupts = (result or {}).get("__interrupt__") or []
    if not interrupts:
        return
    payload = getattr(interrupts[0], "value", None) or {}
    status = INTERRUPT_STATUS.get(payload.get("type"))
    if status is None:
        return
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(str(invoice_id)))
        if invoice is not None and invoice.status == "PROCESSING":
            transition(invoice, status)
            if invoice.pending_action is None:
                invoice.pending_action = payload
            invoice.updated_at = utcnow()
            session.commit()


def continue_run(invoice_id: str) -> None:
    """Retoma do último checkpoint após uma queda do processo (Etapa 6)."""
    init_graph()
    try:
        events.log(invoice_id, "runner", "info", "Execução retomada após reinício.")
        result = graph.invoke(None, config_for(invoice_id))
        _restore_waiting_status(invoice_id, result)
    except Exception as exc:
        _fail(invoice_id, exc, "runner.continue_run")


def has_checkpoint(invoice_id: str) -> bool:
    """Diz se o thread_id já tem checkpoint (para escolher start × continue)."""
    init_graph()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM checkpoints WHERE thread_id = %s LIMIT 1",
                (str(invoice_id),),
            )
            return cur.fetchone() is not None


def start_or_continue(invoice_id: str) -> None:
    """Sem checkpoint, começa; com checkpoint, retoma do último nó salvo."""
    if has_checkpoint(invoice_id):
        continue_run(invoice_id)
    else:
        start_run(invoice_id)


def recover_stuck_invoices(in_background: bool = True) -> int:
    """Retoma notas presas por uma queda do processo.

    - PROCESSING antigas: decisão pendente → outbox; senão → checkpoint.
    - RECEIVED antigas: o commit do upload aconteceu, mas o start_run não; começa
      do zero (ou continua, se já houver checkpoint).
    """
    now = datetime.now(timezone.utc)
    with SessionLocal() as session:
        processing = list(
            session.scalars(
                select(Invoice).where(
                    Invoice.status == "PROCESSING",
                    Invoice.updated_at < now - timedelta(minutes=2),
                )
            )
        )
        received = list(
            session.scalars(
                select(Invoice).where(
                    Invoice.status == "RECEIVED",
                    Invoice.updated_at < now - timedelta(minutes=1),
                )
            )
        )

        # (invoice_id, tipo, decision_id)
        jobs: list[tuple[str, str, str | None]] = []
        for invoice in processing:
            pending = session.scalar(
                select(Decision.id)
                .where(
                    Decision.invoice_id == invoice.id,
                    Decision.applied_at.is_(None),
                )
                .order_by(Decision.created_at.asc())
                .limit(1)
            )
            if pending:
                jobs.append((str(invoice.id), "resume", str(pending)))
            else:
                jobs.append((str(invoice.id), "continue", None))
        for invoice in received:
            jobs.append((str(invoice.id), "received", None))

    if not jobs:
        return 0

    def run_all() -> None:
        for invoice_id, kind, decision_id in jobs:
            if kind == "resume" and decision_id:
                resume_run(invoice_id, decision_id)
            elif kind == "continue":
                continue_run(invoice_id)
            else:
                start_or_continue(invoice_id)

    if in_background:
        threading.Thread(target=run_all, daemon=True).start()
    else:
        run_all()
    return len(jobs)


def reset_checkpoints() -> None:
    """Apaga checkpoints (usado pelo endpoint dev/reset)."""
    init_graph()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE checkpoint_writes, checkpoint_blobs, checkpoints"
            )


def delete_checkpoints(invoice_id: str) -> None:
    """Apaga só os checkpoints de uma nota excluída (thread_id = id da nota)."""
    init_graph()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
                cur.execute(
                    f"DELETE FROM {table} WHERE thread_id = %s", (str(invoice_id),)
                )
