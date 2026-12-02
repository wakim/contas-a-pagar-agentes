"""Idempotência explícita: pause_id e upserts (P1-4)."""

import uuid
from datetime import date, timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.graph import nodes, runner
from app.models import Invoice, InvoiceEvent, ScheduledPayment, SupplierEmail


def _invoice_row(invoice_id: str) -> Invoice:
    with SessionLocal() as session:
        return session.get(Invoice, uuid.UUID(invoice_id))


def _pause_events(invoice_id: str, node: str) -> list[InvoiceEvent]:
    with SessionLocal() as session:
        return list(
            session.scalars(
                select(InvoiceEvent).where(
                    InvoiceEvent.invoice_id == uuid.UUID(invoice_id),
                    InvoiceEvent.node == node,
                    InvoiceEvent.kind == "info",
                )
            )
        )


def test_prepare_waiting_uses_pause_id_and_replay_is_noop(helpers):
    make_invoice, _ = helpers
    invoice_id = make_invoice("02_nf_ok_acima_limite.pdf")
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        invoice.status = "PROCESSING"
        session.commit()

    payload = {"type": "approval", "amount_cents": 1840000}
    first = nodes._prepare_waiting(invoice_id, "manager_approval", payload)
    second = nodes._prepare_waiting(invoice_id, "manager_approval", payload)
    assert first["pause_id"] == second["pause_id"]
    assert len(_pause_events(invoice_id, "manager_approval")) == 1

    # Simula a API antes da retomada (status PROCESSING, pending ainda presente).
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        invoice.status = "PROCESSING"
        session.commit()
    third = nodes._prepare_waiting(invoice_id, "manager_approval", payload)
    assert third["pause_id"] == first["pause_id"]
    assert len(_pause_events(invoice_id, "manager_approval")) == 1

    # Depois que o nó limpa o pending, a próxima pausa é uma pausa nova.
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        invoice.pending_action = None
        invoice.status = "PROCESSING"
        session.commit()
    fourth = nodes._prepare_waiting(invoice_id, "manager_approval", payload)
    assert fourth["pause_id"] != first["pause_id"]
    assert len(_pause_events(invoice_id, "manager_approval")) == 2


def test_schedule_payment_is_idempotent(helpers):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "SCHEDULED"

    state = {
        "invoice_id": invoice_id,
        "extracted": {
            "total_cents": 125000,
            "due_date": (date.today() + timedelta(days=10)).isoformat(),
        },
    }
    nodes.schedule_payment(state)
    nodes.schedule_payment(state)

    with SessionLocal() as session:
        payments = list(
            session.scalars(
                select(ScheduledPayment).where(
                    ScheduledPayment.invoice_id == uuid.UUID(invoice_id)
                )
            )
        )
        payment_events = list(
            session.scalars(
                select(InvoiceEvent).where(
                    InvoiceEvent.invoice_id == uuid.UUID(invoice_id),
                    InvoiceEvent.node == "schedule_payment",
                )
            )
        )
    assert len(payments) == 1
    assert len(payment_events) == 1


def test_draft_supplier_email_is_idempotent(helpers):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("03_nf_divergencia_preco.pdf")
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "WAITING_EMAIL_REVIEW"

    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        state = {
            "invoice_id": invoice_id,
            "supplier_id": str(invoice.supplier_id),
            "extracted": invoice.extracted_data,
            "divergences": invoice.divergences,
        }
    nodes.draft_supplier_email(state)
    nodes.draft_supplier_email(state)

    with SessionLocal() as session:
        emails = list(
            session.scalars(
                select(SupplierEmail).where(
                    SupplierEmail.invoice_id == uuid.UUID(invoice_id)
                )
            )
        )
        draft_events = list(
            session.scalars(
                select(InvoiceEvent).where(
                    InvoiceEvent.invoice_id == uuid.UUID(invoice_id),
                    InvoiceEvent.node == "draft_supplier_email",
                )
            )
        )
    assert len(emails) == 1
    assert len(draft_events) == 1


def test_two_consecutive_manual_review_pauses_have_distinct_ids(helpers, decide):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("04_nf_total_inconsistente.pdf")
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "WAITING_MANUAL_REVIEW"

    first = _invoice_row(invoice_id).pending_action
    assert first and first["pause_id"]

    # Reenvia dados ainda inconsistentes (total impresso continua errado):
    # a validação falha de novo e o grafo pausa outra vez em manual_review.
    runner.resume_run(
        invoice_id,
        decide(
            invoice_id,
            {
                "action": "resubmit",
                "corrected_data": {
                    **(first.get("extracted") or {}),
                    "total_cents": 186000,
                },
            },
        ),
    )
    assert status_of(invoice_id) == "WAITING_MANUAL_REVIEW"
    second = _invoice_row(invoice_id).pending_action
    assert second and second["pause_id"]
    assert second["pause_id"] != first["pause_id"]

    events = _pause_events(invoice_id, "manual_review")
    ids = {e.data["pause_id"] for e in events}
    assert {first["pause_id"], second["pause_id"]} <= ids
    assert len(events) == 2
