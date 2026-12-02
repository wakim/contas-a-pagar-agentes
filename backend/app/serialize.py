"""Conversões de linhas SQLAlchemy para os modelos da API."""

from app.models import Invoice, PurchaseOrder
from app.schemas import (
    InvoiceDetail,
    InvoiceEventOut,
    InvoiceListItem,
    InvoiceOut,
    PurchaseOrderOut,
)


def _as_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def purchase_order_out(po: PurchaseOrder) -> PurchaseOrderOut:
    return PurchaseOrderOut(
        id=str(po.id),
        number=po.number,
        status=po.status,
        total_cents=po.total_cents,
        created_at=po.created_at,
        supplier={
            "id": str(po.supplier.id),
            "name": po.supplier.name,
            "cnpj": po.supplier.cnpj,
            "email": po.supplier.email,
        }
        if po.supplier
        else None,
        items=[
            {
                "id": str(item.id),
                "description": item.description,
                "quantity": float(item.quantity),
                "unit_price_cents": item.unit_price_cents,
            }
            for item in po.items
        ],
    )


def invoice_out(invoice: Invoice) -> InvoiceOut:
    return InvoiceOut(
        id=str(invoice.id),
        original_filename=invoice.original_filename,
        status=invoice.status,
        doc_type=invoice.doc_type,
        extracted_data=invoice.extracted_data,
        validation_errors=invoice.validation_errors,
        divergences=invoice.divergences,
        extraction_attempts=invoice.extraction_attempts,
        supplier_id=str(invoice.supplier_id) if invoice.supplier_id else None,
        purchase_order_id=str(invoice.purchase_order_id) if invoice.purchase_order_id else None,
        pending_action=invoice.pending_action,
        error_message=invoice.error_message,
        created_at=invoice.created_at,
        updated_at=invoice.updated_at,
    )


def invoice_list_item(invoice: Invoice) -> InvoiceListItem:
    """Resumo para tabela/fila; espelha só os campos que a UI realmente usa."""
    extracted = invoice.extracted_data or {}
    return InvoiceListItem(
        id=str(invoice.id),
        original_filename=invoice.original_filename,
        status=invoice.status,
        doc_type=invoice.doc_type,
        extraction_attempts=invoice.extraction_attempts,
        supplier_id=str(invoice.supplier_id) if invoice.supplier_id else None,
        purchase_order_id=str(invoice.purchase_order_id) if invoice.purchase_order_id else None,
        error_message=invoice.error_message,
        supplier_name=extracted.get("supplier_name"),
        document_number=extracted.get("document_number"),
        total_cents=_as_int(extracted.get("total_cents")),
        created_at=invoice.created_at,
        updated_at=invoice.updated_at,
    )


def invoice_detail(invoice: Invoice) -> InvoiceDetail:
    data = invoice_out(invoice).model_dump()
    data["supplier"] = (
        {
            "id": str(invoice.supplier.id),
            "name": invoice.supplier.name,
            "cnpj": invoice.supplier.cnpj,
            "email": invoice.supplier.email,
        }
        if invoice.supplier
        else None
    )
    data["purchase_order"] = None
    if invoice.purchase_order:
        data["purchase_order"] = purchase_order_out(invoice.purchase_order).model_dump()
    data["events"] = [
        InvoiceEventOut(
            id=str(e.id),
            node=e.node,
            kind=e.kind,
            message=e.message,
            data=e.data,
            created_at=e.created_at,
        ).model_dump()
        for e in sorted(invoice.events, key=lambda e: e.created_at)
    ]
    payment = invoice.scheduled_payment
    from app.models import ScheduledPayment

    data["scheduled_payment"] = (
        {
            "id": str(payment.id),
            "amount_cents": payment.amount_cents,
            "due_date": payment.due_date,
            "created_at": payment.created_at,
        }
        if payment
        else None
    )
    data["emails"] = [
        {
            "id": str(e.id),
            "to_email": e.to_email,
            "subject": e.subject,
            "body": e.body,
            "status": e.status,
            "created_at": e.created_at,
        }
        for e in invoice.supplier_emails
    ]
    return InvoiceDetail(**data)


__all__ = ["invoice_out", "invoice_list_item", "invoice_detail", "ScheduledPayment"]
