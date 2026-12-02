"""Salvar e ler PDFs com segurança (nome uuid, nunca o nome original)."""

import hashlib
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.config import settings

MAX_BYTES = 10 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024
# Folga para os campos do multipart; o limite real do PDF continua sendo MAX_BYTES.
MAX_MULTIPART_OVERHEAD = 1024 * 1024


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_pdf(original_filename: str, data: bytes) -> None:
    if not original_filename.lower().endswith(".pdf"):
        raise ValueError("Só é permitido enviar arquivos .pdf.")
    if not data:
        raise ValueError("O arquivo está vazio.")
    if not data.startswith(b"%PDF"):
        raise ValueError("O arquivo não é um PDF válido (cabeçalho %PDF ausente).")
    if len(data) > MAX_BYTES:
        raise ValueError("O PDF é muito grande; o limite é 10 MB.")


def write_pdf(data: bytes) -> str:
    """Grava o PDF com nome uuid e devolve o caminho relativo.

    Chamado só depois de `validate_pdf` e da checagem de duplicado, para não
    deixar arquivo órfão no disco quando o upload for recusado.
    """
    stored = f"{uuid.uuid4()}.pdf"
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    (settings.storage_path / stored).write_bytes(data)
    return stored


def pdf_path(stored_path: str) -> Path:
    """Garante que o caminho fique dentro de STORAGE_DIR (sem path traversal)."""
    base = settings.storage_path.resolve()
    path = (base / stored_path).resolve()
    if base not in path.parents:
        raise ValueError("Caminho de arquivo inválido.")
    return path


def read_upload(file: UploadFile) -> bytes:
    """Lê em chunks e aborta assim que passa do limite, sem carregar tudo.

    O `size` do Starlette (vindo do Content-Length do multipart) permite recusar
    cedo; o laço de chunks protege contra um tamanho declarado errado.
    """
    filename = file.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise ValueError("Só é permitido enviar arquivos .pdf.")

    declared = getattr(file, "size", None)
    if declared is not None and declared > MAX_BYTES:
        raise ValueError("O PDF é muito grande; o limite é 10 MB.")

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = file.file.read(CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_BYTES:
            raise ValueError("O PDF é muito grande; o limite é 10 MB.")
        chunks.append(chunk)

    data = b"".join(chunks)
    if not data:
        raise ValueError("O arquivo está vazio.")
    return data


def delete_pdf(stored_path: str) -> None:
    """Remove o PDF da nota; caminho inválido ou arquivo ausente não quebra a API."""
    try:
        path = pdf_path(stored_path)
    except ValueError:
        return
    path.unlink(missing_ok=True)
