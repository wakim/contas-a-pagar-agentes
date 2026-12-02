"""P0-5: upload grande é recusado sem carregar o arquivo inteiro."""

import pytest
from fastapi import BackgroundTasks, HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from app import storage
from app.api.deps import CurrentUser
from app.api.invoices import upload_invoice
from app.main import app

client = TestClient(app)


class CountingStream:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        self.bytes_read = 0

    def read(self, size: int = -1) -> bytes:
        chunk = self.data[self.pos : self.pos + size]
        self.pos += len(chunk)
        self.bytes_read += len(chunk)
        return chunk


class FakeUpload:
    def __init__(self, data: bytes, size: int | None = None, filename="nota.pdf"):
        self.file = CountingStream(data)
        self.filename = filename
        self.size = size


def _request(content_length: int) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/invoices",
            "headers": [(b"content-length", str(content_length).encode())],
            "query_string": b"",
        }
    )


def test_read_upload_uses_declared_size_before_reading():
    data = b"%PDF" + b"0" * storage.MAX_BYTES
    upload = FakeUpload(data, size=len(data))

    with pytest.raises(ValueError, match="10 MB"):
        storage.read_upload(upload)
    assert upload.file.bytes_read == 0


def test_read_upload_stops_when_stream_passes_limit():
    data = b"%PDF" + b"0" * (storage.MAX_BYTES + storage.CHUNK_BYTES)
    upload = FakeUpload(data, size=None)

    with pytest.raises(ValueError, match="10 MB"):
        storage.read_upload(upload)
    assert upload.file.bytes_read < len(data)
    assert upload.file.bytes_read <= storage.MAX_BYTES + storage.CHUNK_BYTES


def test_read_upload_accepts_exactly_10mb():
    data = b"%PDF" + b"0" * (storage.MAX_BYTES - 4)
    upload = FakeUpload(data, size=len(data))
    assert len(storage.read_upload(upload)) == storage.MAX_BYTES


def test_read_upload_rejects_empty_file():
    with pytest.raises(ValueError, match="vazio"):
        storage.read_upload(FakeUpload(b"", size=0))


def test_content_length_above_limit_is_rejected_early():
    upload = FakeUpload(b"%PDF-1.7", size=8)
    with pytest.raises(HTTPException) as exc:
        upload_invoice(
            _request(storage.MAX_BYTES + storage.MAX_MULTIPART_OVERHEAD + 1),
            BackgroundTasks(),
            upload,
            CurrentUser(name="Ana", role="operator"),
        )
    assert exc.value.status_code == 400
    assert "10 MB" in exc.value.detail
    assert upload.file.bytes_read == 0


def test_api_rejects_11mb_upload():
    data = b"%PDF" + b"0" * (11 * 1024 * 1024)
    response = client.post(
        "/api/invoices", files={"file": ("grande.pdf", data, "application/pdf")}
    )
    assert response.status_code == 400
    assert "10 MB" in response.json()["detail"]
