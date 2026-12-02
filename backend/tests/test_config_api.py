"""P0-4: configuração pública do limite de aprovação."""

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

client = TestClient(app)


def test_config_returns_backend_settings():
    response = client.get("/api/config")
    assert response.status_code == 200
    body = response.json()
    assert body["approval_threshold_cents"] == settings.approval_threshold_cents
    assert body["max_extraction_attempts"] == settings.max_extraction_attempts
    assert body["llm_provider"] == settings.llm_provider


def test_config_reflects_changed_threshold(monkeypatch):
    monkeypatch.setattr(settings, "approval_threshold_cents", 123456)
    response = client.get("/api/config")
    assert response.status_code == 200
    assert response.json()["approval_threshold_cents"] == 123456
