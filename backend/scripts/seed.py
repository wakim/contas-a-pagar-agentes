"""Dados iniciais fictícios. Idempotente: rodar duas vezes não duplica nada."""

import json
import random
import sys
import uuid
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.db import SessionLocal, create_all  # noqa: E402
from app.domain.cnpj import generate_cnpj, format_cnpj  # noqa: E402
from app.models import PurchaseOrder, PurchaseOrderItem, Supplier  # noqa: E402

SEED = 20261115

SUPPLIERS = [
    ("Papelaria Horizonte Ltda", "financeiro@papelariahorizonte.example"),
    ("TecnoParts Componentes Ltda", "cobranca@tecnoparts.example"),
    ("Limpeza Total Serviços Ltda", "contato@limpezatotal.example"),
    ("Gráfica Aurora Ltda", "financeiro@graficaaurora.example"),
]

ORDERS = [
    (
        "PO-1001",
        0,
        [("Papel A4 75g caixa 10 resmas", 50, 2500, 125000)],
    ),
    ("PO-1002", 1, [("Monitor 27 polegadas", 8, 230000, 1840000)]),
    ("PO-1003", 2, [("Kit limpeza profissional", 20, 8990, 179800)]),
    ("PO-1004", 3, [("Cartão de visita couchê (cento)", 500, 320, 160000)]),
]


def build_fixtures() -> dict:
    rng = random.Random(SEED)
    cnpjs = [generate_cnpj(rng) for _ in SUPPLIERS]
    return {
        "suppliers": [
            {
                "name": name,
                "email": email,
                "cnpj": cnpj,
                "cnpj_formatted": format_cnpj(cnpj),
            }
            for (name, email), cnpj in zip(SUPPLIERS, cnpjs)
        ],
        "purchase_orders": [
            {
                "number": number,
                "supplier": SUPPLIERS[index][0],
                "total_cents": sum(item[3] for item in items),
                "items": [
                    {
                        "description": desc,
                        "quantity": qty,
                        "unit_price_cents": unit,
                        "total_cents": total,
                    }
                    for desc, qty, unit, total in items
                ],
            }
            for number, index, items in ORDERS
        ],
    }


def run() -> None:
    create_all()
    fixtures = build_fixtures()

    with SessionLocal() as session:
        suppliers_by_name: dict[str, Supplier] = {}
        for entry in fixtures["suppliers"]:
            supplier = session.query(Supplier).filter_by(cnpj=entry["cnpj"]).one_or_none()
            if supplier is None:
                supplier = Supplier(
                    id=uuid.uuid4(),
                    name=entry["name"],
                    cnpj=entry["cnpj"],
                    email=entry["email"],
                )
                session.add(supplier)
                session.flush()
            suppliers_by_name[entry["name"]] = supplier

        for entry in fixtures["purchase_orders"]:
            order = (
                session.query(PurchaseOrder)
                .filter_by(number=entry["number"])
                .one_or_none()
            )
            if order is None:
                order = PurchaseOrder(
                    id=uuid.uuid4(),
                    number=entry["number"],
                    supplier_id=suppliers_by_name[entry["supplier"]].id,
                    status="open",
                    total_cents=entry["total_cents"],
                )
                session.add(order)
                session.flush()
                for item in entry["items"]:
                    session.add(
                        PurchaseOrderItem(
                            id=uuid.uuid4(),
                            purchase_order_id=order.id,
                            description=item["description"],
                            quantity=item["quantity"],
                            unit_price_cents=item["unit_price_cents"],
                        )
                    )
        session.commit()

    out = BACKEND_DIR / "samples" / "fixtures.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(fixtures, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Seed concluído. Fornecedores: {len(SUPPLIERS)}; pedidos: {len(ORDERS)}.")


if __name__ == "__main__":
    run()
