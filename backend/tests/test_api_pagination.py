"""Paginação, payload enxuto e detalhe com relacionamentos (P1-2)."""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import Invoice, PurchaseOrder, Supplier

client = TestClient(app)
MANAGER = {"X-User-Name": "Bruno", "X-User-Role": "manager"}

LIST_KEYS = {
    "id",
    "original_filename",
    "status",
    "doc_type",
    "extraction_attempts",
    "supplier_id",
    "purchase_order_id",
    "error_message",
    "supplier_name",
    "document_number",
    "total_cents",
    "created_at",
    "updated_at",
}


def _invoice(status: str, created_at: datetime, total: int = 1000) -> Invoice:
    return Invoice(
        id=uuid.uuid4(),
        original_filename=f"{status}.pdf",
        stored_path=f"{uuid.uuid4()}.pdf",
        sha256=uuid.uuid4().hex,
        status=status,
        extracted_data={
            "supplier_name": "Fornecedor Teste",
            "document_number": f"NF-{uuid.uuid4().hex[:6]}",
            "total_cents": total,
        },
        extraction_attempts=2,
        created_at=created_at,
        updated_at=created_at,
    )


def test_list_is_slim_and_paginated():
    base = datetime.now(timezone.utc)
    with SessionLocal() as session:
        for index in range(5):
            session.add(_invoice("SCHEDULED", base - timedelta(minutes=index)))
        session.commit()

    first = client.get("/api/invoices?limit=2&offset=0")
    assert first.status_code == 200
    body = first.json()
    assert len(body) == 2
    assert set(body[0]) == LIST_KEYS
    assert "extracted_data" not in body[0]
    assert "pending_action" not in body[0]
    assert "stored_path" not in body[0]
    assert "sha256" not in body[0]
    assert body[0]["supplier_name"] == "Fornecedor Teste"
    assert body[0]["total_cents"] == 1000

    second = client.get("/api/invoices?limit=2&offset=2")
    assert second.status_code == 200
    assert len(second.json()) == 2
    assert {i["id"] for i in body}.isdisjoint({i["id"] for i in second.json()})


def test_list_filter_and_invalid_status():
    with SessionLocal() as session:
        session.add(_invoice("REJECTED", datetime.now(timezone.utc)))
        session.commit()

    filtered = client.get("/api/invoices?status=REJECTED&limit=1")
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1
    assert filtered.json()[0]["status"] == "REJECTED"

    invalid = client.get("/api/invoices?status=NAO_EXISTE")
    assert invalid.status_code == 422


def test_limit_is_capped():
    assert client.get("/api/invoices?limit=500").status_code == 422
    assert client.get("/api/invoices?offset=-1").status_code == 422


def test_admin_queue_is_paginated_and_manager_only():
    now = datetime.now(timezone.utc)
    with SessionLocal() as session:
        session.add(_invoice("WAITING_APPROVAL", now))
        session.add(_invoice("WAITING_MANUAL_REVIEW", now - timedelta(minutes=1)))
        session.commit()

    assert client.get("/api/admin/queue").status_code == 403
    response = client.get("/api/admin/queue?limit=1", headers=MANAGER)
    assert response.status_code == 200
    queue = response.json()
    assert len(queue) == 1
    assert set(queue[0]) == LIST_KEYS
    assert queue[0]["status"] == "WAITING_MANUAL_REVIEW"  # mais antiga primeiro


def test_admin_queue_count_does_not_download_the_queue():
    now = datetime.now(timezone.utc)
    with SessionLocal() as session:
        session.add(_invoice("WAITING_APPROVAL", now))
        session.add(_invoice("WAITING_APPROVAL", now))
        session.add(_invoice("WAITING_EMAIL_REVIEW", now))
        session.commit()

    assert client.get("/api/admin/queue/count").status_code == 403
    response = client.get("/api/admin/queue/count", headers=MANAGER)
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 3
    assert body["by_status"]["WAITING_APPROVAL"] == 2
    assert body["by_status"]["WAITING_EMAIL_REVIEW"] == 1


def test_detail_loads_relations_and_keeps_extracted_data():
    with SessionLocal() as session:
        order = session.scalar(select(PurchaseOrder).order_by(PurchaseOrder.number))
        supplier = session.get(Supplier, order.supplier_id)
        invoice = _invoice("WAITING_MANUAL_REVIEW", datetime.now(timezone.utc))
        invoice.supplier_id = supplier.id
        invoice.purchase_order_id = order.id
        invoice.extracted_data = {
            "supplier_name": supplier.name,
            "document_number": "NF-DETALHE",
            "total_cents": order.total_cents,
            "purchase_order_number": order.number,
        }
        session.add(invoice)
        session.commit()
        invoice_id = str(invoice.id)
        order_number = order.number

    response = client.get(f"/api/invoices/{invoice_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["extracted_data"]["document_number"] == "NF-DETALHE"
    assert body["purchase_order"]["number"] == order_number
    assert body["purchase_order"]["items"]
    assert body["supplier"]["name"]
    assert "stored_path" not in body
    assert "sha256" not in body
