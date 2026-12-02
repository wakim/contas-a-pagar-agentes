"""Fornecedores cadastrados (usados no formulário de novo pedido)."""

from fastapi import APIRouter
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Supplier
from app.schemas import SupplierOut

router = APIRouter(prefix="/api/suppliers", tags=["suppliers"])


@router.get("", response_model=list[SupplierOut])
def list_suppliers():
    with SessionLocal() as session:
        suppliers = list(session.scalars(select(Supplier).order_by(Supplier.name)))
        return [
            SupplierOut(
                id=str(supplier.id),
                name=supplier.name,
                cnpj=supplier.cnpj,
                email=supplier.email,
            )
            for supplier in suppliers
        ]
