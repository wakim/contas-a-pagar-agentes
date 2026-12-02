from app.llm.client import _friendly_error


def test_friendly_error_401():
    message = str(_friendly_error(RuntimeError("Error code: 401 - invalid key")))
    assert "chave de API" in message


def test_friendly_error_402_and_403():
    assert "sem crédito" in str(_friendly_error(RuntimeError("402 payment required")))
    assert "sem crédito" in str(_friendly_error(RuntimeError("403 forbidden")))
