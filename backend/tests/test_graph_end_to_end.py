"""Executa os seis exemplos de ponta a ponta com o LLM mock."""

import json
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.graph import runner
from app.models import Invoice, InvoiceEvent, ScheduledPayment, SupplierEmail

EXPECTED = json.loads((settings.samples_path / "expected.json").read_text(encoding="utf-8"))


def attempts_of(invoice_id: str) -> int:
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        return invoice.extraction_attempts if invoice else -1


def email_of(invoice_id: str) -> SupplierEmail | None:
    with SessionLocal() as session:
        return session.scalar(
            select(SupplierEmail).where(SupplierEmail.invoice_id == uuid.UUID(invoice_id))
        )


def payment_of(invoice_id: str) -> ScheduledPayment | None:
    with SessionLocal() as session:
        return session.scalar(
            select(ScheduledPayment).where(
                ScheduledPayment.invoice_id == uuid.UUID(invoice_id)
            )
        )


@pytest.mark.parametrize("sample_name,expected_status", sorted(EXPECTED.items()))
def test_sample_reaches_expected_status(helpers, sample_name, expected_status):
    make_invoice, status_of = helpers
    invoice_id = make_invoice(sample_name)
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == expected_status


def test_sample_01_has_two_extraction_attempts_and_payment(helpers):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "SCHEDULED"
    assert attempts_of(invoice_id) == 2  # MOCK_FIRST_ATTEMPT_ERROR
    assert payment_of(invoice_id) is not None


def test_sample_02_approval_and_rejection(helpers, decide):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("02_nf_ok_acima_limite.pdf")
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "WAITING_APPROVAL"
    runner.resume_run(invoice_id, decide(invoice_id, {"action": "approve", "comment": "OK"}))
    assert status_of(invoice_id) == "SCHEDULED"

    other = make_invoice("02_nf_ok_acima_limite.pdf")
    runner.start_run(other)
    runner.resume_run(
        other, decide(other, {"action": "reject", "comment": "Fora do orçamento"})
    )
    assert status_of(other) == "REJECTED"


def test_pause_event_is_not_duplicated_on_resume(helpers, decide):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("02_nf_ok_acima_limite.pdf")
    runner.start_run(invoice_id)

    def pause_events() -> list[InvoiceEvent]:
        with SessionLocal() as session:
            return list(
                session.scalars(
                    select(InvoiceEvent).where(
                        InvoiceEvent.invoice_id == uuid.UUID(invoice_id),
                        InvoiceEvent.node == "manager_approval",
                        InvoiceEvent.kind == "info",
                    )
                )
            )

    before = pause_events()
    assert len(before) == 1
    pause_id = before[0].data["pause_id"]
    assert pause_id

    runner.resume_run(invoice_id, decide(invoice_id, {"action": "approve"}))
    assert status_of(invoice_id) == "SCHEDULED"
    after = pause_events()
    assert len(after) == 1  # o replay do interrupt não duplica o evento
    assert after[0].data["pause_id"] == pause_id


def test_sample_03_edited_email_is_sent(helpers, decide):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("03_nf_divergencia_preco.pdf")
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "WAITING_EMAIL_REVIEW"
    runner.resume_run(
        invoice_id,
        decide(
            invoice_id,
            {
                "action": "send_email",
                "email": {"subject": "Assunto editado pelo gestor", "body": "Corpo revisado."},
            },
        ),
    )
    assert status_of(invoice_id) == "SUPPLIER_CONTACTED"
    email = email_of(invoice_id)
    assert email.subject == "Assunto editado pelo gestor"
    assert email.body == "Corpo revisado."
    assert email.status == "sent_simulated"


def test_sample_04_three_attempts_then_manual_correction(helpers, decide):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("04_nf_total_inconsistente.pdf")
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "WAITING_MANUAL_REVIEW"
    assert attempts_of(invoice_id) == 3

    runner.resume_run(
        invoice_id,
        decide(
            invoice_id,
            {
                "action": "resubmit",
                "corrected_data": {
                    "document_number": "000901",
                    "series": "1",
                    "issue_date": (date.today() - timedelta(days=5)).isoformat(),
                    "supplier_name": "Gráfica Aurora Ltda",
                    "supplier_cnpj": json.loads(
                        (settings.samples_path / "fixtures.json").read_text(encoding="utf-8")
                    )["suppliers"][3]["cnpj"],
                    "purchase_order_number": "PO-1004",
                    "items": [
                        {
                            "description": "Cartão de visita couchê (cento)",
                            "quantity": "500",
                            "unit_price_cents": 320,
                            "total_cents": 160000,
                        }
                    ],
                    "total_cents": 160000,
                },
            },
        ),
    )
    assert status_of(invoice_id) == "SCHEDULED"


def test_sample_05_manual_reject(helpers, decide):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("05_nf_fornecedor_desconhecido.pdf")
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "WAITING_MANUAL_REVIEW"
    runner.resume_run(
        invoice_id, decide(invoice_id, {"action": "reject", "comment": "Fornecedor não cadastrado"})
    )
    assert status_of(invoice_id) == "REJECTED"


def test_extract_events_store_payload_and_validation_errors_per_attempt(helpers):
    make_invoice, status_of = helpers
    invoice_id = make_invoice("04_nf_total_inconsistente.pdf")
    runner.start_run(invoice_id)
    assert status_of(invoice_id) == "WAITING_MANUAL_REVIEW"

    with SessionLocal() as session:
        extracts = list(
            session.scalars(
                select(InvoiceEvent)
                .where(
                    InvoiceEvent.invoice_id == uuid.UUID(invoice_id),
                    InvoiceEvent.node == "extract_invoice",
                )
                .order_by(InvoiceEvent.created_at)
            )
        )
        validates = list(
            session.scalars(
                select(InvoiceEvent).where(
                    InvoiceEvent.invoice_id == uuid.UUID(invoice_id),
                    InvoiceEvent.node == "validate_extraction",
                )
            )
        )

    assert [event.data["attempt"] for event in extracts] == [1, 2, 3]
    assert all(event.data.get("payload") for event in extracts)
    totals = [event.data["payload"]["total_cents"] for event in extracts]
    assert totals[0] != 186000  # mock troca dígitos na 1ª tentativa
    assert totals[1:] == [186000, 186000]
    assert {event.data["attempt"] for event in validates} == {1, 2, 3}
    assert all(event.data["errors"] for event in validates)
