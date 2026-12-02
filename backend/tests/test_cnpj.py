import random

from app.domain.cnpj import (
    format_cnpj,
    generate_cnpj,
    is_valid_cnpj,
    only_digits,
)


def test_generate_cnpj_is_valid_and_deterministic():
    a = generate_cnpj(random.Random(42))
    b = generate_cnpj(random.Random(42))
    assert a == b
    assert len(a) == 14
    assert is_valid_cnpj(a)


def test_valid_cnpj_with_and_without_mask():
    cnpj = generate_cnpj(random.Random(7))
    assert is_valid_cnpj(cnpj)
    assert is_valid_cnpj(format_cnpj(cnpj))
    assert format_cnpj(cnpj) == f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}"


def test_invalid_check_digits():
    cnpj = list(generate_cnpj(random.Random(11)))
    cnpj[-1] = "0" if cnpj[-1] != "0" else "1"
    assert not is_valid_cnpj("".join(cnpj))


def test_repeated_digits_and_wrong_length():
    assert not is_valid_cnpj("11111111111111")
    assert not is_valid_cnpj("123456789")
    assert not is_valid_cnpj("")


def test_only_digits():
    assert only_digits("12.345.678/0001-95") == "12345678000195"
