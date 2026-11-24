"""Production settings fail closed; the dev login is never honoured in production."""

from __future__ import annotations

from app.config import Settings, check_production_settings


def _prod(**overrides) -> Settings:
    base = dict(
        ENV="production",
        JWT_SECRET="x" * 40,
        API_KEY_PEPPER="y" * 40,
        OWNER_EMAIL="owner@example.com",
        COOKIE_SECURE=True,
        DEV_LOGIN=False,  # conftest sets KNOWLEDGE_DEV_LOGIN=1 for the API tests
        _env_file=None,
    )
    base.update(overrides)
    return Settings(**base)


def test_good_production_settings_have_no_errors():
    errors, warnings = check_production_settings(_prod())
    assert errors == []
    assert warnings == []


def test_default_secrets_are_errors():
    errors, _ = check_production_settings(_prod(JWT_SECRET="dev-only-not-secret-change-me"))
    assert any("JWT_SECRET" in e for e in errors)
    errors, _ = check_production_settings(_prod(API_KEY_PEPPER=""))
    assert any("API_KEY_PEPPER" in e for e in errors)


def test_dev_login_is_an_error_in_production_and_ignored():
    s = _prod(DEV_LOGIN=True)
    errors, _ = check_production_settings(s)
    assert any("DEV_LOGIN" in e for e in errors)
    assert s.dev_login_enabled is False


def test_dev_login_works_outside_production():
    s = Settings(ENV="development", DEV_LOGIN=True, _env_file=None)
    assert s.dev_login_enabled is True
    s = Settings(ENV="development", DEV_LOGIN=False, _env_file=None)
    assert s.dev_login_enabled is False


def test_owner_is_always_allowed():
    s = Settings(OWNER_EMAIL="Owner@Example.com", ALLOWED_EMAILS="a@x.io, B@y.io", _env_file=None)
    assert s.allowed_emails == frozenset({"owner@example.com", "a@x.io", "b@y.io"})


def test_missing_owner_is_an_error():
    errors, _ = check_production_settings(_prod(OWNER_EMAIL=None))
    assert any("OWNER_EMAIL" in e for e in errors)
