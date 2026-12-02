"""Configuração central. Todas as variáveis vêm de .env ou do ambiente."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "dev"
    # SQLAlchemy usa o driver psycopg com o prefixo +psycopg.
    database_url: str = "postgresql+psycopg://app:app@localhost:5432/invoices"
    # O psycopg puro (checkpointer) usa a URL sem o +psycopg.
    checkpoint_database_url: str = "postgresql://app:app@localhost:5432/invoices"
    storage_dir: str = "./storage/invoices"
    samples_dir: str = "./samples"
    cors_origins: str = "http://localhost:3000"
    llm_provider: str = "mock"
    llm_model: str = "deepseek-v4.1-flash"
    opencode_base_url: str = "https://opencode.ai/zen/v1"
    opencode_api_key: str = ""
    mock_first_attempt_error: bool = True
    # Só para testes de recuperação: atrasa o mock para permitir derrubar o backend.
    mock_delay_ms: int = 0
    approval_threshold_cents: int = 500000
    max_extraction_attempts: int = 3
    # Segurança/privacidade (P1-5). 0 desliga o limite (útil em teste).
    rate_limit_upload_per_minute: int = 60
    rate_limit_decisions_per_minute: int = 30
    # Retenção de PDFs, eventos, decisões e e-mails (script scripts/purge.py).
    retention_days: int = 180
    # Robustez de PDF/LLM (P1-6).
    max_pdf_pages: int = 20
    max_pdf_chars: int = 200_000
    llm_transient_retries: int = 1
    llm_retry_backoff_ms: int = 250
    # Regras de negócio configuráveis (P1-7).
    unit_price_tolerance_bps: int = 50  # 50 bps = 0,5%
    total_tolerance_cents: int = 5
    max_invoice_age_days: int = 365

    @property
    def storage_path(self) -> Path:
        p = Path(self.storage_dir)
        return p if p.is_absolute() else BACKEND_DIR / p

    @property
    def samples_path(self) -> Path:
        p = Path(self.samples_dir)
        return p if p.is_absolute() else BACKEND_DIR / p

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
