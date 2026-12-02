"""Prepara o banco de testes ANTES de importar a aplicação."""

import os
import shutil
import sys
import uuid
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

os.environ["DATABASE_URL"] = "postgresql+psycopg://app:app@localhost:5432/invoices_test"
os.environ["CHECKPOINT_DATABASE_URL"] = "postgresql://app:app@localhost:5432/invoices_test"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["MOCK_FIRST_ATTEMPT_ERROR"] = "true"

from sqlalchemy import text  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import SessionLocal, create_all, engine  # noqa: E402
from app.graph import runner  # noqa: E402
from app.models import Invoice  # noqa: E402
from scripts import seed  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    create_all()
    seed.run()
    runner.init_graph()
    yield
    runner.close_graph()


@pytest.fixture(autouse=True)
def clean_database():
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE invoice_events, decisions, scheduled_payments, "
                "supplier_emails, invoices RESTART IDENTITY CASCADE"
            )
        )
        conn.execute(
            text("TRUNCATE TABLE checkpoint_writes, checkpoint_blobs, checkpoints")
        )
    yield


def make_invoice(sample_name: str, unique: bool = True) -> str:
    """Registra um PDF de exemplo como nota RECEIVED e devolve o id (thread_id).

    `unique=True` simula uploads distintos do mesmo arquivo (o sha real é usado
    pela API para detectar duplicatas; aqui queremos duas notas independentes).
    """
    import hashlib

    source = settings.samples_path / sample_name
    data = source.read_bytes()
    if unique:
        data = data + uuid.uuid4().bytes
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid.uuid4()}.pdf"
    shutil.copyfile(source, settings.storage_path / stored)
    invoice_id = uuid.uuid4()
    with SessionLocal() as session:
        session.add(
            Invoice(
                id=invoice_id,
                original_filename=sample_name,
                stored_path=stored,
                sha256=hashlib.sha256(data).hexdigest(),
                status="RECEIVED",
            )
        )
        session.commit()
    return str(invoice_id)


def status_of(invoice_id: str) -> str:
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        return invoice.status if invoice else "NOT_FOUND"


@pytest.fixture
def helpers():
    return make_invoice, status_of
