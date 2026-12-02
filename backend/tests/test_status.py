"""Enums e máquina de estados explícita (P1-1)."""

import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import events
from app.db import SessionLocal, engine
from app.domain.status import (
    ACTIONS_BY_STATUS,
    ALLOWED_TRANSITIONS,
    InvoiceStatus,
    InvalidTransition,
    can_transition,
    transition,
)
from app.models import Invoice


class FakeInvoice:
    def __init__(self, status: str):
        self.status = status


def test_allowed_transitions_are_applied():
    invoice = FakeInvoice(InvoiceStatus.RECEIVED)
    transition(invoice, "PROCESSING")
    assert invoice.status == "PROCESSING"
    transition(invoice, "WAITING_APPROVAL")
    assert invoice.status == "WAITING_APPROVAL"
    transition(invoice, "PROCESSING")
    transition(invoice, "SCHEDULED")
    assert invoice.status == "SCHEDULED"


def test_same_status_is_idempotent():
    invoice = FakeInvoice("PROCESSING")
    transition(invoice, "PROCESSING")
    assert invoice.status == "PROCESSING"


@pytest.mark.parametrize(
    "current,new",
    [
        ("SCHEDULED", "PROCESSING"),
        ("REJECTED", "SCHEDULED"),
        ("RECEIVED", "SCHEDULED"),
        ("WAITING_APPROVAL", "SCHEDULED"),
    ],
)
def test_forbidden_transitions_raise(current, new):
    invoice = FakeInvoice(current)
    assert can_transition(current, new) is False
    with pytest.raises(InvalidTransition):
        transition(invoice, new)
    assert invoice.status == current


def test_unknown_status_is_rejected():
    with pytest.raises(ValueError):
        can_transition("RECEIVED", "NAO_EXISTE")


def test_single_actions_table_covers_waiting_statuses():
    assert set(ACTIONS_BY_STATUS) == {
        InvoiceStatus.WAITING_APPROVAL,
        InvoiceStatus.WAITING_EMAIL_REVIEW,
        InvoiceStatus.WAITING_MANUAL_REVIEW,
    }
    assert ACTIONS_BY_STATUS[InvoiceStatus.WAITING_APPROVAL] == {
        "approve",
        "reject",
    }
    # Todo status terminal não sai para lugar nenhum.
    for terminal in (
        InvoiceStatus.SCHEDULED,
        InvoiceStatus.SUPPLIER_CONTACTED,
        InvoiceStatus.REJECTED,
    ):
        assert ALLOWED_TRANSITIONS[terminal] == frozenset()


def test_invalid_status_is_rejected_by_database_constraint():
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO invoices "
                    "(id, original_filename, stored_path, sha256, status, "
                    " extraction_attempts, created_at, updated_at) "
                    "VALUES (:id, 'x.pdf', 'x.pdf', :sha, 'INVALIDO', 0, :now, :now)"
                ),
                {
                    "id": uuid.uuid4(),
                    "sha": uuid.uuid4().hex,
                    "now": datetime.now(timezone.utc),
                },
            )


def test_invalid_event_kind_is_rejected_before_and_by_database():
    invoice_id = str(uuid.uuid4())
    with SessionLocal() as session:
        session.add(
            Invoice(
                id=uuid.UUID(invoice_id),
                original_filename="x.pdf",
                stored_path="x.pdf",
                sha256=uuid.uuid4().hex,
                status="RECEIVED",
            )
        )
        session.commit()

    with pytest.raises(ValueError):
        events.log(invoice_id, "teste", "invalido", "não deveria gravar")

    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO invoice_events "
                    "(id, invoice_id, node, kind, message, created_at) "
                    "VALUES (:id, :invoice_id, 'teste', 'invalido', 'x', :now)"
                ),
                {
                    "id": uuid.uuid4(),
                    "invoice_id": uuid.UUID(invoice_id),
                    "now": datetime.now(timezone.utc),
                },
            )
