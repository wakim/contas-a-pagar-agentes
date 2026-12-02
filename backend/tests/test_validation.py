from datetime import date, timedelta

from app.domain.validation import validate


def base_extraction(**overrides):
    data = {
        "document_number": "000123",
        "issue_date": (date.today() - timedelta(days=5)).isoformat(),
        "due_date": (date.today() + timedelta(days=25)).isoformat(),
        "supplier_name": "Papelaria Horizonte Ltda",
        "supplier_cnpj": "40792527000110",
        "purchase_order_number": "PO-1001",
        "items": [
            {
                "description": "Papel A4 75g caixa 10 resmas",
                "quantity": "50",
                "unit_price_cents": 2500,
                "total_cents": 125000,
            }
        ],
        "total_cents": 125000,
    }
    data.update(overrides)
    return data


def test_valid_extraction_has_no_errors():
    assert validate(base_extraction()) == []


def test_missing_required_fields():
    errors = validate(base_extraction(document_number="", supplier_name=""))
    assert any("número da nota" in e for e in errors)
    assert any("nome do emitente" in e for e in errors)


def test_invalid_cnpj():
    errors = validate(base_extraction(supplier_cnpj="12345678000196"))
    assert any("CNPJ do emitente inválido" in e for e in errors)


def test_item_math_error():
    data = base_extraction()
    data["items"][0]["total_cents"] = 124000
    errors = validate(data)
    assert any("deveria ser" in e for e in errors)


def test_item_sum_differs_from_invoice_total():
    errors = validate(base_extraction(total_cents=126000))
    assert any("A soma dos itens é R$ 1.250,00" in e for e in errors)


def test_issue_date_in_future_and_too_old():
    future = validate(base_extraction(issue_date=(date.today() + timedelta(days=1)).isoformat()))
    old = validate(base_extraction(issue_date=(date.today() - timedelta(days=366)).isoformat()))
    assert any("não pode estar no futuro" in e for e in future)
    assert any("anterior a 365 dias" in e for e in old)


def test_due_before_issue():
    errors = validate(base_extraction(due_date=(date.today() - timedelta(days=10)).isoformat()))
    assert any("anterior à emissão" in e for e in errors)


def test_no_items():
    assert any("pelo menos um item" in e for e in validate(base_extraction(items=[])))
