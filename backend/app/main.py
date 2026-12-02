"""Aplicação FastAPI: lifespan, CORS e routers."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import database_ok, run_migrations
from app import models  # noqa: F401 — registra as tabelas antes das migrações
from app.api import (
    admin,
    dev,
    invoices,
    public_config,
    purchase_orders,
    samples,
    suppliers,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Schema versionado: um banco zerado sobe com `alembic upgrade head`.
    run_migrations()
    from app.graph import runner

    runner.init_graph()
    # Recuperação: retoma do checkpoint notas presas em PROCESSING após uma queda.
    runner.recover_stuck_invoices()
    yield
    runner.close_graph()


app = FastAPI(title="Contas a Pagar", lifespan=lifespan)
for module in (invoices, admin, samples, purchase_orders, suppliers, public_config, dev):
    app.include_router(module.router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "db": database_ok(),
        "llm_provider": settings.llm_provider,
    }
