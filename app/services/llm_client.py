from typing import Any, Protocol

import httpx

from app.errors import UpstreamAPIError, UpstreamTimeoutError


class LLMClient(Protocol):
    model_name: str

    async def aclose(self) -> None:
        ...

    async def create_chat_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        ...


class ChatCompletionsClient:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        timeout_seconds: float,
        model_name: str,
        provider_name: str,
    ):
        self.model_name = model_name
        self.provider_name = provider_name
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout_seconds,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def create_chat_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        try:
            response = await self._client.post("/chat/completions", json=payload)
        except httpx.TimeoutException as exc:
            raise UpstreamTimeoutError(f"{self.provider_name} request timed out") from exc
        except httpx.HTTPError as exc:
            raise UpstreamAPIError(f"{self.provider_name} request failed: {exc}") from exc

        if response.status_code >= 400:
            text = response.text.strip()
            raise UpstreamAPIError(
                message=f"{self.provider_name} error ({response.status_code}): {text}",
                status_code=response.status_code,
            )

        try:
            return response.json()
        except ValueError as exc:
            raise UpstreamAPIError(
                message=f"{self.provider_name} returned a non-JSON response",
                status_code=response.status_code,
            ) from exc


def create_llm_client(
    provider: str,
    api_key: str,
    base_url: str,
    timeout_seconds: float,
    model_name: str,
) -> LLMClient:
    provider_normalized = provider.strip().lower()

    if provider_normalized == "openrouter":
        return ChatCompletionsClient(
            api_key=api_key,
            base_url=base_url,
            timeout_seconds=timeout_seconds,
            model_name=model_name,
            provider_name="OpenRouter",
        )

    if provider_normalized == "openai":
        return ChatCompletionsClient(
            api_key=api_key,
            base_url=base_url,
            timeout_seconds=timeout_seconds,
            model_name=model_name,
            provider_name="OpenAI-compatible provider",
        )

    raise ValueError("Unsupported LLM provider. Use one of: openrouter, openai")
