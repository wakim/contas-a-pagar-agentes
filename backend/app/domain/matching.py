"""Conferência nota fiscal × pedido de compra (regras em código, sem IA)."""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
import unicodedata
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.domain.cnpj import only_digits
from app.models import Invoice, PurchaseOrder, PurchaseOrderItem, Supplier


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


def find_business_duplicate(
    session: Session, invoice_id: str | uuid.UUID, extracted: dict
) -> uuid.UUID | None:
    """Duplicidade de negócio: mesmo (CNPJ do emitente, número da nota).

    O `sha256` só pega o mesmo arquivo; uma segunda via reescaneada passa. Aqui
    só sinalizamos (evento de aviso), sem bloquear: a nota pode ser uma via
    legítima e a decisão continua humana.
    """
    cnpj = only_digits(str(extracted.get("supplier_cnpj") or ""))
    number = str(extracted.get("document_number") or "").strip()
    if not cnpj or not number:
        return None
    return session.scalar(
        select(Invoice.id)
        .where(
            Invoice.id != uuid.UUID(str(invoice_id)),
            Invoice.extracted_data["supplier_cnpj"].astext == cnpj,
            Invoice.extracted_data["document_number"].astext == number,
        )
        .limit(1)
    )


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

    matched_keys: set[str] = set()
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
        matched_keys.add(key)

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
        # Tolerância em basis points (50 bps = 0,5%), configurável.
        if (
            po_unit
            and abs(unit - po_unit) * 10_000
            > po_unit * settings.unit_price_tolerance_bps
        ):
            divergences.append(
                {
                    "type": "unit_price",
                    "description": description,
                    "invoice_cents": unit,
                    "po_cents": po_unit,
                }
            )

    # Itens do pedido que não aparecem na nota também são divergência.
    for key, po_item in po_items.items():
        if key not in matched_keys:
            divergences.append(
                {
                    "type": "item_missing_in_invoice",
                    "description": po_item.description,
                    "po_quantity": str(po_item.quantity),
                }
            )

    invoice_total = int(extracted.get("total_cents") or 0)
    if abs(invoice_total - int(order.total_cents)) > settings.total_tolerance_cents:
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
