"""Modelos Pydantic das respostas da API (dinheiro em centavos)."""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SupplierOut(ORMModel):
    id: str
    name: str
    cnpj: str
    email: str


class PurchaseOrderItemOut(ORMModel):
    id: str
    description: str
    quantity: float
    unit_price_cents: int


class PurchaseOrderOut(ORMModel):
    id: str
    number: str
    status: str
    total_cents: int
    created_at: datetime
    supplier: SupplierOut | None = None
    items: list[PurchaseOrderItemOut] = []


class InvoiceOut(ORMModel):
    id: str
    original_filename: str | None
    stored_path: str
    sha256: str
    status: str
    doc_type: str | None = None
    extracted_data: dict[str, Any] | None = None
    validation_errors: list[str] | None = None
    divergences: list[dict[str, Any]] | None = None
    extraction_attempts: int = 0
    supplier_id: str | None = None
    purchase_order_id: str | None = None
    pending_action: dict[str, Any] | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class InvoiceEventOut(ORMModel):
    id: str
    node: str
    kind: str
    message: str
    data: dict[str, Any] | None = None
    created_at: datetime


class ScheduledPaymentOut(ORMModel):
    id: str
    amount_cents: int
    due_date: date
    created_at: datetime


class SupplierEmailOut(ORMModel):
    id: str
    to_email: str
    subject: str
    body: str
    status: str
    created_at: datetime


class InvoiceDetail(InvoiceOut):
    supplier: SupplierOut | None = None
    purchase_order: PurchaseOrderOut | None = None
    events: list[InvoiceEventOut] = []
    scheduled_payment: ScheduledPaymentOut | None = None
    emails: list[SupplierEmailOut] = []


class DecisionRequest(BaseModel):
    action: str
    comment: str | None = None
    email: dict[str, str] | None = None
    corrected_data: dict[str, Any] | None = None


class SampleOut(BaseModel):
    name: str
    description: str
    expected_status: str
    url: str


class HealthOut(BaseModel):
    status: str
    db: bool
    llm_provider: str
