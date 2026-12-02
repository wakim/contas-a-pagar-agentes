"""Compilação com PostgresSaver e funções de start/resume."""

import threading
import traceback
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
from app.graph import builder
from app.models import Decision, Invoice, utcnow

graph = None
pool: ConnectionPool | None = None

# Uma decisão "em voo" pode ser reclamada por outro worker depois deste tempo
# (ex.: processo morreu entre reclamar e aplicar). Evita retomada dupla.
DECISION_CLAIM_TIMEOUT = timedelta(minutes=10)


def init_graph() -> None:
    """Chamado no startup: cria o pool, roda setup() e compila o grafo."""
    global graph, pool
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
    global pool
    if pool is not None:
        pool.close()
        pool = None


def config_for(invoice_id: str) -> dict[str, Any]:
    return {
        "configurable": {"thread_id": str(invoice_id)},
        "recursion_limit": 50,
    }


def _fail(invoice_id: str, exc: Exception, origin: str) -> None:
    detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__, limit=4))
    error_message = str(exc)[:1000] or "Erro inesperado."
    events.log(
        invoice_id,
        origin,
        "error",
        f"Falha na execução: {error_message}",
        {"traceback": detail[-2000:]},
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
            invoice.status = status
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


def recover_stuck_invoices(in_background: bool = True) -> int:
    """Retoma notas presas em PROCESSING depois de uma queda do processo.

    Se houver uma decisão humana pendente (`applied_at IS NULL`), reaplica a
    decisão pelo id — é o outbox. Sem decisão pendente, continua do checkpoint.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=2)
    with SessionLocal() as session:
        invoices = list(
            session.scalars(
                select(Invoice).where(
                    Invoice.status == "PROCESSING",
                    Invoice.updated_at < cutoff,
                )
            )
        )
        jobs: list[tuple[str, str | None]] = []
        for invoice in invoices:
            pending = session.scalar(
                select(Decision.id)
                .where(
                    Decision.invoice_id == invoice.id,
                    Decision.applied_at.is_(None),
                )
                .order_by(Decision.created_at.asc())
                .limit(1)
            )
            jobs.append((str(invoice.id), str(pending) if pending else None))

    if not jobs:
        return 0

    def run_all() -> None:
        for invoice_id, decision_id in jobs:
            if decision_id:
                resume_run(invoice_id, decision_id)
            else:
                continue_run(invoice_id)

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
