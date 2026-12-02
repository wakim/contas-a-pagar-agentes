"""Nós do grafo. Cada nó devolve só as chaves que mudou no estado."""

import uuid
from datetime import date, timedelta
from pathlib import Path

import pdfplumber
from langgraph.types import interrupt
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import events
from app.config import settings
from app.db import SessionLocal
from app.domain import matching, validation
from app.domain.status import transition
from app.llm import client, mock
from app.llm.schemas import InvoiceExtraction
from app.models import (
    Invoice,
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


def _prepare_waiting(invoice_id: str, node: str, payload: dict) -> dict:
    """Efeitos antes do interrupt(): idempotentes por uma chave explícita.

    Cada pausa tem um `pause_id` (uuid) gravado no `pending_action` e no evento.
    Enquanto esse `pending_action` existir, este é o replay do interrupt e nada
    é regravado. Depois da decisão, o próprio nó limpa o `pending_action`; a
    próxima pausa ganha um `pause_id` novo. Não há mais contagem de eventos.
    """
    status = WAITING_STATUS[node]
    with SessionLocal() as session:
        invoice = _invoice(session, invoice_id)
        if invoice is None:
            return payload

        existing = invoice.pending_action or {}
        if existing.get("node") == node and existing.get("pause_id"):
            # Replay: devolve exatamente a pausa já registrada, sem novo evento.
            return existing

        effective = {**payload, "node": node, "pause_id": str(uuid.uuid4())}
        transition(invoice, status)
        invoice.pending_action = effective
        session.commit()
        events.log(
            invoice_id,
            node,
            "info",
            f"Execução pausada: {status}. Aguardando decisão do gestor.",
            {"status": status, "pause_id": effective["pause_id"]},
            session=session,
        )
        return effective


# ---------------------------------------------------------------------------
# Nós sem IA
# ---------------------------------------------------------------------------


def load_pdf_text(state: dict) -> dict:
    """Lê o PDF. Sem IA: pdfplumber já devolve o texto.

    Limites de páginas/caracteres e PDF corrompido viram revisão manual com um
    motivo legível; o grafo não fica preso nem cai em FAILED por causa do arquivo.
    """
    invoice_id = state["invoice_id"]
    with SessionLocal() as session:
        invoice = _invoice(session, invoice_id)
        path = settings.storage_path / (invoice.stored_path if invoice else "")
        events.set_status(invoice_id, "PROCESSING", session=session)

    def review(reason: str) -> dict:
        events.log(invoice_id, "load_pdf_text", "error", reason)
        return {
            "pdf_text": "",
            "review_reason": reason,
            "classification_reason": reason,
        }

    def not_a_text_pdf(reason: str) -> dict:
        events.log(invoice_id, "load_pdf_text", "error", reason)
        return {"pdf_text": "", "doc_type": "outro", "classification_reason": reason}

    if not path.is_file():
        return not_a_text_pdf("PDF sem texto (escaneado não é suportado)")

    text_parts: list[str] = []
    total_chars = 0
    try:
        with pdfplumber.open(str(path)) as pdf:
            pages = pdf.pages
            if len(pages) > settings.max_pdf_pages:
                return review(
                    f"PDF com {len(pages)} páginas; o limite é "
                    f"{settings.max_pdf_pages}. Encaminhado para revisão manual."
                )
            for page in pages:
                part = page.extract_text() or ""
                total_chars += len(part)
                if total_chars > settings.max_pdf_chars:
                    return review(
                        "O texto do PDF excede o limite de "
                        f"{settings.max_pdf_chars} caracteres. Encaminhado para "
                        "revisão manual."
                    )
                text_parts.append(part)
    except Exception as exc:
        return review(
            "Não foi possível ler o PDF (arquivo corrompido ou protegido). "
            f"Detalhe: {type(exc).__name__}."
        )

    text = "\n".join(text_parts).strip()
    if not text:
        return not_a_text_pdf("PDF sem texto (escaneado não é suportado)")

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
    events.log(
        state["invoice_id"],
        "validate_extraction",
        kind,
        message,
        {"attempt": state.get("extraction_attempts"), "errors": errors},
    )
    return {"validation_errors": errors}


def match_purchase_order(state: dict) -> dict:
    """Confere nota × pedido no ERP simulado. Sem IA: só regras e SQL."""
    invoice_id = state["invoice_id"]
    extracted = state.get("extracted") or {}
    with SessionLocal() as session:
        result = matching.match(session, extracted)
        duplicate_id = matching.find_business_duplicate(session, invoice_id, extracted)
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
        if duplicate_id:
            # Duplicidade de negócio (CNPJ + número): avisa, mas não bloqueia.
            events.log(
                invoice_id,
                "match_purchase_order",
                "warning",
                "Possível nota duplicada: já existe outra nota com o mesmo CNPJ "
                "e número.",
                {"duplicate_invoice_id": str(duplicate_id)},
                session=session,
            )

    review_reason = ""
    due_raw = extracted.get("due_date")
    if due_raw:
        try:
            due = date.fromisoformat(str(due_raw)[:10])
        except ValueError:
            due = None
        if due is not None and due < date.today():
            review_reason = (
                f"Vencimento ({due.isoformat()}) está no passado; "
                "encaminhado para revisão manual."
            )

    output = {
        "match_result": result.result,
        "supplier_id": result.supplier_id,
        "purchase_order_id": result.purchase_order_id,
        "divergences": result.divergences,
        "match_reason": result.reason or "",
    }
    if review_reason:
        output["review_reason"] = review_reason
        events.log(invoice_id, "match_purchase_order", "warning", review_reason)
    return output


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
        # Chave explícita: uma linha por nota. Checa antes para não repetir o
        # evento; ON CONFLICT cobre a corrida entre duas retomadas.
        existing = session.scalar(
            select(ScheduledPayment.id).where(
                ScheduledPayment.invoice_id == uuid.UUID(invoice_id)
            )
        )
        result = session.execute(
            insert(ScheduledPayment)
            .values(
                id=uuid.uuid4(),
                invoice_id=uuid.UUID(invoice_id),
                amount_cents=int(extracted.get("total_cents") or 0),
                due_date=due_date,
            )
            .on_conflict_do_nothing(index_elements=["invoice_id"])
        )
        if existing is None and result.rowcount:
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
    if state.get("review_reason"):
        events.log(
            state["invoice_id"],
            "classify_document",
            "info",
            "Classificação pulada: o PDF precisa de revisão manual.",
        )
        return {
            "doc_type": "nota_fiscal",
            "classification_reason": state["review_reason"],
        }
    if state.get("doc_type") == "outro":
        events.log(
            state["invoice_id"],
            "classify_document",
            "info",
            "Classificação automática pulada: PDF sem texto.",
        )
        return {"doc_type": "outro"}
    try:
        result = client.classify(state["pdf_text"], state["invoice_id"])
    except client.LLMConfigError:
        raise  # configuração errada: FAILED com mensagem clara, não mascarar
    except client.LLMError as exc:
        reason = f"Classificação automática indisponível: {exc}"
        events.log(state["invoice_id"], "classify_document", "warning", reason)
        return {
            "doc_type": "nota_fiscal",
            "review_reason": reason,
            "classification_reason": reason,
        }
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
    try:
        result = client.extract(state["pdf_text"], errors, invoice_id)
    except client.LLMConfigError:
        raise
    except client.LLMError as exc:
        # Transitório ou schema: devolve o erro como feedback do loop; após o
        # limite de tentativas, after_validate manda para revisão manual.
        message = str(exc)
        with SessionLocal() as session:
            invoice = _invoice(session, invoice_id)
            if invoice:
                invoice.validation_errors = [message]
                invoice.extraction_attempts = attempts
                session.commit()
        events.log(
            invoice_id,
            "extract_invoice",
            "warning",
            f"Extração falhou (tentativa {attempts}): {message}",
            {"attempt": attempts, "error_type": type(exc).__name__},
        )
        return {
            "extraction_attempts": attempts,
            "validation_errors": [message],
        }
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
        {
            "attempt": attempts,
            "previous_errors": errors,
            # Histórico por tentativa para a aba "Payload bruto" (P2-9).
            "payload": dumped,
        },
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

    try:
        result = client.draft_email(
            supplier_name, number, po, state.get("divergences") or [], invoice_id
        )
    except client.LLMConfigError:
        raise
    except client.LLMError as exc:
        # Sem LLM, o gestor ainda precisa revisar algo: usa o template determinístico.
        events.log(
            invoice_id,
            "draft_supplier_email",
            "warning",
            f"LLM indisponível para redigir o e-mail ({exc}); usando modelo padrão.",
        )
        result = mock.draft_email(
            supplier_name, number, po, state.get("divergences") or []
        )
    draft = {"to": to_email, "subject": result.subject, "body": result.body}
    with SessionLocal() as session:
        existing = session.scalar(
            select(SupplierEmail.id).where(
                SupplierEmail.invoice_id == uuid.UUID(invoice_id)
            )
        )
        # Upsert com chave única (invoice_id): replay ou corrida não cria duplicata.
        session.execute(
            insert(SupplierEmail)
            .values(
                id=uuid.uuid4(),
                invoice_id=uuid.UUID(invoice_id),
                to_email=to_email,
                subject=result.subject,
                body=result.body,
                status="draft",
            )
            .on_conflict_do_update(
                index_elements=["invoice_id"],
                set_={
                    "to_email": to_email,
                    "subject": result.subject,
                    "body": result.body,
                    "status": "draft",
                },
            )
        )
        session.commit()
        if existing is None:
            events.log(
                invoice_id,
                "draft_supplier_email",
                "info",
                "Rascunho de e-mail criado.",
                session=session,
            )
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
    effective = _prepare_waiting(invoice_id, "manager_approval", payload)
    decision = interrupt(effective)  # ← retoma com Command(resume=decision)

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
    effective = _prepare_waiting(invoice_id, "review_supplier_email", payload)
    decision = interrupt(effective)  # ← o gestor pode editar assunto/corpo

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
        "reason": state.get("match_reason") or state.get("review_reason") or "",
    }
    effective = _prepare_waiting(invoice_id, "manual_review", payload)
    decision = interrupt(effective)  # ← corrected_data ou reject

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
