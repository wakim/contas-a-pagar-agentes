"""P0-3: a decisão registra o usuário real do header, não um nome fixo."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.graph import runner
from app.main import app
from app.models import Decision

client = TestClient(app)


def _latest_decision(invoice_id: str) -> Decision | None:
    with SessionLocal() as session:
        return session.scalar(
            select(Decision)
            .where(Decision.invoice_id == uuid.UUID(invoice_id))
            .order_by(Decision.created_at.desc())
        )


def test_decision_records_user_from_header(helpers):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("02_nf_ok_acima_limite.pdf")
    runner.start_run(invoice_id)

    response = client.post(
        f"/api/admin/invoices/{invoice_id}/decision",
        json={"action": "approve", "comment": "Aprovado"},
        headers={"X-User-Name": "Ana Souza", "X-User-Role": "manager"},
    )

    assert response.status_code == 200, response.text
    assert status_of(invoice_id) == "SCHEDULED"
    decision = _latest_decision(invoice_id)
    assert decision.decided_by == "Ana Souza"
    assert decision.payload["decided_by"] == "Ana Souza"
    assert decision.payload["decided_by_role"] == "manager"


def test_two_managers_are_recorded_separately(helpers):
    make_invoice, _ = helpers
    names = ["Ana Souza", "Bruno Lima"]
    for name in names:
        invoice_id = make_invoice("02_nf_ok_acima_limite.pdf")
        runner.start_run(invoice_id)
        response = client.post(
            f"/api/admin/invoices/{invoice_id}/decision",
            json={"action": "approve"},
            headers={"X-User-Name": name, "X-User-Role": "manager"},
        )
        assert response.status_code == 200, response.text
        assert _latest_decision(invoice_id).decided_by == name


def test_manager_without_name_is_rejected(helpers):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("02_nf_ok_acima_limite.pdf")
    runner.start_run(invoice_id)

    response = client.post(
        f"/api/admin/invoices/{invoice_id}/decision",
        json={"action": "approve"},
        headers={"X-User-Role": "manager"},
    )

    assert response.status_code == 400
    assert "X-User-Name" in response.json()["detail"]
    assert status_of(invoice_id) == "WAITING_APPROVAL"
    assert _latest_decision(invoice_id) is None


def test_operator_still_gets_403(helpers):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("02_nf_ok_acima_limite.pdf")
    runner.start_run(invoice_id)

    response = client.post(
        f"/api/admin/invoices/{invoice_id}/decision",
        json={"action": "approve"},
        headers={"X-User-Name": "Ana Souza", "X-User-Role": "operator"},
    )

    assert response.status_code == 403
    assert status_of(invoice_id) == "WAITING_APPROVAL"
    assert _latest_decision(invoice_id) is None
