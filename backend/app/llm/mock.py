"""LLM falso e determinístico, baseado nos rótulos fixos dos PDFs de exemplo."""

import re
import time
from datetime import date
from decimal import Decimal

from app.config import settings
from app.domain.money import format_brl
from app.llm.schemas import (
    Classification,
    InvoiceExtraction,
    InvoiceItem,
    SupplierEmail,
)

FLAGS = re.IGNORECASE | re.MULTILINE


def _field(text: str, pattern: str) -> str | None:
    m = re.search(pattern, text, FLAGS)
    return m.group(1).strip() if m else None


def _cents(value: str) -> int:
    cleaned = value.strip().replace(" ", "").replace("R$", "")
    if "," in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    return int((Decimal(cleaned) * 100).to_integral_value())


def _iso_date(value: str | None) -> date | None:
    if not value:
        return None
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", value)
    return date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def _scramble(total: int) -> int:
    """Troca dois dígitos para simular um erro de extração na 1ª tentativa."""
    digits = list(str(total))
    for i in range(len(digits) - 1):
        if digits[i] != digits[i + 1]:
            digits[i], digits[i + 1] = digits[i + 1], digits[i]
            return int("".join(digits))
    return total + 1


def classify(text: str) -> Classification:
    if "CNPJ emitente" in text and "VALOR TOTAL" in text.upper():
        return Classification(
            doc_type="nota_fiscal", reason="Documento com emitente, CNPJ, itens e valor total."
        )
    return Classification(
        doc_type="outro", reason="Texto corrido sem campos característicos de nota fiscal."
    )


def extract(text: str, previous_errors: list[str] | None = None) -> InvoiceExtraction:
    if settings.mock_delay_ms > 0:
        time.sleep(settings.mock_delay_ms / 1000)
    issue_raw = _field(text, r"Data de emissão:\s*([0-9/]+)")
    due_raw = _field(text, r"Vencimento:\s*([0-9/]+)")
    number = _field(text, r"Número:\s*(\S+)")
    series = _field(text, r"Série:\s*(\S+)")
    supplier_name = _field(text, r"Emitente:\s*([^\n]+)")
    cnpj_raw = _field(text, r"CNPJ emitente:\s*([0-9./\-]+)")
    po_number = _field(text, r"Pedido de compra:\s*(\S+)")
    total_raw = _field(text, r"VALOR TOTAL DA NOTA:\s*R\$\s*([\d.,]+)")

    items: list[InvoiceItem] = []
    item_pattern = re.compile(
        r"^(.+?)\s*\|\s*([\d]+(?:[.,]\d+)?)\s*\|\s*R\$\s*([\d.,]+)\s*\|\s*R\$\s*([\d.,]+)\s*$",
        FLAGS,
    )
    for line in text.splitlines():
        m = item_pattern.match(line.strip())
        if m:
            qty = Decimal(m.group(2).replace(",", "."))
            items.append(
                InvoiceItem(
                    description=m.group(1).strip(),
                    quantity=qty,
                    unit_price_cents=_cents(m.group(3)),
                    total_cents=_cents(m.group(4)),
                )
            )

    total = _cents(total_raw or "0")
    if settings.mock_first_attempt_error and not (previous_errors or []):
        total = _scramble(total)

    return InvoiceExtraction(
        document_number=number or "000000",
        series=series,
        issue_date=_iso_date(issue_raw) or date.today(),
        due_date=_iso_date(due_raw),
        supplier_name=(supplier_name or "Desconhecido").strip(),
        supplier_cnpj=re.sub(r"\D", "", cnpj_raw or ""),
        purchase_order_number=po_number,
        items=items,
        total_cents=total,
    )


def divergences_text(divergences: list[dict]) -> str:
    lines = []
    for d in divergences or []:
        kind = d.get("type")
        if kind == "unit_price":
            lines.append(
                f"- Preço unitário de {d.get('description')}: nota {format_brl(d['invoice_cents'])}, "
                f"pedido {format_brl(d['po_cents'])}."
            )
        elif kind == "quantity":
            lines.append(
                f"- Quantidade de {d.get('description')}: nota {d['invoice']}, pedido {d['po']}."
            )
        elif kind == "total":
            lines.append(
                f"- Total: nota {format_brl(d['invoice_cents'])}, "
                f"pedido {format_brl(d['po_cents'])}."
            )
        else:
            lines.append(f"- Item {d.get('description')} não consta no pedido.")
    return "\n".join(lines)


def draft_email(
    supplier_name: str,
    invoice_number: str,
    po_number: str,
    divergences: list[dict],
) -> SupplierEmail:
    details = divergences_text(divergences)
    return SupplierEmail(
        subject=f"Divergências na nota fiscal {invoice_number} (pedido {po_number})",
        body=(
            f"Prezados, {supplier_name}.\n\n"
            f"Constatamos as seguintes divergências entre a nota fiscal {invoice_number} "
            f"e o pedido {po_number}:\n{details}\n\n"
            "Solicitamos uma nota corrigida ou uma explicação para os pontos acima.\n\n"
            "Atenciosamente,\nEquipe de Contas a Pagar"
        ),
    )
