"""Índices de listagem e timeline (P1-2)

Revision ID: 0003_list_indexes
Revises: 0002_status_constraints
Create Date: 2026-12-02
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0003_list_indexes"
down_revision: Union[str, Sequence[str], None] = "0002_status_constraints"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_invoices_status_created_at", "invoices", ["status", "created_at"]
    )
    op.create_index("ix_invoices_created_at", "invoices", ["created_at"])
    op.create_index(
        "ix_invoice_events_invoice_id_created_at",
        "invoice_events",
        ["invoice_id", "created_at"],
    )
    op.create_index("ix_invoice_events_kind", "invoice_events", ["kind"])


def downgrade() -> None:
    op.drop_index("ix_invoice_events_kind", table_name="invoice_events")
    op.drop_index(
        "ix_invoice_events_invoice_id_created_at", table_name="invoice_events"
    )
    op.drop_index("ix_invoices_created_at", table_name="invoices")
    op.drop_index("ix_invoices_status_created_at", table_name="invoices")
