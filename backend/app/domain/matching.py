"""Conferência nota fiscal × pedido de compra (regras em código, sem IA)."""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.cnpj import only_digits
from app.models import PurchaseOrder, PurchaseOrderItem, Supplier


@dataclass
class MatchResult:
    result: str
    supplier_id: str | None = None
    purchase_order_id: str | None = None
    divergences: list[dict[str, Any]] = field(default_factory=list)
    reason: str | None = None


def normalize_description(text: str) -> str:
    without_accents = unicodedata.normalize("NFKD", text or "")
    ascii_text = "".join(ch for ch in without_accents if not unicodedata.combining(ch))
    return " ".join(ascii_text.lower().split())


def match(session: Session, extracted: dict) -> MatchResult:
    cnpj = only_digits(str(extracted.get("supplier_cnpj") or ""))
    supplier = session.scalar(select(Supplier).where(Supplier.cnpj == cnpj))
    if supplier is None:
        return MatchResult(
            result="supplier_not_found",
            reason=f"Fornecedor com CNPJ {cnpj} não está cadastrado.",
        )

    open_orders = list(
        session.scalars(
            select(PurchaseOrder).where(
                PurchaseOrder.supplier_id == supplier.id,
                PurchaseOrder.status == "open",
            )
        )
    )
    po_number = (extracted.get("purchase_order_number") or "").strip()
    order = next((o for o in open_orders if o.number == po_number), None) if po_number else None
    if order is None and not po_number and len(open_orders) == 1:
        order = open_orders[0]
    if order is None:
        return MatchResult(
            result="po_not_found",
            supplier_id=str(supplier.id),
            reason=(
                f"Pedido {po_number or 'não informado'} não encontrado ou não está aberto "
                f"para o fornecedor {supplier.name}."
            ),
        )

    divergences: list[dict[str, Any]] = []
    po_items = {
        normalize_description(item.description): item
        for item in session.scalars(
            select(PurchaseOrderItem).where(
                PurchaseOrderItem.purchase_order_id == order.id
            )
        )
    }

    for item in extracted.get("items") or []:
        if not isinstance(item, dict):
            continue
        description = str(item.get("description") or "")
        key = normalize_description(description)
        po_item = po_items.get(key)
        if po_item is None:
            divergences.append(
                {"type": "item_not_in_po", "description": description}
            )
            continue

        qty = Decimal(str(item.get("quantity") or 0))
        po_qty = Decimal(str(po_item.quantity))
        if qty > po_qty:
            divergences.append(
                {
                    "type": "quantity",
                    "description": description,
                    "invoice": float(qty),
                    "po": float(po_qty),
                }
            )

        unit = int(item.get("unit_price_cents") or 0)
        po_unit = int(po_item.unit_price_cents)
        if po_unit and abs(unit - po_unit) / Decimal(po_unit) > Decimal("0.005"):
            divergences.append(
                {
                    "type": "unit_price",
                    "description": description,
                    "invoice_cents": unit,
                    "po_cents": po_unit,
                }
            )

    invoice_total = int(extracted.get("total_cents") or 0)
    if abs(invoice_total - int(order.total_cents)) > 5:
        divergences.append(
            {
                "type": "total",
                "invoice_cents": invoice_total,
                "po_cents": int(order.total_cents),
            }
        )

    return MatchResult(
        result="divergence" if divergences else "match",
        supplier_id=str(supplier.id),
        purchase_order_id=str(order.id),
        divergences=divergences,
    )
