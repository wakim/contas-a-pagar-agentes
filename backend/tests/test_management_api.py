"""Testes dos extras de gerenciamento: excluir nota e cadastrar pedido."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.config import settings
from app.db import SessionLocal, engine
from app.graph import runner
from app.main import app
from app.models import (
    Decision,
    Invoice,
    InvoiceEvent,
    PurchaseOrder,
    ScheduledPayment,
    Supplier,
    SupplierEmail,
    utcnow,
)

client = TestClient(app)
MANAGER = {"X-User-Name": "Bruno", "X-User-Role": "manager"}
OPERATOR = {"X-User-Name": "Ana", "X-User-Role": "operator"}


def _checkpoint_count(invoice_id: str) -> int:
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT count(*) FROM checkpoints WHERE thread_id = :t"),
            {"t": invoice_id},
        ).scalar_one()


def _supplier() -> Supplier:
    with SessionLocal() as session:
        return session.scalar(select(Supplier).order_by(Supplier.name))


def test_create_purchase_order_computes_total():
    supplier = _supplier()
    number = f"PO-T{uuid.uuid4().hex[:8]}"
    payload = {
        "number": f"  {number}  ",
        "supplier_id": str(supplier.id),
        "status": "open",
        "items": [
            {"description": "Item A", "quantity": "50", "unit_price_cents": 2500},
            {"description": "Item B", "quantity": "2", "unit_price_cents": 1000},
        ],
    }

    response = client.post("/api/purchase-orders", json=payload, headers=MANAGER)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["number"] == number
    assert body["total_cents"] == 127000
    assert body["supplier"]["id"] == str(supplier.id)
    assert len(body["items"]) == 2

    listing = client.get("/api/purchase-orders")
    assert listing.status_code == 200
    assert any(po["number"] == number for po in listing.json())

    duplicate = client.post("/api/purchase-orders", json=payload, headers=MANAGER)
    assert duplicate.status_code == 409


def test_create_purchase_order_requires_manager_and_valid_data():
    supplier = _supplier()
    payload = {
        "number": f"PO-T{uuid.uuid4().hex[:8]}",
        "supplier_id": str(supplier.id),
        "items": [{"description": "Item", "quantity": "1", "unit_price_cents": 100}],
    }
    assert client.post("/api/purchase-orders", json=payload, headers=OPERATOR).status_code == 403

    invalid = {
        **payload,
        "items": [{"description": "Item", "quantity": "0", "unit_price_cents": 100}],
    }
    assert client.post("/api/purchase-orders", json=invalid, headers=MANAGER).status_code == 422

    missing_supplier = {**payload, "supplier_id": str(uuid.uuid4())}
    assert (
        client.post("/api/purchase-orders", json=missing_supplier, headers=MANAGER).status_code
        == 404
    )


def test_delete_invoice_removes_dependents_file_and_checkpoints(helpers):
    make_invoice, _ = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")
    runner.start_run(invoice_id)
    assert _checkpoint_count(invoice_id) > 0

    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        stored_path = invoice.stored_path
        session.add(
            Decision(
                id=uuid.uuid4(),
                invoice_id=invoice.id,
                action="approve",
                decided_by="Bruno",
                created_at=utcnow(),
            )
        )
        session.commit()

    file_path = settings.storage_path / stored_path
    assert file_path.is_file()

    response = client.delete(f"/api/invoices/{invoice_id}", headers=MANAGER)
    assert response.status_code == 204, response.text

    with SessionLocal() as session:
        assert session.get(Invoice, uuid.UUID(invoice_id)) is None
        for model in (InvoiceEvent, Decision, ScheduledPayment, SupplierEmail):
            rows = list(
                session.scalars(select(model).where(model.invoice_id == uuid.UUID(invoice_id)))
            )
            assert rows == []
    assert not file_path.exists()
    assert _checkpoint_count(invoice_id) == 0


def test_delete_invoice_requires_manager(helpers):
    make_invoice, _ = helpers
    invoice_id = make_invoice("06_proposta_comercial.pdf")
    response = client.delete(f"/api/invoices/{invoice_id}", headers=OPERATOR)
    assert response.status_code == 403
    with SessionLocal() as session:
        assert session.get(Invoice, uuid.UUID(invoice_id)) is not None


def test_delete_invoice_blocks_processing(helpers):
    make_invoice, _ = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        invoice.status = "PROCESSING"
        session.commit()

    response = client.delete(f"/api/invoices/{invoice_id}", headers=MANAGER)
    assert response.status_code == 409
    with SessionLocal() as session:
        assert session.get(Invoice, uuid.UUID(invoice_id)) is not None


def test_delete_unknown_invoice_returns_404():
    response = client.delete(f"/api/invoices/{uuid.uuid4()}", headers=MANAGER)
    assert response.status_code == 404
