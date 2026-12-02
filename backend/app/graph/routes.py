"""Arestas condicionais: regras de negócio puras (sem banco e sem IA)."""

from app.config import settings

# Decisões de valor e limite NÃO são tomadas pelo LLM: são código nestas funções.


def after_classify(state: dict) -> str:
    if state.get("review_reason"):
        return "manual_review"
    if state.get("doc_type") == "nota_fiscal":
        return "extract_invoice"
    return "reject_document"


def after_validate(state: dict) -> str:
    errors = state.get("validation_errors") or []
    if not errors:
        return "match_purchase_order"
    # Este é o caminho de volta do loop extrair → validar.
    if state.get("extraction_attempts", 0) < settings.max_extraction_attempts:
        return "extract_invoice"
    return "manual_review"


def after_match(state: dict) -> str:
    if state.get("review_reason"):
        return "manual_review"
    result = state.get("match_result")
    if result in ("supplier_not_found", "po_not_found"):
        return "manual_review"
    if result == "divergence":
        return "draft_supplier_email"
    # Só "match" segue para pagamento/aprovação. Qualquer valor inesperado é
    # tratado como revisão manual, nunca como pagamento automático.
    if result != "match":
        return "manual_review"
    total = int((state.get("extracted") or {}).get("total_cents") or 0)
    if total > settings.approval_threshold_cents:
        return "manager_approval"
    return "schedule_payment"


def after_manager_approval(state: dict) -> str:
    decision = state.get("human_decision") or {}
    if decision.get("action") == "approve":
        return "schedule_payment"
    return "reject_document"


def after_email_review(state: dict) -> str:
    decision = state.get("human_decision") or {}
    if decision.get("action") == "send_email":
        return "mark_supplier_contacted"
    return "reject_document"


def after_manual_review(state: dict) -> str:
    decision = state.get("human_decision") or {}
    if decision.get("action") == "resubmit":
        return "validate_extraction"
    return "reject_document"
