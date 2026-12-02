"""Tabelas SQLAlchemy. Dinheiro sempre em centavos (int)."""

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.domain.status import (
    DocType,
    EmailStatus,
    InvoiceEventKind,
    InvoiceStatus,
    PurchaseOrderStatus,
)


def new_id() -> uuid.UUID:
    return uuid.uuid4()


def utcnow() -> datetime:
    """Sempre UTC com timezone, para o frontend converter para o horário local."""
    return datetime.now(timezone.utc)


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    cnpj: Mapped[str] = mapped_column(String(14), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(Text, nullable=False)


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'closed')", name="ck_purchase_orders_status"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    number: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default=PurchaseOrderStatus.OPEN.value
    )
    total_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    supplier: Mapped[Supplier] = relationship()
    items: Mapped[list["PurchaseOrderItem"]] = relationship(
        back_populates="purchase_order", cascade="all, delete-orphan"
    )


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("purchase_orders.id"), nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="items")


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(
            "status IN ('RECEIVED', 'PROCESSING', 'WAITING_APPROVAL', "
            "'WAITING_EMAIL_REVIEW', 'WAITING_MANUAL_REVIEW', 'SCHEDULED', "
            "'SUPPLIER_CONTACTED', 'REJECTED', 'FAILED')",
            name="ck_invoices_status",
        ),
        CheckConstraint(
            "doc_type IS NULL OR doc_type IN ('nota_fiscal', 'outro')",
            name="ck_invoices_doc_type",
        ),
        Index("ix_invoices_status_created_at", "status", "created_at"),
        Index("ix_invoices_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    original_filename: Mapped[str | None] = mapped_column(Text)
    stored_path: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default=InvoiceStatus.RECEIVED.value
    )
    doc_type: Mapped[str | None] = mapped_column(Text)
    extracted_data: Mapped[dict | None] = mapped_column(JSONB)
    validation_errors: Mapped[list | None] = mapped_column(JSONB)
    divergences: Mapped[list | None] = mapped_column(JSONB)
    extraction_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("suppliers.id"))
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("purchase_orders.id")
    )
    pending_action: Mapped[dict | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )

    supplier: Mapped[Supplier | None] = relationship()
    purchase_order: Mapped[PurchaseOrder | None] = relationship()
    events: Mapped[list["InvoiceEvent"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan"
    )
    supplier_emails: Mapped[list["SupplierEmail"]] = relationship(
        cascade="all, delete-orphan"
    )
    scheduled_payment: Mapped["ScheduledPayment | None"] = relationship(
        uselist=False, cascade="all, delete-orphan"
    )


class InvoiceEvent(Base):
    __tablename__ = "invoice_events"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('info', 'warning', 'error', 'llm', 'human')",
            name="ck_invoice_events_kind",
        ),
        Index("ix_invoice_events_invoice_id_created_at", "invoice_id", "created_at"),
        Index("ix_invoice_events_kind", "kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id"), nullable=False)
    node: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(
        Text, nullable=False, default=InvoiceEventKind.INFO.value
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    invoice: Mapped[Invoice] = relationship(back_populates="events")


class Decision(Base):
    __tablename__ = "decisions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id"), nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    decided_by: Mapped[str] = mapped_column(Text, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    # Outbox de decisões: a decisão é gravada junto com o status PROCESSING e só
    # depois aplicada ao grafo. Se o processo cair no meio, a recuperação reaplica
    # pelo id (nunca pelo payload solto em memória).
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_error: Mapped[str | None] = mapped_column(Text)


class ScheduledPayment(Base):
    __tablename__ = "scheduled_payments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("invoices.id"), unique=True, nullable=False
    )
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class SupplierEmail(Base):
    __tablename__ = "supplier_emails"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'sent_simulated', 'discarded')",
            name="ck_supplier_emails_status",
        ),
        UniqueConstraint("invoice_id", name="uq_supplier_emails_invoice_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id"), nullable=False)
    to_email: Mapped[str] = mapped_column(Text, nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default=EmailStatus.DRAFT.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

