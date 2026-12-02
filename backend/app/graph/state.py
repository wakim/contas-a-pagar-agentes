"""Estado do grafo. Só tipos serializáveis em JSON (datas como string ISO)."""

from typing import TypedDict


class InvoiceState(TypedDict, total=False):
    invoice_id: str
    pdf_text: str
    doc_type: str  # "nota_fiscal" | "outro"
    extracted: dict | None  # InvoiceExtraction.model_dump(mode="json")
    validation_errors: list[str]
    extraction_attempts: int
    supplier_id: str | None
    purchase_order_id: str | None
    match_result: str  # match | divergence | supplier_not_found | po_not_found
    divergences: list[dict]
    email_draft: dict | None  # {"to": ..., "subject": ..., "body": ...}
    human_decision: dict | None  # último resume recebido
    final_status: str
    # Campos auxiliares (motivos legíveis para eventos e revisão manual).
    classification_reason: str
    match_reason: str
    reject_reason: str
    review_reason: str
