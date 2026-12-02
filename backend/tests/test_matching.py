import json
from datetime import date, timedelta
from pathlib import Path

from app.db import SessionLocal
from app.domain.cnpj import generate_cnpj
from app.domain.matching import normalize_description
from app.models import Supplier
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
