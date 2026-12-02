"""Nós do grafo. Cada nó devolve só as chaves que mudou no estado."""

import uuid
from datetime import date, timedelta
from pathlib import Path

import pdfplumber
from langgraph.types import interrupt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import events
from app.config import settings
from app.db import SessionLocal
from app.domain import matching, validation
from app.domain.status import transition
from app.llm import client
from app.llm.schemas import InvoiceExtraction
from app.models import (
    Invoice,
    InvoiceEvent,
    PurchaseOrder,
    ScheduledPayment,
    Supplier,
    SupplierEmail,
)

WAITING_STATUS = {
    "manager_approval": "WAITING_APPROVAL",
    "review_supplier_email": "WAITING_EMAIL_REVIEW",
    "manual_review": "WAITING_MANUAL_REVIEW",
}


def _invoice(session: Session, invoice_id: str) -> Invoice:
    return session.get(Invoice, uuid.UUID(str(invoice_id)))


def _prepare_waiting(invoice_id: str, node: str, payload: dict) -> None:
    """Efeitos antes do interrupt(): idempotentes (não inserem eventos duplicados).

    Ao retomar, o nó roda de novo e a API já mudou o status para PROCESSING. Para
    não repetir o evento "pausada", comparamos pausas e decisões humanas deste nó:
    se já há uma pausa sem a decisão correspondente, este é o replay do interrupt.
    """
    status = WAITING_STATUS[node]
    with SessionLocal() as session:
        invoice = _invoice(session, invoice_id)
        if invoice is None:
            return
        pauses = session.scalar(
            select(func.count(InvoiceEvent.id)).where(
                InvoiceEvent.invoice_id == invoice.id,
                InvoiceEvent.node == node,
                InvoiceEvent.message.like("Execução pausada:%"),
            )
        )
        decisions = session.scalar(
            select(func.count(InvoiceEvent.id)).where(
                InvoiceEvent.invoice_id == invoice.id,
                InvoiceEvent.node == node,
                InvoiceEvent.kind == "human",
            )
        )
        first_pause = (pauses or 0) <= (decisions or 0)

        # Na retomada (replay) a decisão já foi gravada e a API já mudou o status
        # para PROCESSING: não voltamos a marcar WAITING_* nem a mexer no pending.
        if first_pause:
            transition(invoice, status)
            invoice.pending_action = payload
            session.commit()
            events.log(
                invoice_id,
                node,
                "info",
                f"Execução pausada: {status}. Aguardando decisão do gestor.",
                {"status": status},
                session=session,
            )


# ---------------------------------------------------------------------------
# Nós sem IA
# ---------------------------------------------------------------------------


def load_pdf_text(state: dict) -> dict:
    """Lê o PDF. Sem IA: pdfplumber já devolve o texto."""
    invoice_id = state["invoice_id"]
    with SessionLocal() as session:
        invoice = _invoice(session, invoice_id)
        path = settings.storage_path / (invoice.stored_path if invoice else "")
        events.set_status(invoice_id, "PROCESSING", session=session)

    if not path.is_file():
        reason = "PDF sem texto (escaneado não é suportado)"
        events.log(invoice_id, "load_pdf_text", "error", reason)
        return {"pdf_text": "", "doc_type": "outro", "classification_reason": reason}

    text_parts: list[str] = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            text_parts.append(page.extract_text() or "")
    text = "\n".join(text_parts).strip()
    if not text:
        reason = "PDF sem texto (escaneado não é suportado)"
        events.log(invoice_id, "load_pdf_text", "error", reason)
        return {"pdf_text": "", "doc_type": "outro", "classification_reason": reason}

    events.log(
        invoice_id,
        "load_pdf_text",
        "info",
        f"Texto extraído do PDF ({len(text)} caracteres).",
    )
    return {"pdf_text": text}


def validate_extraction(state: dict) -> dict:
    """Valida com regras determinísticas. Sem IA e sem chamada de rede."""
    errors = validation.validate(state.get("extracted") or {})
    with SessionLocal() as session:
        invoice = _invoice(session, state["invoice_id"])
        if invoice:
            invoice.validation_errors = errors
            session.commit()
    kind = "warning" if errors else "info"
    message = (
        f"Extração validada com {len(errors)} erro(s)."
        if errors
        else "Extração validada sem erros."
    )
    events.log(state["invoice_id"], "validate_extraction", kind, message, {"errors": errors})
    return {"validation_errors": errors}


def match_purchase_order(state: dict) -> dict:
    """Confere nota × pedido no ERP simulado. Sem IA: só regras e SQL."""
    invoice_id = state["invoice_id"]
    with SessionLocal() as session:
        result = matching.match(session, state.get("extracted") or {})
        invoice = _invoice(session, invoice_id)
        if invoice:
            invoice.supplier_id = (
                uuid.UUID(result.supplier_id) if result.supplier_id else None
            )
            invoice.purchase_order_id = (
                uuid.UUID(result.purchase_order_id) if result.purchase_order_id else None
            )
            invoice.divergences = result.divergences
            session.commit()
        events.log(
            invoice_id,
            "match_purchase_order",
            "warning" if result.result != "match" else "info",
            f"Conferência com o pedido: {result.result}.",
            {
                "result": result.result,
                "divergences": result.divergences,
                "reason": result.reason,
            },
            session=session,
        )
    return {
        "match_result": result.result,
        "supplier_id": result.supplier_id,
        "purchase_order_id": result.purchase_order_id,
        "divergences": result.divergences,
        "match_reason": result.reason or "",
    }


def schedule_payment(state: dict) -> dict:
    """Agenda o pagamento (idempotente). Sem IA."""
    invoice_id = state["invoice_id"]
    extracted = state.get("extracted") or {}
    due_raw = extracted.get("due_date")
    try:
        due_date = date.fromisoformat(str(due_raw)[:10]) if due_raw else date.today() + timedelta(days=30)
    except ValueError:
        due_date = date.today() + timedelta(days=30)

    with SessionLocal() as session:
        existing = session.scalar(
            select(ScheduledPayment).where(ScheduledPayment.invoice_id == uuid.UUID(invoice_id))
        )
        if existing is None:
            session.add(
                ScheduledPayment(
                    id=uuid.uuid4(),
                    invoice_id=uuid.UUID(invoice_id),
                    amount_cents=int(extracted.get("total_cents") or 0),
                    due_date=due_date,
                )
            )
            session.commit()
            events.log(
                invoice_id,
                "schedule_payment",
                "info",
                f"Pagamento agendado para {due_date.isoformat()}.",
                {"amount_cents": int(extracted.get("total_cents") or 0)},
                session=session,
            )
        events.set_status(invoice_id, "SCHEDULED", session=session)
    return {"final_status": "SCHEDULED"}


def mark_supplier_contacted(state: dict) -> dict:
    """Marca o envio como simulado. Nunca envia e-mail de verdade."""
    invoice_id = state["invoice_id"]
    with SessionLocal() as session:
        emails = list(
            session.scalars(
                select(SupplierEmail).where(SupplierEmail.invoice_id == uuid.UUID(invoice_id))
            )
        )
        for email in emails:
            if email.status == "draft":
                email.status = "sent_simulated"
                session.commit()
                events.log(
                    invoice_id,
                    "mark_supplier_contacted",
                    "info",
                    "E-mail ao fornecedor registrado como enviado (simulação).",
                    {"to_email": email.to_email, "subject": email.subject},
                    session=session,
                )
                break
        events.set_status(invoice_id, "SUPPLIER_CONTACTED", session=session)
    return {"final_status": "SUPPLIER_CONTACTED"}


def reject_document(state: dict) -> dict:
    """Rejeita a nota e registra o motivo. Sem IA."""
    invoice_id = state["invoice_id"]
    decision = state.get("human_decision") or {}
    reason = (
        state.get("reject_reason")
        or state.get("classification_reason")
        or decision.get("comment")
        or "Documento rejeitado."
    )
    with SessionLocal() as session:
        events.set_status(invoice_id, "REJECTED", session=session)
        events.log(
            invoice_id,
            "reject_document",
            "warning",
            f"Nota rejeitada: {reason}",
            session=session,
        )
    return {"final_status": "REJECTED", "reject_reason": reason}


# ---------------------------------------------------------------------------
# Nós com IA
# ---------------------------------------------------------------------------


def classify_document(state: dict) -> dict:
    """Classifica o documento — usa IA (ou o mock)."""
    if state.get("doc_type") == "outro":
        events.log(
            state["invoice_id"],
            "classify_document",
            "info",
            "Classificação automática pulada: PDF sem texto.",
        )
        return {"doc_type": "outro"}
    result = client.classify(state["pdf_text"], state["invoice_id"])
    with SessionLocal() as session:
        invoice = _invoice(session, state["invoice_id"])
        if invoice:
            invoice.doc_type = result.doc_type
            session.commit()
    events.log(
        state["invoice_id"],
        "classify_document",
        "info",
        f"Documento classificado como {result.doc_type}: {result.reason}",
    )
    return {"doc_type": result.doc_type, "classification_reason": result.reason}


def extract_invoice(state: dict) -> dict:
    """Extrai dados — usa IA. Recebe os erros da validação como feedback do loop."""
    invoice_id = state["invoice_id"]
    attempts = int(state.get("extraction_attempts") or 0) + 1
    errors = state.get("validation_errors") or []
    result = client.extract(state["pdf_text"], errors, invoice_id)
    dumped = result.model_dump(mode="json")
    with SessionLocal() as session:
        invoice = _invoice(session, invoice_id)
        if invoice:
            invoice.extracted_data = dumped
            invoice.extraction_attempts = attempts
            session.commit()
    events.log(
        invoice_id,
        "extract_invoice",
        "info",
        f"Extração concluída (tentativa {attempts}).",
        {"attempt": attempts, "previous_errors": errors},
    )
    return {"extracted": dumped, "extraction_attempts": attempts, "validation_errors": errors}


def draft_supplier_email(state: dict) -> dict:
    """Redige o e-mail — usa IA, mas o envio depende do gestor."""
    invoice_id = state["invoice_id"]
    with SessionLocal() as session:
        invoice = _invoice(session, invoice_id)
        supplier = session.get(Supplier, uuid.UUID(state["supplier_id"])) if state.get("supplier_id") else None
        supplier_name = supplier.name if supplier else "fornecedor"
        to_email = supplier.email if supplier else ""
        number = (state.get("extracted") or {}).get("document_number", "")
        po = (state.get("extracted") or {}).get("purchase_order_number") or "não informado"

    result = client.draft_email(
        supplier_name, number, po, state.get("divergences") or [], invoice_id
    )
    draft = {"to": to_email, "subject": result.subject, "body": result.body}
    with SessionLocal() as session:
        existing = session.scalar(
            select(SupplierEmail).where(SupplierEmail.invoice_id == uuid.UUID(invoice_id))
        )
        if existing:
            existing.to_email = to_email
            existing.subject = result.subject
            existing.body = result.body
            existing.status = "draft"
        else:
            session.add(
                SupplierEmail(
                    id=uuid.uuid4(),
                    invoice_id=uuid.UUID(invoice_id),
                    to_email=to_email,
                    subject=result.subject,
                    body=result.body,
                    status="draft",
                )
            )
        session.commit()
    events.log(invoice_id, "draft_supplier_email", "info", "Rascunho de e-mail criado.")
    return {"email_draft": draft}


# ---------------------------------------------------------------------------
# Nós com pausa para humano (interrupt)
# ---------------------------------------------------------------------------


def manager_approval(state: dict) -> dict:
    """Pausa para o gestor aprovar valor acima do limite.

    Pegaadinha do interrupt(): ao retomar, este nó roda de novo do início. Por isso
    gravar status/pending_action antes do interrupt é idempotente e o evento de
    "aguardando" só é gravado quando o status muda.
    """
    invoice_id = state["invoice_id"]
    payload = {
        "type": "approval",
        "message": "Aprovar ou rejeitar o pagamento acima do limite?",
        "amount_cents": (state.get("extracted") or {}).get("total_cents"),
        "supplier": (state.get("extracted") or {}).get("supplier_name"),
        "purchase_order": (state.get("extracted") or {}).get("purchase_order_number"),
    }
    _prepare_waiting(invoice_id, "manager_approval", payload)

    decision = interrupt(payload)  # ← retoma com Command(resume=decision)

    with SessionLocal() as session:
        invoice = _invoice(session, invoice_id)
        if invoice:
            invoice.pending_action = None
            session.commit()
    events.log(
        invoice_id,
        "manager_approval",
        "human",
        f"Decisão do gestor: {decision.get('action')}.",
        {"decision": decision},
    )
    return {"human_decision": decision}


def review_supplier_email(state: dict) -> dict:
    """Pausa para o gestor revisar/editar o e-mail antes do envio simulado."""
    invoice_id = state["invoice_id"]
    draft = state.get("email_draft") or {}
    payload = {
        "type": "email_review",
        "message": "Revise o e-mail ao fornecedor antes do envio simulado.",
        "to": draft.get("to"),
        "subject": draft.get("subject"),
        "body": draft.get("body"),
        "divergences": state.get("divergences") or [],
    }
    _prepare_waiting(invoice_id, "review_supplier_email", payload)

    decision = interrupt(payload)  # ← o gestor pode editar assunto/corpo

    edited = decision.get("email") or {}
    final_draft = {
        "to": draft.get("to"),
        "subject": edited.get("subject") or draft.get("subject") or "",
        "body": edited.get("body") or draft.get("body") or "",
    }
    with SessionLocal() as session:
        invoice = _invoice(session, invoice_id)
        if invoice:
            invoice.pending_action = None
        email = session.scalar(
            select(SupplierEmail).where(SupplierEmail.invoice_id == uuid.UUID(invoice_id))
        )
        if email:
            email.subject = final_draft["subject"]
            email.body = final_draft["body"]
        session.commit()
        events.log(
            invoice_id,
            "review_supplier_email",
            "human",
            f"Decisão do gestor: {decision.get('action')}.",
            {"decision": decision},
            session=session,
        )
    return {"human_decision": decision, "email_draft": final_draft}


def manual_review(state: dict) -> dict:
    """Pausa para correção manual de dados (ou rejeição)."""
    invoice_id = state["invoice_id"]
    payload = {
        "type": "manual_review",
        "message": "Dados precisam de correção manual.",
        "extracted": state.get("extracted"),
        "errors": state.get("validation_errors") or [],
        "reason": state.get("match_reason") or "",
    }
    _prepare_waiting(invoice_id, "manual_review", payload)

    decision = interrupt(payload)  # ← corrected_data ou reject

    result = state.get("extracted") or {}
    if decision.get("action") == "resubmit" and decision.get("corrected_data"):
        result = InvoiceExtraction.model_validate(decision["corrected_data"]).model_dump(
            mode="json"
        )
        with SessionLocal() as session:
            invoice = _invoice(session, invoice_id)
            if invoice:
                invoice.extracted_data = result
                session.commit()
    with SessionLocal() as session:
        invoice = _invoice(session, invoice_id)
        if invoice:
            invoice.pending_action = None
            session.commit()
    events.log(
        invoice_id,
        "manual_review",
        "human",
        f"Decisão do gestor: {decision.get('action')}.",
        {"decision": decision},
    )
    return {"human_decision": decision, "extracted": result, "validation_errors": []}
