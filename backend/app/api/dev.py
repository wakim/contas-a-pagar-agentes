"""Endpoints utilitários: diagrama do grafo e reset (somente dev)."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import delete

from app.config import settings
from app.db import SessionLocal
from app.graph import runner
from app.models import (
    Decision,
    Invoice,
    InvoiceEvent,
    ScheduledPayment,
    SupplierEmail,
)

router = APIRouter(tags=["dev"])


@router.get("/api/graph")
def graph_diagram():
    runner.init_graph()
    return {"mermaid": runner.graph.get_graph().draw_mermaid()}


@router.post("/api/dev/reset")
def reset():
    # Fail-closed: fora de dev a rota nem parece existir (não vaza a superfície).
    if settings.app_env != "dev":
        raise HTTPException(status_code=404, detail="Not Found")
    with SessionLocal() as session:
        for model in (
            InvoiceEvent,
            Decision,
            ScheduledPayment,
            SupplierEmail,
            Invoice,
        ):
            session.execute(delete(model))
        session.commit()

    for path in settings.storage_path.glob("*.pdf"):
        path.unlink(missing_ok=True)

    runner.reset_checkpoints()
    return {"status": "ok", "message": "Notas, eventos, decisões e checkpoints removidos."}
