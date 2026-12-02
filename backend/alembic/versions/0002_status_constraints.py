"""CHECK constraints dos enums de domínio (P1-1)

Revision ID: 0002_status_constraints
Revises: 0001_initial
Create Date: 2026-12-02
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0002_status_constraints"
down_revision: Union[str, Sequence[str], None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_invoices_status",
        "invoices",
        "status IN ('RECEIVED', 'PROCESSING', 'WAITING_APPROVAL', "
        "'WAITING_EMAIL_REVIEW', 'WAITING_MANUAL_REVIEW', 'SCHEDULED', "
        "'SUPPLIER_CONTACTED', 'REJECTED', 'FAILED')",
    )
    op.create_check_constraint(
        "ck_invoices_doc_type",
        "invoices",
        "doc_type IS NULL OR doc_type IN ('nota_fiscal', 'outro')",
    )
    op.create_check_constraint(
        "ck_invoice_events_kind",
        "invoice_events",
        "kind IN ('info', 'warning', 'error', 'llm', 'human')",
    )
    op.create_check_constraint(
        "ck_supplier_emails_status",
        "supplier_emails",
        "status IN ('draft', 'sent_simulated', 'discarded')",
    )
    op.create_check_constraint(
        "ck_purchase_orders_status",
        "purchase_orders",
        "status IN ('open', 'closed')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_purchase_orders_status", "purchase_orders", type_="check")
    op.drop_constraint("ck_supplier_emails_status", "supplier_emails", type_="check")
    op.drop_constraint("ck_invoice_events_kind", "invoice_events", type_="check")
    op.drop_constraint("ck_invoices_doc_type", "invoices", type_="check")
    op.drop_constraint("ck_invoices_status", "invoices", type_="check")
