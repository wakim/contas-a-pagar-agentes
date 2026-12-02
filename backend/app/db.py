"""Engine e sessões síncronas do SQLAlchemy."""

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import BACKEND_DIR, settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def create_all() -> None:
    """Cria as tabelas direto do metadata. Usado só nos testes (ver DECISIONS.md)."""
    Base.metadata.create_all(engine)


def alembic_config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
    return config


def run_migrations() -> None:
    """Aplica `alembic upgrade head` no startup.

    Bancos legados criados pelo antigo `create_all` não têm `alembic_version`.
    Nesse caso, marcamos o schema atual como head em vez de tentar recriar as
    tabelas; as migrações seguintes (P1-1/P1-2) aplicam só o que falta.
    """
    config = alembic_config()
    tables = set(inspect(engine).get_table_names())
    if "invoices" in tables and "alembic_version" not in tables:
        # Banco legado do antigo create_all: o schema equivale à 0001. Marca a
        # base e deixa o upgrade aplicar só as migrações seguintes.
        command.stamp(config, "0001_initial")
    command.upgrade(config, "head")


def database_ok() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
