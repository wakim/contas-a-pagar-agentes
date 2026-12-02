"""Formatação de dinheiro em reais (entrada sempre em centavos)."""

from decimal import Decimal


def format_brl(cents: int | float | Decimal) -> str:
    value = Decimal(int(cents)) / Decimal(100)
    inteiro, centavos = f"{value:.2f}".split(".")
    inteiro_com_pontos = f"{int(inteiro):,}".replace(",", ".")
    sinal = "-" if int(cents) < 0 else ""
    return f"{sinal}R$ {inteiro_com_pontos},{centavos}"
