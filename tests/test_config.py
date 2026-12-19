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


def test_end_session_url_defaults_to_the_grocery_application(monkeypatch):
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "s")
    monkeypatch.delenv("OIDC_END_SESSION_URL", raising=False)
    monkeypatch.delenv("OIDC_BASE_URL", raising=False)
    assert load_settings().end_session_url == (
        "http://localhost:9000/application/o/grocery/end-session/"
    )


def test_delete_account_url_defaults_to_the_grocery_unenrollment_flow(monkeypatch):
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "s")
    monkeypatch.delenv("OIDC_DELETE_ACCOUNT_URL", raising=False)
    monkeypatch.setenv("OIDC_BASE_URL", "https://example.com/auth")
    assert load_settings().delete_account_url == (
        "https://example.com/auth/if/flow/grocery-unenrollment/"
    )


def test_delete_account_url_can_be_set(monkeypatch):
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "s")
    monkeypatch.setenv("OIDC_DELETE_ACCOUNT_URL", "https://sso.example.com/if/flow/bye/")
    assert load_settings().delete_account_url == "https://sso.example.com/if/flow/bye/"


def test_end_session_url_can_be_set(monkeypatch):
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "s")
    monkeypatch.setenv("OIDC_END_SESSION_URL", "https://sso.example.com/application/o/grocery/end-session/")
    assert load_settings().end_session_url == "https://sso.example.com/application/o/grocery/end-session/"
