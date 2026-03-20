import asyncio

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

import app.main as main_module
from app.errors import UpstreamAPIError, UpstreamTimeoutError


@pytest.fixture
def client(monkeypatch, tmp_path):
    persona_path = tmp_path / "persona.txt"
    persona_path.write_text("You are a concise assistant.", encoding="utf-8")

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("PERSONA_FILE_PATH", str(persona_path))

    with TestClient(main_module.app) as test_client:
        yield test_client


def test_chat_validation_empty_messages(client):
    resp = client.post("/chat", json={"messages": []})
    assert resp.status_code == 422


def test_chat_validation_invalid_role(client):
    payload = {
        "messages": [{"role": "developer", "content": "hello"}],
    }
    resp = client.post("/chat", json=payload)
    assert resp.status_code == 422


def test_chat_validation_temperature_out_of_range(client):
    payload = {
        "messages": [{"role": "user", "content": "hello"}],
        "temperature": 9,
    }
    resp = client.post("/chat", json=payload)
    assert resp.status_code == 422


def test_chat_maps_upstream_api_error_to_502(client):
    async def _raise_error(*args, **kwargs):
        raise UpstreamAPIError("sensitive upstream details")

    main_module.app.state.llm_client.create_chat_completion = _raise_error

    payload = {
        "messages": [{"role": "user", "content": "hello"}],
    }
    resp = client.post("/chat", json=payload)

    assert resp.status_code == 502
    detail = resp.json()["detail"]
    assert "Upstream model service error" in detail
    assert "error_id=" in detail
    assert "sensitive upstream details" not in detail


def test_chat_maps_upstream_timeout_to_504(client):
    async def _raise_timeout(*args, **kwargs):
        raise UpstreamTimeoutError("timed out")

    main_module.app.state.llm_client.create_chat_completion = _raise_timeout

    payload = {
        "messages": [{"role": "user", "content": "hello"}],
    }
    resp = client.post("/chat", json=payload)

    assert resp.status_code == 504
    assert "Upstream model service timed out" in resp.json()["detail"]
    assert "error_id=" in resp.json()["detail"]


def test_profile_summary_maps_upstream_api_error_to_502(client):
    async def _raise_error(*args, **kwargs):
        raise UpstreamAPIError("sensitive upstream details")

    main_module.app.state.llm_client.create_chat_completion = _raise_error

    payload = {
        "messages": [{"role": "user", "content": "hello"}],
    }
    resp = client.post("/profile-summary", json=payload)

    assert resp.status_code == 502
    detail = resp.json()["detail"]
    assert "Upstream model service error" in detail
    assert "error_id=" in detail
    assert "sensitive upstream details" not in detail


def test_startup_fails_when_api_key_missing(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    persona_path = tmp_path / "persona.txt"
    persona_path.write_text("You are a concise assistant.", encoding="utf-8")

    monkeypatch.setenv("PERSONA_FILE_PATH", str(persona_path))
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    with pytest.raises(Exception, match="Missing API key"):
        with TestClient(main_module.app):
            pass


def test_startup_fails_when_persona_missing(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    missing_persona_path = tmp_path / "missing_persona.txt"

    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("PERSONA_FILE_PATH", str(missing_persona_path))

    with pytest.raises(Exception, match="Persona file does not exist"):
        with TestClient(main_module.app):
            pass


def test_async_e2e_chat_with_asgi_transport():
    class FakeLLMClient:
        model_name = "fake-model"

        async def aclose(self):
            return None

        async def create_chat_completion(self, messages, temperature=None, max_tokens=None):
            return {
                "choices": [{"message": {"content": "ok"}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                }

    main_module.app.state.persona = "You are a concise assistant."
    main_module.app.state.llm_client = FakeLLMClient()

    async def run_case():
        transport = ASGITransport(app=main_module.app)
        async with AsyncClient(transport=transport, base_url="http://test") as async_client:
            resp = await async_client.post(
                "/chat",
                json={"messages": [{"role": "user", "content": "hello"}]},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["reply"] == "ok"
        assert body["model"] == "fake-model"

    asyncio.run(run_case())
