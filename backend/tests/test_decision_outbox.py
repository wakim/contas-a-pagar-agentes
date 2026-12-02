"""P0-1: decisões humanas persistidas (outbox) e reaplicadas após uma queda."""

import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import SessionLocal
from app.graph import runner
from app.main import app
from app.models import Decision, Invoice, InvoiceEvent, utcnow

client = TestClient(app)
MANAGER = {"X-User-Name": "Bruno", "X-User-Role": "manager"}


def _age_invoice(invoice_id: str, minutes: int = 3) -> None:
    """Envelhece updated_at para a nota entrar na janela de recuperação."""
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        invoice.updated_at = utcnow() - timedelta(minutes=minutes)
        session.commit()


def _decision_of(invoice_id: str) -> Decision | None:
    with SessionLocal() as session:
        return session.scalar(
            select(Decision)
            .where(Decision.invoice_id == uuid.UUID(invoice_id))
            .order_by(Decision.created_at.desc())
        )


def _human_events(invoice_id: str, node: str | None = None) -> int:
    with SessionLocal() as session:
        query = select(func.count(InvoiceEvent.id)).where(
            InvoiceEvent.invoice_id == uuid.UUID(invoice_id),
            InvoiceEvent.kind == "human",
        )
        if node:
            query = query.where(InvoiceEvent.node == node)
        return session.scalar(query) or 0


def test_api_decision_is_reapplied_by_recovery(helpers, monkeypatch):
    """Se o processo cair depois do commit e antes do resume, a recuperação aplica."""
    make_invoice, status_of = helpers
    invoice_id = make_invoice("02_nf_ok_acima_limite.pdf")
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "WAITING_APPROVAL"

    original_resume = runner.resume_run
    # Simula a queda: a decision é gravada, mas o task de resume nunca roda.
    monkeypatch.setattr(runner, "resume_run", lambda *args, **kwargs: None)
    response = client.post(
        f"/api/admin/invoices/{invoice_id}/decision",
        json={"action": "approve", "comment": "Aprovado após restart"},
        headers=MANAGER,
    )
    assert response.status_code == 200, response.text
    assert status_of(invoice_id) == "PROCESSING"
    assert _decision_of(invoice_id).applied_at is None

    _age_invoice(invoice_id)
    monkeypatch.setattr(runner, "resume_run", original_resume)
    assert runner.recover_stuck_invoices(in_background=False) == 1

    assert status_of(invoice_id) == "SCHEDULED"
    assert _decision_of(invoice_id).applied_at is not None
    assert _human_events(invoice_id, "manager_approval") == 1


def test_decision_is_applied_only_once(helpers, decide):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("02_nf_ok_acima_limite.pdf")
    runner.start_run(invoice_id)
    decision_id = decide(invoice_id, {"action": "approve"})

    runner.resume_run(invoice_id, decision_id)
    assert status_of(invoice_id) == "SCHEDULED"
    applied_at = _decision_of(invoice_id).applied_at
    assert applied_at is not None

    # Um segundo worker (ou a recuperação) não pode reaplicar a mesma decisão.
    runner.resume_run(invoice_id, decision_id)
    assert status_of(invoice_id) == "SCHEDULED"
    assert _decision_of(invoice_id).applied_at == applied_at
    assert _human_events(invoice_id, "manager_approval") == 1


def test_recovery_without_pending_decision_restores_waiting_status(helpers):
    """Nota PROCESSING presa em um interrupt volta para WAITING_*, não fica presa."""
    make_invoice, status_of = helpers
    invoice_id = make_invoice("02_nf_ok_acima_limite.pdf")
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "WAITING_APPROVAL"

    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        invoice.status = "PROCESSING"
        invoice.updated_at = utcnow() - timedelta(minutes=3)
        session.commit()

    assert runner.recover_stuck_invoices(in_background=False) == 1
    assert status_of(invoice_id) == "WAITING_APPROVAL"
    assert _human_events(invoice_id, "manager_approval") == 0
