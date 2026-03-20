import pytest

from app.config import Settings


def test_llm_provider_normalized_openai_alias(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    settings = Settings(
        _env_file=None,
        llm_provider="openai_sdk",
        llm_api_key="k",
        model_name="m",
    )
    assert settings.llm_provider == "openai"


def test_llm_provider_invalid_raises(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(ValueError, match="Unsupported LLM provider"):
        Settings(
            _env_file=None,
            llm_provider="unknown",
            llm_api_key="k",
            model_name="m",
        )


def test_openai_default_base_url(monkeypatch):
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("OPENROUTER_BASE_URL", raising=False)
    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        llm_api_key="k",
        model_name="m",
    )
    assert settings.resolved_base_url == "https://api.openai.com/v1"


def test_llm_base_url_overrides_provider_default(monkeypatch):
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("OPENROUTER_BASE_URL", raising=False)
    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        llm_api_key="k",
        llm_base_url="https://example.com/v1",
        model_name="m",
    )
    assert settings.resolved_base_url == "https://example.com/v1"


def test_resolved_api_key_falls_back_to_legacy_openrouter_key(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    settings = Settings(
        _env_file=None,
        llm_provider="openrouter",
        openrouter_api_key="legacy-key",
        model_name="m",
    )
    assert settings.resolved_api_key == "legacy-key"
