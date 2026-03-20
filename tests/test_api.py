from unittest.mock import AsyncMock
import asyncio

import pytest
import httpx
from fastapi.testclient import TestClient

from app.errors import UpstreamAPIError
from app.main import app
from app.services.llm_client import ChatCompletionsClient


@pytest.fixture
def client(monkeypatch, tmp_path):
    persona_path = tmp_path / "persona.txt"
    persona_path.write_text("You are a concise assistant.", encoding="utf-8")

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("PERSONA_FILE_PATH", str(persona_path))

    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_chat_success(client):
    app.state.llm_client.create_chat_completion = AsyncMock(
        return_value={
            "choices": [
                {"message": {"content": "你好，我可以帮你做学习计划。"}}
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 8},
        }
    )

    payload = {
        "session_id": "s-1",
        "messages": [{"role": "user", "content": "我想学Python"}],
    }
    resp = client.post("/chat", json=payload)

    assert resp.status_code == 200
    data = resp.json()
    assert data["reply"] == "你好，我可以帮你做学习计划。"
    assert data["session_id"] == "s-1"
    assert data["model"] == "anthropic/claude-sonnet-4.6"


def test_chat_success_with_content_blocks(client):
    app.state.llm_client.create_chat_completion = AsyncMock(
        return_value={
            "choices": [
                {
                    "message": {
                        "content": [
                            {"type": "text", "text": "第一段"},
                            {"type": "text", "text": "第二段"},
                        ]
                    }
                }
            ]
        }
    )

    payload = {
        "messages": [{"role": "user", "content": "test"}],
    }
    resp = client.post("/chat", json=payload)

    assert resp.status_code == 200
    assert resp.json()["reply"] == "第一段\n第二段"


def test_profile_summary_success(client):
    app.state.llm_client.create_chat_completion = AsyncMock(
        return_value={
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"profile_json":{"tags":["self-driven"],'
                            '"preferences":["hands-on examples"],'
                            '"communication_style":"direct",'
                            '"goals":["learn backend"],'
                            '"risks":["context switching"],'
                            '"evidence":["asked for concrete steps"]},'
                            '"profile_report":"用户目标明确，偏好实操。"}'
                        )
                    }
                }
            ],
            "usage": {"prompt_tokens": 20, "completion_tokens": 50},
        }
    )

    payload = {
        "messages": [
            {"role": "user", "content": "我想转后端开发"},
            {"role": "assistant", "content": "你平时如何学习？"},
            {"role": "user", "content": "我喜欢看例子然后自己敲"},
        ]
    }

    resp = client.post("/profile-summary", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["profile_json"]["tags"] == ["self-driven"]
    assert data["profile_report"] == "用户目标明确，偏好实操。"


def test_profile_summary_success_with_code_fence(client):
    app.state.llm_client.create_chat_completion = AsyncMock(
        return_value={
            "choices": [
                {
                    "message": {
                        "content": (
                            "Here is your result:\n"
                            "```json\n"
                            '{"profile_json":{"tags":["focused"],'
                            '"preferences":["examples"],'
                            '"communication_style":"concise",'
                            '"goals":["learn backend"],'
                            '"risks":["time management"],'
                            '"evidence":["asked for implementation"]},'
                            '"profile_report":"用户学习目标明确。"}'
                            "\n```"
                        )
                    }
                }
            ]
        }
    )

    payload = {
        "messages": [{"role": "user", "content": "test"}],
    }
    resp = client.post("/profile-summary", json=payload)

    assert resp.status_code == 200
    assert resp.json()["profile_json"]["tags"] == ["focused"]


def test_profile_summary_retry_then_fail(client):
    app.state.llm_client.create_chat_completion = AsyncMock(
        side_effect=[
            {"choices": [{"message": {"content": "not-json"}}]},
            {"choices": [{"message": {"content": "still-not-json"}}]},
        ]
    )

    payload = {
        "messages": [{"role": "user", "content": "hello"}],
    }

    resp = client.post("/profile-summary", json=payload)
    assert resp.status_code == 502
    assert "Structured summary parsing failed" in resp.json()["detail"]
    assert "error_id=" in resp.json()["detail"]


def test_profile_summary_success_with_multiple_json_objects(client):
    app.state.llm_client.create_chat_completion = AsyncMock(
        return_value={
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"foo":"bar"}\n'
                            '{"profile_json":{"tags":["focused"],'
                            '"preferences":["examples"],'
                            '"communication_style":"concise",'
                            '"goals":["learn backend"],'
                            '"risks":["time management"],'
                            '"evidence":["asked for implementation"]},'
                            '"profile_report":"用户学习目标明确。"}'
                        )
                    }
                }
            ]
        }
    )

    payload = {
        "messages": [{"role": "user", "content": "test"}],
    }
    resp = client.post("/profile-summary", json=payload)

    assert resp.status_code == 200
    assert resp.json()["profile_json"]["tags"] == ["focused"]


def test_llm_client_non_json_response_raises_upstream_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-json")

    transport = httpx.MockTransport(handler)
    async def run_case() -> None:
        client = ChatCompletionsClient(
            api_key="test-key",
            base_url="https://openrouter.ai/api/v1",
            timeout_seconds=10,
            model_name="test-model",
            provider_name="OpenRouter",
        )
        await client.aclose()
        client._client = httpx.AsyncClient(
            transport=transport,
            base_url="https://openrouter.ai/api/v1",
        )

        with pytest.raises(UpstreamAPIError, match="non-JSON"):
            await client.create_chat_completion(
                messages=[{"role": "user", "content": "hello"}],
            )

        await client.aclose()

    asyncio.run(run_case())
