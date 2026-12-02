"""Endpoints de upload, listagem e detalhe das notas."""

import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import FileResponse
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app import events, ratelimit, storage
from app.api.deps import CurrentUser, current_user, require_manager
from app.config import settings
from app.db import SessionLocal
from app.domain.status import InvoiceStatus
from app.graph import runner
from app.models import (
    Decision,
    Invoice,
    InvoiceEvent,
    PurchaseOrder,
    ScheduledPayment,
    SupplierEmail,
)
from app.schemas import InvoiceDetail, InvoiceListItem, InvoiceOut
from app.serialize import invoice_detail, invoice_list_item, invoice_out

router = APIRouter(prefix="/api/invoices", tags=["invoices"])


def _duplicate_detail(invoice_id: uuid.UUID | None) -> dict:
    return {
        "message": "Este PDF já foi enviado.",
        "invoice_id": str(invoice_id) if invoice_id else None,
    }


def submit_bytes(
    content: bytes,
    original_filename: str,
    background_tasks: BackgroundTasks,
) -> InvoiceOut:
    """Função compartilhada com /api/samples/{name}/submit.

    Ordem: validar → hash → consultar duplicado → gravar o arquivo → inserir.
    Se dois uploads do mesmo PDF correrem juntos, o índice único de `sha256`
    barra o segundo; ele apaga o próprio arquivo e devolve 409 (nunca 500).
    """
    try:
        storage.validate_pdf(original_filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    sha = storage.sha256_bytes(content)

    with SessionLocal() as session:
        existing = session.scalar(select(Invoice).where(Invoice.sha256 == sha))
        if existing:
            raise HTTPException(status_code=409, detail=_duplicate_detail(existing.id))

    stored_path = storage.write_pdf(content)
    try:
        with SessionLocal() as session:
            now = datetime.now(timezone.utc)
            invoice = Invoice(
                id=uuid.uuid4(),
                original_filename=original_filename,
                stored_path=stored_path,
                sha256=sha,
                status="RECEIVED",
                created_at=now,
                updated_at=now,
            )
            session.add(invoice)
            session.flush()  # dispara o unique de sha256 antes de qualquer evento
            events.log(
                invoice.id,
                "api",
                "info",
                f"Arquivo recebido: {original_filename}.",
                session=session,
            )
            result = invoice_out(invoice)
            invoice_id = str(invoice.id)
    except IntegrityError as exc:
        # Corrida: outro upload do mesmo PDF venceu. Não deixa PDF órfão.
        storage.delete_pdf(stored_path)
        with SessionLocal() as session:
            winner = session.scalar(select(Invoice).where(Invoice.sha256 == sha))
        raise HTTPException(
            status_code=409, detail=_duplicate_detail(winner.id if winner else None)
        ) from exc

    background_tasks.add_task(runner.start_run, invoice_id)
    return result


def reject_oversized_content_length(request: Request) -> None:
    """Rejeita cedo quando o próprio Content-Length já denuncia um PDF grande."""
    raw = request.headers.get("content-length")
    if not raw:
        return
    try:
        declared = int(raw)
    except ValueError:
        return
    if declared > storage.MAX_BYTES + storage.MAX_MULTIPART_OVERHEAD:
        raise HTTPException(
            status_code=400, detail="O PDF é muito grande; o limite é 10 MB."
        )


@router.post("", response_model=InvoiceOut, status_code=201)
def upload_invoice(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    user: CurrentUser = Depends(current_user),
):
    ratelimit.enforce(
        "upload",
        user.name or (request.client.host if request.client else "anon"),
        settings.rate_limit_upload_per_minute,
    )
    reject_oversized_content_length(request)
    try:
        content = storage.read_upload(file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return submit_bytes(content, file.filename or "arquivo.pdf", background_tasks)


@router.get("", response_model=list[InvoiceListItem])
def list_invoices(
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    if status is not None:
        try:
            InvoiceStatus(status)
        except ValueError as exc:
            raise HTTPException(
                status_code=422, detail=f"Status inválido: {status}."
            ) from exc
    with SessionLocal() as session:
        query = select(Invoice)
        if status:
            query = query.where(Invoice.status == status)
        query = query.order_by(Invoice.created_at.desc()).limit(limit).offset(offset)
        return [invoice_list_item(i) for i in session.scalars(query)]


@router.get("/{invoice_id}", response_model=InvoiceDetail)
def get_invoice(invoice_id: uuid.UUID):
    with SessionLocal() as session:
        invoice = session.scalar(
            select(Invoice)
            .options(
                selectinload(Invoice.events),
                selectinload(Invoice.supplier_emails),
                selectinload(Invoice.scheduled_payment),
                selectinload(Invoice.supplier),
                selectinload(Invoice.purchase_order).selectinload(PurchaseOrder.items),
            )
            .where(Invoice.id == invoice_id)
        )
        if invoice is None:
            raise HTTPException(status_code=404, detail="Nota não encontrada.")
        return invoice_detail(invoice)


@router.get("/{invoice_id}/file")
def get_invoice_file(invoice_id: uuid.UUID):
    with SessionLocal() as session:
        invoice = session.get(Invoice, invoice_id)
        if invoice is None:
            raise HTTPException(status_code=404, detail="Nota não encontrada.")
        path = storage.pdf_path(invoice.stored_path)
        filename = Path(invoice.original_filename or "nota.pdf").name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="PDF não encontrado em disco.")
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={"Content-Disposition": storage.content_disposition(filename)},
    )


@router.delete(
    "/{invoice_id}", status_code=204, dependencies=[Depends(require_manager)]
)
def delete_invoice(invoice_id: uuid.UUID):
    """Exclusão definitiva (só gestor): some com nota, dependências, PDF e checkpoint."""
    with SessionLocal() as session:
        invoice = session.scalar(
            select(Invoice).where(Invoice.id == invoice_id).with_for_update()
        )
        if invoice is None:
            raise HTTPException(status_code=404, detail="Nota não encontrada.")
        if invoice.status in {"RECEIVED", "PROCESSING"}:
            raise HTTPException(
                status_code=409,
                detail="Aguarde o processamento terminar antes de excluir esta nota.",
            )
        stored_path = invoice.stored_path
        for model in (InvoiceEvent, Decision, ScheduledPayment, SupplierEmail):
            session.execute(delete(model).where(model.invoice_id == invoice.id))
        session.delete(invoice)
        session.commit()

    storage.delete_pdf(stored_path)
    runner.delete_checkpoints(str(invoice_id))
    return Response(status_code=204)

