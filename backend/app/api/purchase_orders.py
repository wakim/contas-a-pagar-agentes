"""Pedidos de compra: consulta e cadastro manual (ERP simulado)."""

import uuid
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.api.deps import require_manager
from app.db import SessionLocal
from app.models import PurchaseOrder, PurchaseOrderItem, Supplier, utcnow
from app.schemas import PurchaseOrderCreate, PurchaseOrderOut
from app.serialize import purchase_order_out

router = APIRouter(prefix="/api/purchase-orders", tags=["purchase-orders"])


def _load(session, order_id: uuid.UUID) -> PurchaseOrder | None:
    return session.scalar(
        select(PurchaseOrder)
        .options(selectinload(PurchaseOrder.items), selectinload(PurchaseOrder.supplier))
        .where(PurchaseOrder.id == order_id)
    )


@router.get("", response_model=list[PurchaseOrderOut])
def list_purchase_orders():
    with SessionLocal() as session:
        orders = list(
            session.scalars(
                select(PurchaseOrder)
                .options(selectinload(PurchaseOrder.items), selectinload(PurchaseOrder.supplier))
                .order_by(PurchaseOrder.number)
            )
        )
        return [purchase_order_out(po) for po in orders]


@router.post(
    "",
    response_model=PurchaseOrderOut,
    status_code=201,
    dependencies=[Depends(require_manager)],
)
def create_purchase_order(payload: PurchaseOrderCreate):
    """Cadastro manual. O total é sempre calculado a partir dos itens."""
    total_cents = sum(
        int(
            (item.quantity * item.unit_price_cents).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )
        for item in payload.items
    )

    with SessionLocal() as session:
        supplier = session.get(Supplier, payload.supplier_id)
        if supplier is None:
            raise HTTPException(status_code=404, detail="Fornecedor não encontrado.")

        existing = session.scalar(
            select(PurchaseOrder).where(PurchaseOrder.number == payload.number)
        )
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Já existe um pedido com o número {payload.number}.",
            )

        order = PurchaseOrder(
            id=uuid.uuid4(),
            number=payload.number,
            supplier_id=payload.supplier_id,
            status=payload.status,
            total_cents=total_cents,
            created_at=utcnow(),
        )
        order.items = [
            PurchaseOrderItem(
                id=uuid.uuid4(),
                description=item.description,
                quantity=item.quantity,
                unit_price_cents=item.unit_price_cents,
            )
            for item in payload.items
        ]
        session.add(order)
        try:
            session.commit()
        except IntegrityError as exc:  # corrida com outro cadastro do mesmo número
            session.rollback()
            raise HTTPException(
                status_code=409,
                detail=f"Já existe um pedido com o número {payload.number}.",
            ) from exc

        created = _load(session, order.id)
        return purchase_order_out(created)
