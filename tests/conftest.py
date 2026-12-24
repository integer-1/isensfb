import pytest


@pytest.fixture(autouse=True)
def no_real_api_key(monkeypatch):
    """Tests must never call the real API, whatever the environment or .env holds."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
