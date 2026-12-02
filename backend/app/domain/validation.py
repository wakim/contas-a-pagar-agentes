"""Regras determinísticas de validação da extração (sem IA).

As mensagens voltam para o LLM como feedback do loop, por isso são específicas.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

from app.config import settings
from app.domain.cnpj import is_valid_cnpj, only_digits
from app.domain.money import format_brl


def _as_decimal(value) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(0)


def _as_int(value) -> int:
    try:
        return int(Decimal(str(value)))
    except (InvalidOperation, TypeError, ValueError):
        return 0


def _as_date(value) -> date | None:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def validate(extracted: dict) -> list[str]:
    errors: list[str] = []

    # Regra 1: campos obrigatórios.
    required = {
        "document_number": "número da nota",
        "issue_date": "data de emissão",
        "supplier_name": "nome do emitente",
        "supplier_cnpj": "CNPJ do emitente",
        "total_cents": "valor total",
    }
    for key, label in required.items():
        if not extracted.get(key):
            errors.append(f"Campo obrigatório ausente: {label}.")

    items = extracted.get("items") or []
    if not isinstance(items, list) or len(items) == 0:
        errors.append("A nota deve conter pelo menos um item.")

    # Regra 2: CNPJ do emitente.
    cnpj = extracted.get("supplier_cnpj")
    if cnpj and not is_valid_cnpj(str(cnpj)):
        errors.append(f"CNPJ do emitente inválido: {only_digits(str(cnpj))}.")

    # Regra 3: quantidade × preço unitário = total de cada item.
    items_sum = 0
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            errors.append(f"Item {index} está em formato inválido.")
            continue
        qty = _as_decimal(item.get("quantity"))
        unit = _as_int(item.get("unit_price_cents"))
        total = _as_int(item.get("total_cents"))
        expected = (qty * Decimal(unit)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        if abs(int(expected) - total) > 1:
            errors.append(
                f"Item {index} ({item.get('description', 'sem descrição')}): "
                f"{qty} × {format_brl(unit)} deveria ser {format_brl(int(expected))}, "
                f"mas o total informado é {format_brl(total)}."
            )
        items_sum += total

    # Regra 4: soma dos itens = total da nota.
    invoice_total = _as_int(extracted.get("total_cents"))
    if items and abs(items_sum - invoice_total) > 1:
        errors.append(
            f"A soma dos itens é {format_brl(items_sum)}, "
            f"mas o total extraído é {format_brl(invoice_total)}."
        )

    # Regra 5: data de emissão nem no futuro nem além da idade máxima configurada.
    today = date.today()
    issue = _as_date(extracted.get("issue_date"))
    if extracted.get("issue_date") and issue is None:
        errors.append("Data de emissão inválida; use o formato AAAA-MM-DD.")
    elif issue is not None:
        if issue > today:
            errors.append("A data de emissão não pode estar no futuro.")
        if issue < today - timedelta(days=settings.max_invoice_age_days):
            errors.append(
                f"A data de emissão é anterior a {settings.max_invoice_age_days} dias."
            )

    # Regra 6: vencimento não pode ser anterior à emissão.
    due = _as_date(extracted.get("due_date"))
    if extracted.get("due_date") and due is None:
        errors.append("Data de vencimento inválida; use o formato AAAA-MM-DD.")
    elif issue is not None and due is not None and due < issue:
        errors.append(
            f"Vencimento ({due.isoformat()}) é anterior à emissão ({issue.isoformat()})."
        )

    return errors
