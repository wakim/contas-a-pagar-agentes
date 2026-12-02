import json
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.domain.cnpj import generate_cnpj
from app.domain.matching import find_business_duplicate, match, normalize_description
from app.models import Invoice, InvoiceEvent, PurchaseOrder, PurchaseOrderItem, Supplier
from scripts.seed import BACKEND_DIR

FIXTURES = json.loads((BACKEND_DIR / "samples" / "fixtures.json").read_text(encoding="utf-8"))


def extracted_for(index: int, **overrides):
    supplier = FIXTURES["suppliers"][index]
    po = FIXTURES["purchase_orders"][index]
    item = po["items"][0]
    data = {
        "document_number": "000123",
        "issue_date": (date.today() - timedelta(days=5)).isoformat(),
        "supplier_name": supplier["name"],
        "supplier_cnpj": supplier["cnpj"],
        "purchase_order_number": po["number"],
        "items": [
            {
                "description": item["description"],
                "quantity": str(item["quantity"]),
                "unit_price_cents": item["unit_price_cents"],
                "total_cents": item["total_cents"],
            }
        ],
        "total_cents": po["total_cents"],
    }
    data.update(overrides)
    return data


def test_normalize_description():
    assert normalize_description("Cartão de visita  Couchê") == "cartao de visita couche"


def test_match():
    with SessionLocal() as session:
        from app.domain.matching import match

        result = match(session, extracted_for(0))
    assert result.result == "match"
    assert result.divergences == []
    assert result.purchase_order_id


def test_unit_price_divergence():
    data = extracted_for(2)
    data["items"][0]["unit_price_cents"] = 9990
    data["items"][0]["total_cents"] = 199800
    data["total_cents"] = 199800
    with SessionLocal() as session:
        from app.domain.matching import match

        result = match(session, data)
    assert result.result == "divergence"
    assert any(d["type"] == "unit_price" for d in result.divergences)
    assert any(d["type"] == "total" for d in result.divergences)


def test_quantity_divergence():
    data = extracted_for(0)
    data["items"][0]["quantity"] = "60"
    with SessionLocal() as session:
        from app.domain.matching import match

        result = match(session, data)
    assert any(d["type"] == "quantity" for d in result.divergences)


def test_item_not_in_po():
    data = extracted_for(0)
    data["items"][0]["description"] = "Produto inexistente"
    with SessionLocal() as session:
        from app.domain.matching import match

        result = match(session, data)
    assert any(d["type"] == "item_not_in_po" for d in result.divergences)


def test_total_divergence():
    data = extracted_for(0)
    data["total_cents"] = 125500
    with SessionLocal() as session:
        from app.domain.matching import match

        result = match(session, data)
    assert any(d["type"] == "total" for d in result.divergences)


def test_supplier_not_found():
    data = extracted_for(0)
    data["supplier_cnpj"] = generate_cnpj(__import__("random").Random(999))
    with SessionLocal() as session:
        from app.domain.matching import match

        result = match(session, data)
    assert result.result == "supplier_not_found"
    assert "não está cadastrado" in result.reason


def test_po_not_found():
    data = extracted_for(0)
    data["purchase_order_number"] = "PO-9999"
    with SessionLocal() as session:
        from app.domain.matching import match

        result = match(session, data)
    assert result.result == "po_not_found"


def test_unit_price_tolerance_is_configurable(monkeypatch):
    data = extracted_for(0)
    data["items"][0]["unit_price_cents"] = 2501  # +1 centavo = 40 bps
    with SessionLocal() as session:
        assert match(session, data).result == "match"

    monkeypatch.setattr(settings, "unit_price_tolerance_bps", 0)
    with SessionLocal() as session:
        result = match(session, data)
    assert any(d["type"] == "unit_price" for d in result.divergences)


def test_total_tolerance_is_configurable(monkeypatch):
    data = extracted_for(0)
    data["total_cents"] = 125001  # +1 centavo
    with SessionLocal() as session:
        assert match(session, data).result == "match"

    monkeypatch.setattr(settings, "total_tolerance_cents", 0)
    with SessionLocal() as session:
        result = match(session, data)
    assert any(d["type"] == "total" for d in result.divergences)


def test_item_missing_in_invoice_is_a_divergence():
    number = f"PO-T{uuid.uuid4().hex[:8]}"
    with SessionLocal() as session:
        supplier = session.scalar(select(Supplier).order_by(Supplier.name))
        order = PurchaseOrder(
            id=uuid.uuid4(),
            number=number,
            supplier_id=supplier.id,
            status="open",
            total_cents=3000,
            created_at=datetime.now(timezone.utc),
        )
        order.items = [
            PurchaseOrderItem(
                id=uuid.uuid4(),
                description="Item Um",
                quantity="1",
                unit_price_cents=1000,
            ),
            PurchaseOrderItem(
                id=uuid.uuid4(),
                description="Item Dois",
                quantity="2",
                unit_price_cents=1000,
            ),
        ]
        session.add(order)
        session.commit()

        data = {
            "document_number": "000777",
            "issue_date": (date.today() - timedelta(days=1)).isoformat(),
            "supplier_name": supplier.name,
            "supplier_cnpj": supplier.cnpj,
            "purchase_order_number": number,
            "items": [
                {
                    "description": "Item Um",
                    "quantity": "1",
                    "unit_price_cents": 1000,
                    "total_cents": 1000,
                }
            ],
            "total_cents": 3000,
        }
        result = match(session, data)
        assert any(
            d["type"] == "item_missing_in_invoice" and d["description"] == "Item Dois"
            for d in result.divergences
        )
        session.delete(order)
        session.commit()


def test_business_duplicate_by_supplier_and_number(helpers):
    make_invoice, _ = helpers
    from app.graph import runner

    first = make_invoice("01_nf_ok_abaixo_limite.pdf")
    runner.start_run(first)
    second = make_invoice("01_nf_ok_abaixo_limite.pdf")
    runner.start_run(second)

    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(second))
        duplicate_id = find_business_duplicate(session, second, invoice.extracted_data)
        assert duplicate_id is not None
        assert str(duplicate_id) == first
        warning = session.scalar(
            select(InvoiceEvent).where(
                InvoiceEvent.invoice_id == uuid.UUID(second),
                InvoiceEvent.message.like("Possível nota duplicada%"),
            )
        )
        assert warning is not None


def test_due_date_in_past_routes_to_manual_review(helpers):
    from app.graph import nodes
    from app.graph.routes import after_match

    make_invoice, _ = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")
    data = extracted_for(0)
    data["issue_date"] = (date.today() - timedelta(days=10)).isoformat()
    data["due_date"] = (date.today() - timedelta(days=1)).isoformat()

    result = nodes.match_purchase_order({"invoice_id": invoice_id, "extracted": data})
    assert "Vencimento" in result["review_reason"]
    assert after_match({**result, "extracted": data}) == "manual_review"
