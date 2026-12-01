import pytest

from app.config import load_settings


@pytest.fixture(autouse=True)
def no_secrets(monkeypatch):
    # Start every test without either secret in the environment
    monkeypatch.delenv("OIDC_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("AUTHENTIK_OIDC_CLIENT_SECRET", raising=False)


def test_uses_oidc_client_secret(monkeypatch):
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "own-secret")
    assert load_settings().client_secret == "own-secret"


def test_falls_back_to_authentik_secret(monkeypatch):
    monkeypatch.setenv("AUTHENTIK_OIDC_CLIENT_SECRET", "shared-secret")
    assert load_settings().client_secret == "shared-secret"


def test_oidc_client_secret_wins(monkeypatch):
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "own-secret")
    monkeypatch.setenv("AUTHENTIK_OIDC_CLIENT_SECRET", "shared-secret")
    assert load_settings().client_secret == "own-secret"


def test_fails_without_any_secret():
    with pytest.raises(RuntimeError, match="OIDC_CLIENT_SECRET"):
        load_settings()
