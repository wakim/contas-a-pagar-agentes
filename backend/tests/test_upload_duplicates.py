"""P0-2: upload duplicado não deixa PDF órfão e não estoura 500 na corrida."""

import hashlib
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app import storage
from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import Invoice

client = TestClient(app)
MANAGER = {"X-User-Name": "Bruno", "X-User-Role": "manager"}


def _pdf_bytes(name: str = "01_nf_ok_abaixo_limite.pdf") -> bytes:
    return (settings.samples_path / name).read_bytes()


def _file_count() -> int:
    return len(list(settings.storage_path.glob("*.pdf")))


def test_reupload_returns_409_without_orphan_file():
    data = _pdf_bytes()
    before = _file_count()

    first = client.post(
        "/api/invoices", files={"file": ("nota.pdf", data, "application/pdf")}
    )
    assert first.status_code == 201, first.text
    invoice_id = first.json()["id"]
    assert _file_count() == before + 1

    second = client.post(
        "/api/invoices", files={"file": ("nota-igual.pdf", data, "application/pdf")}
    )
    assert second.status_code == 409
    assert second.json()["detail"]["invoice_id"] == invoice_id
    assert _file_count() == before + 1  # o 409 não gravou outro arquivo

    # O PDF válido continua acessível.
    assert client.get(f"/api/invoices/{invoice_id}/file").status_code == 200


def test_integrity_error_race_returns_409_and_removes_loser_file(monkeypatch):
    """Simula a corrida: o vencedor aparece entre a checagem e o INSERT."""
    data = _pdf_bytes()
    sha = hashlib.sha256(data).hexdigest()
    winner_id = uuid.uuid4()
    written: list[str] = []
    real_write = storage.write_pdf

    def racing_write(content: bytes) -> str:
        stored_path = real_write(content)
        written.append(stored_path)
        with SessionLocal() as session:
            session.add(
                Invoice(
                    id=winner_id,
                    original_filename="vencedor.pdf",
                    stored_path="vencedor.pdf",
                    sha256=sha,
                    status="RECEIVED",
                )
            )
            session.commit()
        return stored_path

    monkeypatch.setattr(storage, "write_pdf", racing_write)
    response = client.post(
        "/api/invoices", files={"file": ("nota.pdf", data, "application/pdf")}
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"]["invoice_id"] == str(winner_id)
    assert written and not (settings.storage_path / written[0]).exists()


def test_concurrent_same_upload_results_in_201_and_409(monkeypatch):
    data = _pdf_bytes()
    before = _file_count()
    barrier = threading.Barrier(2)
    real_sha = storage.sha256_bytes

    def barrier_sha(content: bytes) -> str:
        # Os dois uploads calculam o hash antes de consultar o banco: partem juntos
        # e disputam o índice único de sha256.
        digest = real_sha(content)
        barrier.wait(timeout=10)
        return digest

    monkeypatch.setattr(storage, "sha256_bytes", barrier_sha)

    def upload(name: str):
        return client.post(
            "/api/invoices", files={"file": (name, data, "application/pdf")}
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(upload, ["a.pdf", "b.pdf"]))

    statuses = sorted(r.status_code for r in responses)
    assert statuses == [201, 409], [r.text for r in responses]
    assert _file_count() == before + 1
