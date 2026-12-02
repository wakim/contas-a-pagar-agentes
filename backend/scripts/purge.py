"""Expurgo de dados antigos (LGPD): PDFs, eventos, decisões, e-mails e pagamentos.

Uso:
    uv run python scripts/purge.py --days 180            # só mostra o que sairia
    uv run python scripts/purge.py --days 180 --apply    # apaga de verdade

Por padrão só notas em status terminal (SCHEDULED, SUPPLIER_CONTACTED, REJECTED,
FAILED) são expurgadas; notas em andamento ou aguardando humano são preservadas.
"""

import argparse
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from app import storage
from app.config import settings
from app.db import SessionLocal
from app.graph import runner
from app.models import (
    Decision,
    Invoice,
    InvoiceEvent,
    ScheduledPayment,
    SupplierEmail,
)

TERMINAL = {"SCHEDULED", "SUPPLIER_CONTACTED", "REJECTED", "FAILED"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Expurgo de dados antigos.")
    parser.add_argument("--days", type=int, default=settings.retention_days)
    parser.add_argument(
        "--apply", action="store_true", help="apaga de verdade (padrão: dry-run)"
    )
    args = parser.parse_args()

    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days)
    with SessionLocal() as session:
        invoices = list(
            session.scalars(
                select(Invoice).where(
                    Invoice.status.in_(TERMINAL),
                    Invoice.created_at < cutoff,
                )
            )
        )
        targets = [(invoice.id, invoice.stored_path) for invoice in invoices]

    print(
        f"{len(targets)} nota(s) terminal(is) anterior(es) a "
        f"{cutoff.date().isoformat()} (retenção de {args.days} dias)."
    )
    if not args.apply:
        for invoice_id, _ in targets:
            print(f"  [dry-run] {invoice_id}")
        print("Nada foi apagado. Use --apply para executar.")
        return 0

    for invoice_id, stored_path in targets:
        with SessionLocal() as session:
            for model in (InvoiceEvent, Decision, ScheduledPayment, SupplierEmail):
                session.execute(delete(model).where(model.invoice_id == invoice_id))
            invoice = session.get(Invoice, uuid.UUID(str(invoice_id)))
            if invoice is not None:
                session.delete(invoice)
            session.commit()
        storage.delete_pdf(stored_path)
        runner.delete_checkpoints(str(invoice_id))
        print(f"  apagada {invoice_id}")

    print("Expurgo concluído.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
