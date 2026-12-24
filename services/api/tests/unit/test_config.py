from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings

GOOD_SECRET = "a-properly-long-random-secret-value-0123456789"


def build(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "database_url": SecretStr("postgresql+asyncpg://u:p@localhost/db"),
        "session_secret": SecretStr(GOOD_SECRET),
        "app_env": "local",
    }
    values.update(overrides)
    return Settings(**values)


def test_valid_local_settings_load() -> None:
    settings = build()
    assert settings.app_env == "local"
    assert not settings.is_hardened


def test_short_session_secret_is_rejected() -> None:
    with pytest.raises(ValidationError, match="at least 32"):
        build(session_secret=SecretStr("too-short"))


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_placeholder_secret_is_rejected_when_hardened(environment: str) -> None:
    with pytest.raises(ValidationError, match="placeholder"):
        build(app_env=environment, session_secret=SecretStr("CHANGE_ME_" + "x" * 40))


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_insecure_cookies_are_rejected_when_hardened(environment: str) -> None:
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        build(app_env=environment, cookie_secure=False)


def test_insecure_cookies_are_allowed_locally() -> None:
    assert build(cookie_secure=False).cookie_secure is False


def test_wildcard_cors_origin_is_rejected() -> None:
    with pytest.raises(ValidationError, match="exact origins"):
        build(cors_origins=["*"])


def test_secrets_are_not_exposed_by_repr() -> None:
    rendered = repr(
        build(
            anthropic_api_key=SecretStr("sk-ant-test-secret-value"),
            gemini_api_key=SecretStr("gemini-test-secret-value"),
            openai_api_key=SecretStr("sk-openai-test-secret-value"),
        )
    )
    assert GOOD_SECRET not in rendered
    assert "u:p@localhost" not in rendered
    assert "sk-ant-test-secret-value" not in rendered
    assert "gemini-test-secret-value" not in rendered
    assert "sk-openai-test-secret-value" not in rendered


def test_rag_settings_defaults() -> None:
    settings = build()
    assert settings.redis_url == "redis://127.0.0.1:6379/0"
    assert settings.answer_max_attempts == 30
    assert settings.answer_window_seconds == 60
    assert settings.embedding_provider == "mock"
    assert settings.answer_provider == "mock"
    assert settings.anthropic_model == "claude-sonnet-5"
    assert settings.anthropic_api_key.get_secret_value() == ""
    assert settings.gemini_model == "gemini-4-hydrogen"
    assert settings.gemini_api_key.get_secret_value() == ""
    assert settings.openai_api_key.get_secret_value() == ""


def test_openai_embedding_provider_requires_a_key() -> None:
    with pytest.raises(ValidationError, match="OPENAI_API_KEY"):
        build(embedding_provider="openai")


def test_hardened_environment_rejects_mock_embeddings() -> None:
    with pytest.raises(ValidationError, match="EMBEDDING_PROVIDER=mock"):
        build(app_env="production")


def test_hardened_environment_rejects_mock_answers() -> None:
    with pytest.raises(ValidationError, match="ANSWER_PROVIDER=mock"):
        build(
            app_env="production",
            embedding_provider="openai",
            openai_api_key=SecretStr("sk-openai-test-value"),
        )


def test_openai_embedding_provider_accepts_a_key() -> None:
    settings = build(embedding_provider="openai", openai_api_key=SecretStr("sk-openai-test-value"))
    assert settings.embedding_provider == "openai"


def test_anthropic_answer_provider_requires_a_key() -> None:
    with pytest.raises(ValidationError, match="ANTHROPIC_API_KEY"):
        build(answer_provider="anthropic")


def test_hardened_anthropic_provider_rejects_placeholder_key() -> None:
    with pytest.raises(ValidationError, match="must be configured"):
        build(
            app_env="production",
            embedding_provider="openai",
            openai_api_key=SecretStr("sk-openai-test-value"),
            answer_provider="anthropic",
            anthropic_api_key=SecretStr("CHANGE_ME_anthropic_key"),
        )


def test_anthropic_answer_provider_accepts_a_key() -> None:
    settings = build(
        answer_provider="anthropic",
        anthropic_api_key=SecretStr("sk-ant-test-value"),
    )
    assert settings.answer_provider == "anthropic"


def test_gemini_answer_provider_requires_a_key() -> None:
    with pytest.raises(ValidationError, match="GEMINI_API_KEY"):
        build(answer_provider="gemini")


def test_hardened_gemini_provider_rejects_placeholder_key() -> None:
    with pytest.raises(ValidationError, match="must be configured"):
        build(
            app_env="production",
            embedding_provider="openai",
            openai_api_key=SecretStr("sk-openai-test-value"),
            answer_provider="gemini",
            gemini_api_key=SecretStr("CHANGE_ME_gemini_key"),
        )


def test_gemini_answer_provider_accepts_a_key() -> None:
    settings = build(answer_provider="gemini", gemini_api_key=SecretStr("gemini-test-value"))
    assert settings.answer_provider == "gemini"
