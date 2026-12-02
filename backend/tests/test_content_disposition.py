"""P0-6: Content-Disposition seguro para nomes hostis."""

import uuid

from fastapi.testclient import TestClient

from app import storage
from app.db import SessionLocal
from app.main import app
from app.models import Invoice

client = TestClient(app)


def test_hostile_filename_has_no_header_break():
    header = storage.content_disposition('nota "x"\r\nX-Test: 1.pdf')

    assert "\r" not in header and "\n" not in header
    assert header.count('"') == 2  # só as aspas do fallback
    assert "filename*=UTF-8''" in header
    assert "%0D%0A" in header  # o nome real vai percent-encoded
    assert 'filename="' in header


def test_accented_filename_is_utf8_encoded():
    header = storage.content_disposition("nota ção.pdf")
    assert "filename*=UTF-8''nota%20%C3%A7%C3%A3o.pdf" in header
    assert 'filename="nota___o.pdf"' in header


def test_invoice_file_header_is_sanitized(helpers):
    make_invoice, _ = helpers
    invoice_id = make_invoice("01_nf_ok_abaixo_limite.pdf")
    with SessionLocal() as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        invoice.original_filename = 'nota "especial"\r\nX-Test: 1.pdf'
        session.commit()

    response = client.get(f"/api/invoices/{invoice_id}/file")

    assert response.status_code == 200
    header = response.headers["content-disposition"]
    assert "\r" not in header and "\n" not in header
    assert header.count('"') == 2
    assert "filename*=UTF-8''" in header


def test_sample_file_header_is_sanitized():
    response = client.get("/api/samples/01_nf_ok_abaixo_limite.pdf/file")
    assert response.status_code == 200
    header = response.headers["content-disposition"]
    assert 'filename="01_nf_ok_abaixo_limite.pdf"' in header
    assert "filename*=UTF-8''01_nf_ok_abaixo_limite.pdf" in header
