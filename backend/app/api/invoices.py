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
    Response,
    UploadFile,
)
from fastapi.responses import FileResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import events, storage
from app.api.deps import require_manager
from app.db import SessionLocal
from app.graph import runner
from app.models import (
    Decision,
    Invoice,
    InvoiceEvent,
    ScheduledPayment,
    SupplierEmail,
)
from app.schemas import InvoiceDetail, InvoiceOut
from app.serialize import invoice_detail, invoice_out

router = APIRouter(prefix="/api/invoices", tags=["invoices"])


def submit_bytes(
    content: bytes,
    original_filename: str,
    background_tasks: BackgroundTasks,
) -> InvoiceOut:
    """Função compartilhada com /api/samples/{name}/submit."""
    try:
        stored_path, sha = storage.save_pdf(original_filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    with SessionLocal() as session:
        existing = session.scalar(select(Invoice).where(Invoice.sha256 == sha))
        if existing:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Este PDF já foi enviado.",
                    "invoice_id": str(existing.id),
                },
            )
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
        session.flush()
        events.log(
            invoice.id,
            "api",
            "info",
            f"Arquivo recebido: {original_filename}.",
            session=session,
        )
        session.commit()
        result = invoice_out(invoice)
        invoice_id = str(invoice.id)

    background_tasks.add_task(runner.start_run, invoice_id)
    return result


@router.post("", response_model=InvoiceOut, status_code=201)
def upload_invoice(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    content = storage.read_upload(file)
    return submit_bytes(content, file.filename or "arquivo.pdf", background_tasks)


@router.get("", response_model=list[InvoiceOut])
def list_invoices(status: str | None = Query(default=None)):
    with SessionLocal() as session:
        query = select(Invoice)
        if status:
            query = query.where(Invoice.status == status)
        query = query.order_by(Invoice.created_at.desc())
        return [invoice_out(i) for i in session.scalars(query)]


@router.get("/{invoice_id}", response_model=InvoiceDetail)
def get_invoice(invoice_id: uuid.UUID):
    with SessionLocal() as session:
        invoice = session.get(Invoice, invoice_id)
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
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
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

