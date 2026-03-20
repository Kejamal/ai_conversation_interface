from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator


class Settings(BaseSettings):
    # New generic fields
    llm_provider: str = "openrouter"
    llm_api_key: str | None = None
    llm_base_url: str | None = None
    llm_timeout_seconds: float | None = None

    # Legacy-compatible fields
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_timeout_seconds: float = 60.0

    model_name: str = "anthropic/claude-sonnet-4.6"
    persona_file_path: str = "persona.txt"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("llm_provider")
    @classmethod
    def validate_llm_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized in {"openrouter"}:
            return "openrouter"
        if normalized in {"openai", "openai_sdk", "openai-compatible"}:
            return "openai"
        raise ValueError(
            "Unsupported LLM provider. Use one of: openrouter, openai"
        )

    @property
    def resolved_api_key(self) -> str:
        api_key = self.llm_api_key or self.openrouter_api_key
        if not api_key:
            raise ValueError("Missing API key: set LLM_API_KEY or OPENROUTER_API_KEY")
        return api_key

    @property
    def resolved_base_url(self) -> str:
        if self.llm_base_url:
            return self.llm_base_url

        if self.llm_provider == "openrouter":
            return self.openrouter_base_url
        if self.llm_provider == "openai":
            return "https://api.openai.com/v1"
        return self.openrouter_base_url

    @property
    def resolved_timeout_seconds(self) -> float:
        if self.llm_timeout_seconds is not None:
            return self.llm_timeout_seconds
        return self.openrouter_timeout_seconds


def get_settings() -> Settings:
    return Settings()
