"""Validação e geração de CNPJ numérico (14 dígitos)."""

import random

WEIGHTS_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
WEIGHTS_2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]


def only_digits(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


def _check_digit(digits: str, weights: list[int]) -> str:
    total = sum(int(d) * w for d, w in zip(digits, weights))
    rest = total % 11
    return "0" if rest < 2 else str(11 - rest)


def is_valid_cnpj(value: str) -> bool:
    d = only_digits(value)
    if len(d) != 14 or d == d[0] * 14:
        return False
    return d[12] == _check_digit(d[:12], WEIGHTS_1) and d[13] == _check_digit(
        d[:13], WEIGHTS_2
    )


def generate_cnpj(rng: random.Random) -> str:
    base = "".join(str(rng.randint(0, 9)) for _ in range(8)) + "0001"
    d1 = _check_digit(base, WEIGHTS_1)
    d2 = _check_digit(base + d1, WEIGHTS_2)
    return base + d1 + d2


def format_cnpj(digits: str) -> str:
    d = only_digits(digits)
    if len(d) != 14:
        return d
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
