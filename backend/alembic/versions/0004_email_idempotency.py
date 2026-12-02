"""Chave de idempotência para o e-mail do fornecedor (P1-4)

Revision ID: 0004_email_idempotency
Revises: 0003_list_indexes
Create Date: 2026-12-02
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0004_email_idempotency"
down_revision: Union[str, Sequence[str], None] = "0003_list_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Um rascunho/registro de e-mail por nota (a aplicação sempre faz upsert).
    op.create_unique_constraint(
        "uq_supplier_emails_invoice_id", "supplier_emails", ["invoice_id"]
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_supplier_emails_invoice_id", "supplier_emails", type_="unique"
    )
