"""Gera os seis PDFs de exemplo com rótulos fixos para o mock conseguir ler."""

import json
import sys
from datetime import date, timedelta
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.domain.money import format_brl  # noqa: E402

SAMPLES_DIR = BACKEND_DIR / "samples"
FIXTURES_PATH = SAMPLES_DIR / "fixtures.json"


def money(cents: int) -> str:
    return format_brl(cents).replace("R$ ", "R$ ")


def draw_note(path: Path, *, number, supplier, cnpj, po, issue, due, items, total_cents):
    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    c.setTitle(path.stem)
    c.setFont("Helvetica", 11)
    y = height - 60

    def line(text: str, size: int = 11, gap: int = 18):
        nonlocal y
        c.setFont("Helvetica", size)
        c.drawString(55, y, text)
        y -= gap

    line("NOTA FISCAL DE SERVIÇO / PRODUTO (EXEMPLO FICTÍCIO)", 13, 24)
    line(f"Número: {number}   Série: 1")
    line(f"Data de emissão: {issue.strftime('%d/%m/%Y')}   Vencimento: {due.strftime('%d/%m/%Y')}")
    line(f"Emitente: {supplier['name']}")
    line(f"CNPJ emitente: {supplier['cnpj_formatted']}")
    line("Destinatário: Empresa Exemplo S.A.   CNPJ: 98.765.432/0001-10")
    line(f"Pedido de compra: {po}")
    y -= 10
    line("Itens", 12, 20)
    line("Descrição | Qtd | Valor unit. | Valor total", 10, 18)
    for desc, qty, unit_cents, total_item in items:
        line(
            f"{desc} | {qty} | {money(unit_cents)} | {money(total_item)}",
            10,
            18,
        )
    y -= 12
    line(f"VALOR TOTAL DA NOTA: {money(total_cents)}", 12, 18)
    c.showPage()
    c.save()


def draw_proposal(path: Path):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(path.stem)
    c.setFont("Helvetica", 11)
    y = A4[1] - 70

    def line(text: str, gap: int = 20):
        nonlocal y
        c.drawString(55, y, text)
        y -= gap

    c.setFont("Helvetica-Bold", 13)
    line("PROPOSTA COMERCIAL (EXEMPLO FICTÍCIO)", 28)
    for text in [
        "Prezados responsáveis pelo setor de compras,",
        "Temos o prazer de apresentar nossa proposta para o fornecimento",
        "de serviços de consultoria e materiais diversos para o próximo",
        "trimestre. O escopo inclui reuniões de alinhamento, relatórios",
        "mensais e acompanhamento das entregas.",
        "O valor estimado para o período é de R$ 3.000,00, sujeito",
        "a confirmação após a análise detalhada dos requisitos.",
        "A validade desta proposta é de 30 dias corridos.",
        "Atenciosamente, Equipe Comercial.",
    ]:
        line(text)
    c.showPage()
    c.save()


def run() -> None:
    fixtures = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
    suppliers = fixtures["suppliers"]
    orders = {o["number"]: o for o in fixtures["purchase_orders"]}
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)

    issue = date.today() - timedelta(days=5)
    due = date.today() + timedelta(days=25)

    def items_for(number, override_unit=None, override_total=None):
        items = []
        for item in orders[number]["items"]:
            desc = item["description"]
            qty = item["quantity"]
            unit = override_unit if override_unit is not None else item["unit_price_cents"]
            total = override_total if override_total is not None else qty * unit
            items.append((desc, qty, unit, total))
        return items

    draw_note(
        SAMPLES_DIR / "01_nf_ok_abaixo_limite.pdf",
        number="000123",
        supplier=suppliers[0],
        cnpj=suppliers[0]["cnpj"],
        po="PO-1001",
        issue=issue,
        due=due,
        items=items_for("PO-1001"),
        total_cents=125000,
    )
    draw_note(
        SAMPLES_DIR / "02_nf_ok_acima_limite.pdf",
        number="000456",
        supplier=suppliers[1],
        cnpj=suppliers[1]["cnpj"],
        po="PO-1002",
        issue=issue,
        due=due,
        items=items_for("PO-1002"),
        total_cents=1840000,
    )
    draw_note(
        SAMPLES_DIR / "03_nf_divergencia_preco.pdf",
        number="000789",
        supplier=suppliers[2],
        cnpj=suppliers[2]["cnpj"],
        po="PO-1003",
        issue=issue,
        due=due,
        items=items_for("PO-1003", override_unit=9990),
        total_cents=199800,
    )
    draw_note(
        SAMPLES_DIR / "04_nf_total_inconsistente.pdf",
        number="000901",
        supplier=suppliers[3],
        cnpj=suppliers[3]["cnpj"],
        po="PO-1004",
        issue=issue,
        due=due,
        items=items_for("PO-1004"),
        total_cents=186000,  # itens somam 160000 de propósito
    )
    unknown = {
        "name": "Fornecedor Desconhecido ME",
        "cnpj_formatted": "11.222.333/0001-81",
    }
    # CNPJ válido, mas que não está cadastrado no seed.
    from app.domain.cnpj import generate_cnpj  # noqa: E402
    import random  # noqa: E402

    unknown_cnpj = generate_cnpj(random.Random(999))
    from app.domain.cnpj import format_cnpj  # noqa: E402

    unknown["cnpj_formatted"] = format_cnpj(unknown_cnpj)
    draw_note(
        SAMPLES_DIR / "05_nf_fornecedor_desconhecido.pdf",
        number="000902",
        supplier=unknown,
        cnpj=unknown_cnpj,
        po="PO-9999",
        issue=issue,
        due=due,
        items=[("Serviço various", 2, 10000, 20000)],
        total_cents=20000,
    )
    draw_proposal(SAMPLES_DIR / "06_proposta_comercial.pdf")

    expected = {
        "01_nf_ok_abaixo_limite.pdf": "SCHEDULED",
        "02_nf_ok_acima_limite.pdf": "WAITING_APPROVAL",
        "03_nf_divergencia_preco.pdf": "WAITING_EMAIL_REVIEW",
        "04_nf_total_inconsistente.pdf": "WAITING_MANUAL_REVIEW",
        "05_nf_fornecedor_desconhecido.pdf": "WAITING_MANUAL_REVIEW",
        "06_proposta_comercial.pdf": "REJECTED",
    }
    (SAMPLES_DIR / "expected.json").write_text(
        json.dumps(expected, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Gerados {len(expected)} PDFs em {SAMPLES_DIR}.")


if __name__ == "__main__":
    run()
