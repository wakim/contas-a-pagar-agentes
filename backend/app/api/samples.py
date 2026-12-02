"""PDFs de exemplo: listar, baixar e enviar como upload."""

import json
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from app import ratelimit, storage
from app.api.deps import CurrentUser, current_user
from app.api.invoices import submit_bytes
from app.config import settings
from app.schemas import InvoiceOut, SampleOut
router = APIRouter(prefix="/api/samples", tags=["samples"])

DESCRIPTIONS = {
    "01_nf_ok_abaixo_limite.pdf": "Nota correta e abaixo do limite: pagamento agendado sem humano.",
    "02_nf_ok_acima_limite.pdf": "Nota correta acima de R$ 5.000: pausa para aprovação do gestor.",
    "03_nf_divergencia_preco.pdf": "Preço unitário diferente do pedido: e-mail ao fornecedor revisado pelo gestor.",
    "04_nf_total_inconsistente.pdf": "Total impresso não bate com os itens: falha 3× e revisão manual.",
    "05_nf_fornecedor_desconhecido.pdf": "CNPJ válido, mas fornecedor não cadastrado: revisão manual.",
    "06_proposta_comercial.pdf": "Texto corrido, sem campos de nota: rejeitado na classificação.",
}


def _expected() -> dict[str, str]:
    path = settings.samples_path / "expected.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _safe_path(name: str) -> Path:
    if name not in _expected():
        raise HTTPException(status_code=404, detail="Exemplo não encontrado.")
    path = settings.samples_path / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="PDF de exemplo não encontrado.")
    return path


@router.get("", response_model=list[SampleOut])
def list_samples():
    expected = _expected()
    return [
        SampleOut(
            name=name,
            description=DESCRIPTIONS.get(name, "PDF de exemplo."),
            expected_status=status,
            url=f"/api/samples/{name}/file",
        )
        for name, status in expected.items()
    ]


@router.get("/{name}/file")
def sample_file(name: str):
    path = _safe_path(name)
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={"Content-Disposition": storage.content_disposition(name)},
    )


@router.post("/{name}/submit", response_model=InvoiceOut, status_code=201)
def submit_sample(
    name: str,
    request: Request,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(current_user),
):
    ratelimit.enforce(
        "upload",
        user.name or (request.client.host if request.client else "anon"),
        settings.rate_limit_upload_per_minute,
    )
    path = _safe_path(name)
    return submit_bytes(path.read_bytes(), name, background_tasks)
