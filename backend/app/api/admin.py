"""Admin: fila de pendências e decisões do gestor."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException
from sqlalchemy import select

from app import events
from app.db import SessionLocal
from app.graph import runner
from app.llm.schemas import InvoiceExtraction
from app.models import Decision, Invoice
from app.schemas import DecisionRequest, InvoiceOut
from app.serialize import invoice_out

router = APIRouter(prefix="/api/admin", tags=["admin"])

ALLOWED_ACTIONS = {
    "WAITING_APPROVAL": {"approve", "reject"},
    "WAITING_EMAIL_REVIEW": {"send_email", "discard"},
    "WAITING_MANUAL_REVIEW": {"resubmit", "reject"},
}
WAITING_STATUSES = tuple(ALLOWED_ACTIONS)


def require_manager(x_user_role: str | None = Header(default=None, alias="X-User-Role")) -> None:
    # Isto NÃO é autenticação de verdade: é só um papel simulado para dev.
    if x_user_role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Apenas o gestor pode acessar esta área.",
        )


@router.get("/queue", response_model=list[InvoiceOut], dependencies=[Depends(require_manager)])
def queue():
    with SessionLocal() as session:
        invoices = list(
            session.scalars(
                select(Invoice)
                .where(Invoice.status.in_(WAITING_STATUSES))
                .order_by(Invoice.updated_at.asc())
            )
        )
        return [invoice_out(i) for i in invoices]


@router.post("/invoices/{invoice_id}/decision", dependencies=[Depends(require_manager)])
def decide(
    invoice_id: uuid.UUID,
    payload: DecisionRequest,
    background_tasks: BackgroundTasks,
):
    with SessionLocal() as session:
        invoice = session.scalar(
            select(Invoice).where(Invoice.id == invoice_id).with_for_update()
        )
        if invoice is None:
            raise HTTPException(status_code=404, detail="Nota não encontrada.")

        allowed = ALLOWED_ACTIONS.get(invoice.status, set())
        if payload.action not in allowed:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Ação '{payload.action}' não é permitida no status {invoice.status}. "
                    f"Ações permitidas: {', '.join(sorted(allowed)) or 'nenhuma'}."
                ),
            )

        if payload.action == "resubmit":
            if not payload.corrected_data:
                raise HTTPException(
                    status_code=422, detail="Dados corrigidos são obrigatórios."
                )
            try:
                corrected = InvoiceExtraction.model_validate(payload.corrected_data).model_dump(
                    mode="json"
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=422, detail=f"Dados corrigidos inválidos: {exc}"
                ) from exc
        else:
            corrected = None

        resume = {
            "action": payload.action,
            "comment": payload.comment,
        }
        if payload.email:
            resume["email"] = payload.email
        if corrected:
            resume["corrected_data"] = corrected

        session.add(
            Decision(
                id=uuid.uuid4(),
                invoice_id=invoice_id,
                action=payload.action,
                decided_by="Bruno",
                comment=payload.comment,
                payload=resume,
                created_at=datetime.now(timezone.utc),
            )
        )
        previous_status = invoice.status
        invoice.status = "PROCESSING"
        invoice.pending_action = None
        invoice.updated_at = datetime.now(timezone.utc)
        session.flush()
        if previous_status != invoice.status:
            events.log(
                str(invoice_id),
                "api",
                "info",
                f"Decisão '{payload.action}' registrada; grafo retomado.",
                {"action": payload.action, "comment": payload.comment},
                session=session,
            )
        session.commit()

    background_tasks.add_task(runner.resume_run, str(invoice_id), resume)
    return {"status": "ok", "invoice_id": str(invoice_id), "action": payload.action}

