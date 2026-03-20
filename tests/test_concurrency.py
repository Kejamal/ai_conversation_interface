import asyncio

from httpx import ASGITransport, AsyncClient

import app.main as main_module


class FakeConcurrentLLMClient:
    def __init__(self, delay_seconds: float = 0.03):
        self.model_name = "fake-concurrent-model"
        self._delay_seconds = delay_seconds
        self._lock = asyncio.Lock()
        self._in_flight = 0
        self.max_in_flight = 0

    async def aclose(self):
        return None

    async def create_chat_completion(self, messages, temperature=None, max_tokens=None):
        async with self._lock:
            self._in_flight += 1
            if self._in_flight > self.max_in_flight:
                self.max_in_flight = self._in_flight

        try:
            await asyncio.sleep(self._delay_seconds)
            user_text = messages[-1]["content"]
            return {
                "choices": [{"message": {"content": f"echo: {user_text}"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            }
        finally:
            async with self._lock:
                self._in_flight -= 1


def test_chat_concurrency_with_asyncio_gather():
    main_module.app.state.persona = "You are a concise assistant."
    fake_client = FakeConcurrentLLMClient(delay_seconds=0.03)
    main_module.app.state.llm_client = fake_client

    total_requests = 25

    async def run_case():
        transport = ASGITransport(app=main_module.app)
        async with AsyncClient(transport=transport, base_url="http://test") as async_client:
            tasks = [
                async_client.post(
                    "/chat",
                    json={
                        "messages": [{"role": "user", "content": f"msg-{i}"}],
                    },
                )
                for i in range(total_requests)
            ]
            responses = await asyncio.gather(*tasks)

        assert len(responses) == total_requests
        for i, response in enumerate(responses):
            assert response.status_code == 200
            payload = response.json()
            assert payload["reply"] == f"echo: msg-{i}"
            assert payload["model"] == "fake-concurrent-model"

    asyncio.run(run_case())

    # If max_in_flight == 1, requests were effectively serialized.
    assert fake_client.max_in_flight >= 2
