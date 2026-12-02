"""P0-7: recuperação de RECEIVED órfão e retry manual de FAILED."""

import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import SessionLocal
from app.graph import runner
from app.llm import client as llm_client
from app.main import app
from app.models import Invoice, ScheduledPayment, utcnow

client = TestClient(app)
MANAGER = {"X-User-Name": "Bruno", "X-User-Role": "manager"}
OPERATOR = {"X-User-Name": "Ana", "X-User-Role": "operator"}


def _age(invoice_id: str, minutes: int = 2) -> None:
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        invoice.updated_at = utcnow() - timedelta(minutes=minutes)
        session.commit()


def _set_failed(invoice_id: str) -> None:
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        invoice.status = "FAILED"
        invoice.error_message = "falha simulada"
        session.commit()


def _payment_count(invoice_id: str) -> int:
    with SessionLocal() as session:
        return session.scalar(
            select(func.count(ScheduledPayment.id)).where(
                ScheduledPayment.invoice_id == uuid.UUID(invoice_id)
            )
        )


def test_recovery_starts_old_received_invoice(helpers):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")
    assert not runner.has_checkpoint(invoice_id)
    _age(invoice_id, minutes=2)

    assert runner.recover_stuck_invoices(in_background=False) == 1
    assert status_of(invoice_id) == "SCHEDULED"
    assert _payment_count(invoice_id) == 1


def test_has_checkpoint_after_start(helpers):
    make_invoice, _ = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")
    runner.start_run(invoice_id)
    assert runner.has_checkpoint(invoice_id)


def test_retry_failed_without_checkpoint_starts_from_scratch(helpers):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")
    _set_failed(invoice_id)

    response = client.post(
        f"/api/admin/invoices/{invoice_id}/retry", headers=MANAGER
    )

    assert response.status_code == 200, response.text
    assert response.json()["mode"] == "start_or_continue"
    assert status_of(invoice_id) == "SCHEDULED"
    with SessionLocal() as session:
        assert session.get(Invoice, uuid.UUID(invoice_id)).error_message is None
    assert _payment_count(invoice_id) == 1


def test_retry_failed_with_checkpoint_continues(helpers, monkeypatch):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")

    real_extract = llm_client.extract
    calls = {"count": 0}

    def flaky_extract(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("falha simulada na primeira extração")
        return real_extract(*args, **kwargs)

    monkeypatch.setattr(llm_client, "extract", flaky_extract)
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "FAILED"
    assert runner.has_checkpoint(invoice_id)

    response = client.post(
        f"/api/admin/invoices/{invoice_id}/retry", headers=MANAGER
    )

    assert response.status_code == 200, response.text
    assert status_of(invoice_id) == "SCHEDULED"
    assert _payment_count(invoice_id) == 1


def test_retry_requires_manager(helpers):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")
    _set_failed(invoice_id)

    response = client.post(
        f"/api/admin/invoices/{invoice_id}/retry", headers=OPERATOR
    )

    assert response.status_code == 403
    assert status_of(invoice_id) == "FAILED"


def test_retry_rejects_non_failed_invoice(helpers):
    make_invoice, _ = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")

    response = client.post(
        f"/api/admin/invoices/{invoice_id}/retry", headers=MANAGER
    )

    assert response.status_code == 409
    assert "FAILED" in response.json()["detail"]
