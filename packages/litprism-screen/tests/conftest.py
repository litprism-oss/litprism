import pytest


@pytest.fixture(autouse=True)
def _unpaced(monkeypatch):
    """Tests never wait for the per-minute pacer (LLM_RPM=0 = unpaced); pacing tests override."""
    monkeypatch.setenv("LLM_RPM", "0")
    monkeypatch.delenv("LLM_RPM_LIMITS", raising=False)
    monkeypatch.delenv("LLM_TIMEOUT", raising=False)
    monkeypatch.delenv("LLM_TIMEOUT_LIMITS", raising=False)
