"""Schemas Pydantic usados na saída estruturada do LLM."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


class Classification(BaseModel):
    doc_type: Literal["nota_fiscal", "outro"]
    reason: str


class InvoiceItem(BaseModel):
    description: str
    quantity: Decimal
    unit_price_cents: int
    total_cents: int


class InvoiceExtraction(BaseModel):
    document_number: str
    series: str | None = None
    issue_date: date
    due_date: date | None = None
    supplier_name: str
    supplier_cnpj: str  # só dígitos, 14 caracteres
    buyer_cnpj: str | None = None
    purchase_order_number: str | None = None
    items: list[InvoiceItem]
    total_cents: int


class SupplierEmail(BaseModel):
    subject: str
    body: str
