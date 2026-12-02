"""Modelos Pydantic das respostas da API (dinheiro em centavos)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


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
    quantity: Decimal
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


class InvoiceListItem(ORMModel):
    """Payload enxuto da lista e da fila: sem JSON pesado nem caminho interno."""

    id: str
    original_filename: str | None
    status: str
    doc_type: str | None = None
    extraction_attempts: int = 0
    supplier_id: str | None = None
    purchase_order_id: str | None = None
    error_message: str | None = None
    supplier_name: str | None = None
    document_number: str | None = None
    total_cents: int | None = None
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


class PurchaseOrderItemIn(BaseModel):
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(gt=0)
    unit_price_cents: int = Field(ge=0)

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A descrição do item é obrigatória.")
        return value


class PurchaseOrderCreate(BaseModel):
    number: str = Field(min_length=1, max_length=50)
    supplier_id: UUID
    status: Literal["open", "closed"] = "open"
    items: list[PurchaseOrderItemIn] = Field(min_length=1)

    @field_validator("number")
    @classmethod
    def strip_number(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("O número do pedido é obrigatório.")
        return value


class SampleOut(BaseModel):
    name: str
    description: str
    expected_status: str
    url: str


class HealthOut(BaseModel):
    status: str
    db: bool
    llm_provider: str


class AppConfigOut(BaseModel):
    """Configuração pública que a interface precisa para não repetir regras."""

    approval_threshold_cents: int
    max_extraction_attempts: int
    llm_provider: str


class QueueCountOut(BaseModel):
    count: int
    by_status: dict[str, int] = {}
