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
from app.models import Invoice

graph = None
pool: ConnectionPool | None = None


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


def resume_run(invoice_id: str, decision: dict) -> None:
    """Retoma um interrupt com a decisão humana."""
    init_graph()
    try:
        events.set_status(invoice_id, "PROCESSING")
        graph.invoke(Command(resume=decision), config_for(invoice_id))
    except Exception as exc:
        _fail(invoice_id, exc, "runner.resume_run")


def continue_run(invoice_id: str) -> None:
    """Retoma do último checkpoint após uma queda do processo (Etapa 6)."""
    init_graph()
    try:
        events.log(invoice_id, "runner", "info", "Execução retomada após reinício.")
        graph.invoke(None, config_for(invoice_id))
    except Exception as exc:
        _fail(invoice_id, exc, "runner.continue_run")


def recover_stuck_invoices(in_background: bool = True) -> int:
    """Notas presas em PROCESSING há mais de 2 min são retomadas do checkpoint."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=2)
    with SessionLocal() as session:
        ids = [
            str(i.id)
            for i in session.scalars(
                select(Invoice).where(
                    Invoice.status == "PROCESSING",
                    Invoice.updated_at < cutoff,
                )
            )
        ]
    if not ids:
        return 0
    if in_background:
        threading.Thread(
            target=lambda: [continue_run(i) for i in ids], daemon=True
        ).start()
    else:
        for invoice_id in ids:
            continue_run(invoice_id)
    return len(ids)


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
