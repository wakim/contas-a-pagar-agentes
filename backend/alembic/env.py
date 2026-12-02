"""Configuração do Alembic. A URL vem sempre de app.config.settings."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app import models  # noqa: F401 — registra as tabelas no metadata
from app.config import settings
from app.db import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# SQLAlchemy aceita a URL com +psycopg; é a mesma do resto da aplicação.
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

target_metadata = Base.metadata

# As tabelas do checkpointer são criadas por PostgresSaver.setup() e não fazem
# parte das migrações da aplicação; o autogenerate deve ignorá-las.
IGNORED_PREFIXES = ("checkpoint",)
IGNORED_TABLES = {"alembic_version"}


def include_object(object, name, type_, reflected, compare_to):
    if type_ == "table" and (
        name in IGNORED_TABLES or name.startswith(IGNORED_PREFIXES)
    ):
        return False
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
