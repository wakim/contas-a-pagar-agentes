"""Roda o grafo pelo terminal: `uv run python scripts/run_graph_cli.py samples/01....pdf`.

Mostra cada nó executado (stream_mode="updates"), inclusive as duas execuções de
extract_invoice quando MOCK_FIRST_ATTEMPT_ERROR=true.
"""

import hashlib
import json
import shutil
import sys
import uuid
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from langgraph.types import Command  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import SessionLocal, create_all  # noqa: E402
from app.graph import runner  # noqa: E402
from app.models import Invoice  # noqa: E402


def register_pdf(path: Path) -> str:
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    create_all()
    with SessionLocal() as session:
        existing = session.scalar(select(Invoice).where(Invoice.sha256 == sha))
        if existing:
            return str(existing.id)
        stored = f"{uuid.uuid4()}.pdf"
        settings.storage_path.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, settings.storage_path / stored)
        invoice = Invoice(
            id=uuid.uuid4(),
            original_filename=path.name,
            stored_path=stored,
            sha256=sha,
            status="RECEIVED",
        )
        session.add(invoice)
        session.commit()
        return str(invoice.id)


def print_status(invoice_id: str) -> None:
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        print(f"\nStatus final: {invoice.status if invoice else 'NOT_FOUND'}")
        if invoice and invoice.error_message:
            print(f"Erro: {invoice.error_message}")


def main(argv: list[str]) -> None:
    if len(argv) < 2:
        print("Uso: run_graph_cli.py caminho.pdf [--resume ID --decision JSON]")
        sys.exit(1)

    runner.init_graph()
    if argv[1] == "--resume":
        invoice_id = argv[2]
        decision = json.loads(argv[4] if len(argv) > 4 else '{"action": "approve"}')
        stream_input = Command(resume=decision)
    else:
        invoice_id = register_pdf(Path(argv[1]).resolve())
        stream_input = {"invoice_id": invoice_id, "extraction_attempts": 0}

    print(f"thread_id: {invoice_id}")
    for chunk in runner.graph.stream(
        stream_input, runner.config_for(invoice_id), stream_mode="updates"
    ):
        for node_name, update in chunk.items():
            keys = ",".join(sorted(update.keys())) if isinstance(update, dict) else ""
            print(f"-> {node_name} ({keys})")
    print_status(invoice_id)
    runner.close_graph()


if __name__ == "__main__":
    main(sys.argv)
