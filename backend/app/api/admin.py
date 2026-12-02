"""Admin: fila de pendências e decisões do gestor."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, select

from app import events, ratelimit
from app.api.deps import CurrentUser, require_manager
from app.config import settings
from app.db import SessionLocal
from app.domain.status import (
    ACTIONS_BY_STATUS,
    WAITING_STATUSES,
    InvoiceStatus,
    transition,
)
from app.graph import runner
from app.llm.schemas import InvoiceExtraction
from app.models import Decision, Invoice
from app.schemas import DecisionRequest, InvoiceListItem, QueueCountOut
from app.serialize import invoice_list_item

router = APIRouter(prefix="/api/admin", tags=["admin"])

WAITING_VALUES = tuple(status.value for status in WAITING_STATUSES)


@router.get(
    "/queue/count",
    response_model=QueueCountOut,
    dependencies=[Depends(require_manager)],
)
def queue_count():
    """Só o número de pendências: o cabeçalho não precisa baixar a fila inteira."""
    with SessionLocal() as session:
        rows = session.execute(
            select(Invoice.status, func.count(Invoice.id))
            .where(Invoice.status.in_(WAITING_VALUES))
            .group_by(Invoice.status)
        ).all()
    by_status = {status: count for status, count in rows}
    return QueueCountOut(count=sum(by_status.values()), by_status=by_status)


@router.get(
    "/queue",
    response_model=list[InvoiceListItem],
    dependencies=[Depends(require_manager)],
)
def queue(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    with SessionLocal() as session:
        invoices = list(
            session.scalars(
                select(Invoice)
                .where(Invoice.status.in_(WAITING_VALUES))
                .order_by(Invoice.updated_at.asc())
                .limit(limit)
                .offset(offset)
            )
        )
        return [invoice_list_item(i) for i in invoices]


@router.post("/invoices/{invoice_id}/retry")
def retry(
    invoice_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(require_manager),
):
    """Reprocessa uma nota FAILED (retoma decisão pendente ou checkpoint)."""
    ratelimit.enforce("retry", user.name, settings.rate_limit_decisions_per_minute)
    with SessionLocal() as session:
        invoice = session.scalar(
            select(Invoice).where(Invoice.id == invoice_id).with_for_update()
        )
        if invoice is None:
            raise HTTPException(status_code=404, detail="Nota não encontrada.")
        if invoice.status != "FAILED":
            raise HTTPException(
                status_code=409,
                detail=(
                    "Só é possível reprocessar notas com status FAILED "
                    f"(status atual: {invoice.status})."
                ),
            )

        pending = session.scalar(
            select(Decision.id)
            .where(
                Decision.invoice_id == invoice_id,
                Decision.applied_at.is_(None),
            )
            .order_by(Decision.created_at.asc())
            .limit(1)
        )
        transition(invoice, InvoiceStatus.PROCESSING)
        invoice.error_message = None
        invoice.updated_at = datetime.now(timezone.utc)
        session.flush()
        events.log(
            str(invoice_id),
            "api",
            "info",
            f"Reprocessamento solicitado por {user.name}.",
            {"decided_by": user.name, "decided_by_role": user.role},
            session=session,
        )

    if pending:
        background_tasks.add_task(runner.resume_run, str(invoice_id), str(pending))
        mode = "resume_decision"
    else:
        background_tasks.add_task(runner.start_or_continue, str(invoice_id))
        mode = "start_or_continue"
    return {"status": "ok", "invoice_id": str(invoice_id), "mode": mode}


@router.post("/invoices/{invoice_id}/decision")
def decide(
    invoice_id: uuid.UUID,
    payload: DecisionRequest,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(require_manager),
):
    ratelimit.enforce(
        "decision", user.name, settings.rate_limit_decisions_per_minute
    )
    with SessionLocal() as session:
        invoice = session.scalar(
            select(Invoice).where(Invoice.id == invoice_id).with_for_update()
        )
        if invoice is None:
            raise HTTPException(status_code=404, detail="Nota não encontrada.")

        allowed = ACTIONS_BY_STATUS.get(InvoiceStatus(invoice.status), frozenset())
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
            "decided_by": user.name,
            "decided_by_role": user.role,
        }
        if payload.email:
            resume["email"] = payload.email
        if corrected:
            resume["corrected_data"] = corrected

        decision_id = uuid.uuid4()
        session.add(
            Decision(
                id=decision_id,
                invoice_id=invoice_id,
                action=payload.action,
                decided_by=user.name,
                comment=payload.comment,
                payload=resume,
                created_at=datetime.now(timezone.utc),
            )
        )
        previous_status = invoice.status
        transition(invoice, InvoiceStatus.PROCESSING)
        # O pending_action NÃO é limpo aqui: o nó em replay usa o pause_id para
        # saber que esta é a retomada e limpa o pending após o interrupt().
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

    # A decisão já está no banco (outbox): se o processo cair agora, a recuperação
    # no próximo startup reaplica pelo decision_id, sem depender deste task.
    background_tasks.add_task(runner.resume_run, str(invoice_id), str(decision_id))
    return {"status": "ok", "invoice_id": str(invoice_id), "action": payload.action}

