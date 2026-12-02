from app.config import settings
from app.graph.routes import (
    after_classify,
    after_email_review,
    after_manual_review,
    after_manager_approval,
    after_match,
    after_validate,
)


def test_after_classify():
    assert after_classify({"doc_type": "nota_fiscal"}) == "extract_invoice"
    assert after_classify({"doc_type": "outro"}) == "reject_document"
    assert after_classify({}) == "reject_document"
    # Review reason (PDF grande/corrompido ou LLM indisponível) vence o doc_type.
    assert (
        after_classify({"doc_type": "nota_fiscal", "review_reason": "x"})
        == "manual_review"
    )


def test_after_validate_all_branches():
    assert after_validate({"validation_errors": [], "extraction_attempts": 1}) == "match_purchase_order"
    assert (
        after_validate(
            {
                "validation_errors": ["erro"],
                "extraction_attempts": settings.max_extraction_attempts - 1,
            }
        )
        == "extract_invoice"
    )
    assert (
        after_validate(
            {
                "validation_errors": ["erro"],
                "extraction_attempts": settings.max_extraction_attempts,
            }
        )
        == "manual_review"
    )


def test_after_match_all_branches():
    assert after_match({"match_result": "match", "extracted": {"total_cents": 1000}}) == "schedule_payment"
    assert (
        after_match(
            {
                "match_result": "match",
                "extracted": {"total_cents": settings.approval_threshold_cents + 1},
            }
        )
        == "manager_approval"
    )
    assert after_match({"match_result": "divergence"}) == "draft_supplier_email"
    assert after_match({"match_result": "supplier_not_found"}) == "manual_review"
    assert after_match({"match_result": "po_not_found"}) == "manual_review"
    # Valor inesperado ou review_reason nunca caem em pagamento automático.
    assert after_match({"match_result": "inesperado"}) == "manual_review"
    assert (
        after_match({"match_result": "match", "review_reason": "vencimento"})
        == "manual_review"
    )


def test_after_manager_approval():
    assert after_manager_approval({"human_decision": {"action": "approve"}}) == "schedule_payment"
    assert after_manager_approval({"human_decision": {"action": "reject"}}) == "reject_document"
    assert after_manager_approval({}) == "reject_document"


def test_after_email_review():
    assert after_email_review({"human_decision": {"action": "send_email"}}) == "mark_supplier_contacted"
    assert after_email_review({"human_decision": {"action": "discard"}}) == "reject_document"
    assert after_email_review({}) == "reject_document"


def test_after_manual_review():
    assert after_manual_review({"human_decision": {"action": "resubmit"}}) == "validate_extraction"
    assert after_manual_review({"human_decision": {"action": "reject"}}) == "reject_document"
    assert after_manual_review({}) == "reject_document"
