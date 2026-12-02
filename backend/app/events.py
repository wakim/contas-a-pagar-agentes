"""Linha do tempo e mudança de status da nota."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.domain.status import InvoiceEventKind, transition
from app.models import Invoice, InvoiceEvent, utcnow


def _uuid(invoice_id: str | uuid.UUID) -> uuid.UUID:
    return invoice_id if isinstance(invoice_id, uuid.UUID) else uuid.UUID(str(invoice_id))


def log(
    invoice_id: str | uuid.UUID,
    node: str,
    kind: str,
    message: str,
    data: dict[str, Any] | None = None,
    session: Session | None = None,
) -> None:
    """Grava um evento. Se receber uma sessão, reaproveita-a (sem abrir outra)."""
    # Rejeita kind inválido antes de tocar no banco (o CHECK é a segunda barreira).
    kind_value = InvoiceEventKind(kind).value
    if session is not None:
        session.add(
            InvoiceEvent(
                id=uuid.uuid4(),
                invoice_id=_uuid(invoice_id),
                node=node,
                kind=kind_value,
                message=message,
                data=data,
                created_at=utcnow(),
            )
        )
        session.commit()
        return
    with SessionLocal() as s:
        log(invoice_id, node, kind_value, message, data, session=s)


def set_status(
    invoice_id: str | uuid.UUID,
    status: str,
    session: Session | None = None,
    error_message: str | None = None,
) -> None:
    """Atualiza status pela máquina de estados, sem criar eventos duplicados."""
    if session is not None:
        invoice = session.get(Invoice, _uuid(invoice_id))
        if invoice is not None:
            transition(invoice, status)
            invoice.updated_at = utcnow()
            if error_message is not None:
                invoice.error_message = error_message
        session.commit()
        return
    with SessionLocal() as s:
        set_status(invoice_id, status, session=s, error_message=error_message)
