"""Garante que um banco zerado sobe só com `alembic upgrade head`."""

import os
import subprocess
import sys
import uuid
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from app.config import BACKEND_DIR, settings

ADMIN_URL = settings.database_url.rsplit("/", 1)[0] + "/postgres"


def test_migrations_create_full_schema_from_zero():
    db_name = f"invoices_mig_{uuid.uuid4().hex[:8]}"
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{db_name}"'))

    url = settings.database_url.rsplit("/", 1)[0] + f"/{db_name}"
    try:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=Path(BACKEND_DIR),
            env={**os.environ, "DATABASE_URL": url},
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr

        engine = create_engine(url)
        tables = set(inspect(engine).get_table_names())
        engine.dispose()
        assert {
            "alembic_version",
            "suppliers",
            "purchase_orders",
            "purchase_order_items",
            "invoices",
            "invoice_events",
            "decisions",
            "scheduled_payments",
            "supplier_emails",
        } <= tables
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{db_name}" WITH (FORCE)'))
        admin.dispose()
