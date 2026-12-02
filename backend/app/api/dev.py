"""Endpoints utilitários: pedidos, diagrama e reset (somente dev)."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import SessionLocal
from app.graph import runner
from app.models import (
    Decision,
    Invoice,
    InvoiceEvent,
    PurchaseOrder,
    ScheduledPayment,
    SupplierEmail,
)
from app.schemas import PurchaseOrderOut

router = APIRouter(tags=["dev"])


@router.get("/api/purchase-orders", response_model=list[PurchaseOrderOut])
def purchase_orders():
    with SessionLocal() as session:
        orders = list(
            session.scalars(
                select(PurchaseOrder)
                .options(selectinload(PurchaseOrder.items), selectinload(PurchaseOrder.supplier))
                .order_by(PurchaseOrder.number)
            )
        )
        result = []
        for po in orders:
            result.append(
                PurchaseOrderOut(
                    id=str(po.id),
                    number=po.number,
                    status=po.status,
                    total_cents=po.total_cents,
                    created_at=po.created_at,
                    supplier={
                        "id": str(po.supplier.id),
                        "name": po.supplier.name,
                        "cnpj": po.supplier.cnpj,
                        "email": po.supplier.email,
                    }
                    if po.supplier
                    else None,
                    items=[
                        {
                            "id": str(item.id),
                            "description": item.description,
                            "quantity": float(item.quantity),
                            "unit_price_cents": item.unit_price_cents,
                        }
                        for item in po.items
                    ],
                )
            )
        return result


@router.get("/api/graph")
def graph_diagram():
    runner.init_graph()
    return {"mermaid": runner.graph.get_graph().draw_mermaid()}


@router.post("/api/dev/reset")
def reset():
    if settings.app_env != "dev":
        raise HTTPException(status_code=403, detail="Reset disponível apenas em APP_ENV=dev.")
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
