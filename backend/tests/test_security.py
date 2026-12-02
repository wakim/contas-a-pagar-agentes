"""Segurança e privacidade (P1-5)."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import ratelimit
from app.config import settings
from app.db import SessionLocal
from app.graph import runner
from app.main import app
from app.models import Invoice, InvoiceEvent

client = TestClient(app)


def test_dev_reset_is_hidden_outside_dev(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "prod")
    response = client.post("/api/dev/reset")
    assert response.status_code == 404


def test_upload_rate_limit_returns_429(monkeypatch):
    ratelimit.limiter.clear()
    monkeypatch.setattr(settings, "rate_limit_upload_per_minute", 1)
    headers = {"X-User-Name": "Ana", "X-User-Role": "operator"}

    first = client.post(
        "/api/invoices",
        headers=headers,
        files={"file": ("a.pdf", b"%PDF-1.4\n" + uuid.uuid4().bytes, "application/pdf")},
    )
    assert first.status_code == 201, first.text

    second = client.post(
        "/api/invoices",
        headers=headers,
        files={"file": ("b.pdf", b"%PDF-1.4\n" + uuid.uuid4().bytes, "application/pdf")},
    )
    assert second.status_code == 429
    assert "Muitas requisições" in second.json()["detail"]


def test_rate_limit_zero_disables(monkeypatch):
    ratelimit.limiter.clear()
    monkeypatch.setattr(settings, "rate_limit_upload_per_minute", 0)
    headers = {"X-User-Name": "Ana", "X-User-Role": "operator"}
    for _ in range(2):
        response = client.post(
            "/api/invoices",
            headers=headers,
            files={
                "file": (
                    "c.pdf",
                    b"%PDF-1.4\n" + uuid.uuid4().bytes,
                    "application/pdf",
                )
            },
        )
        assert response.status_code == 201


def test_error_message_has_no_traceback_or_internal_path(helpers):
    make_invoice, _ = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")
    runner._fail(
        invoice_id,
        RuntimeError(r"falhou em C:\Users\segredo\nota.pdf e em /var/dados/nota.pdf"),
        "teste",
    )

    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        assert invoice.status == "FAILED"
        assert "Traceback" not in invoice.error_message
        assert "C:\\Users" not in invoice.error_message
        assert "/var/dados" not in invoice.error_message
        assert "<caminho interno>" in invoice.error_message

        event = session.scalar(
            select(InvoiceEvent).where(
                InvoiceEvent.invoice_id == uuid.UUID(invoice_id),
                InvoiceEvent.kind == "error",
            )
        )
        assert event is not None
        assert "traceback" not in (event.data or {})
