import asyncio
from concurrent.futures import Future
from threading import Thread
from types import SimpleNamespace

import httpx
import pytest

from app.models.schemas import ChatMessage, ChatRequest
from app.services import ai_provider
from app.services.chat_engine import process_chat


@pytest.fixture
def provider_settings(monkeypatch):
    settings = SimpleNamespace(
        amd_tokenlab_api_key="fake-tokenlab-key",
        amd_tokenlab_base_url="https://amd.example.invalid/v1/v1/chat/completions/",
        amd_tokenlab_model="test-amd-model",
        gemini_api_key="fake-gemini-key",
        gemini_model="models/test-gemini-model",
    )
    monkeypatch.setattr(ai_provider, "get_settings", lambda: settings)
    ai_provider.reset_provider_state()
    yield settings
    if ai_provider._STATE.lock.acquire(blocking=False):
        ai_provider._STATE.lock.release()
        ai_provider.reset_provider_state()


def test_timeout_enters_cooldown_and_returns_a_manual_answer(monkeypatch, provider_settings):
    calls = []

    def timeout(endpoint, headers, payload):
        calls.append(endpoint)
        raise httpx.ReadTimeout("mocked")

    monkeypatch.setattr(ai_provider, "_post_with_deadline", timeout)
    request = ChatRequest(messages=[ChatMessage(role="user", content="Summarize emissions")])
    response = process_chat(request)
    assert response.engine == "manual_mode"
    assert response.provider_error_code == "timeout"
    assert response.external_api_called
    assert response.reply
    result = Future()

    def another_chat():
        try:
            result.set_result(process_chat(request))
        except Exception as exc:
            result.set_exception(exc)

    Thread(target=another_chat, daemon=True).start()
    assert result.result(timeout=2).provider_error_code == "timeout"
    assert calls == ["https://amd.example.invalid/v1/chat/completions"]


def test_gemini_fallback_normalizes_model_and_ignores_thoughts(monkeypatch, provider_settings):
    def reply(endpoint, headers, payload):
        if "Authorization" in headers:
            assert "x-goog-api-key" not in headers
            return httpx.Response(404)
        assert endpoint.endswith("/test-gemini-model:generateContent")
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [
                {"text": "hidden thought", "thought": True},
                {"text": "Workspace summary"},
            ]}}],
        })

    monkeypatch.setattr(ai_provider, "_post_with_deadline", reply)
    result = ai_provider.generate_text([{"role": "user", "content": "Summarize"}], allow_fallback=True)
    assert result.ok and result.fallback_used
    assert result.text == "Workspace summary"
    assert ai_provider.get_provider_status()["providers"]["amd_tokenlab"]["last_error_code"] == "model_not_found"


def test_provider_deadline_cancels_slow_http(monkeypatch):
    async def delayed_response(request):
        await asyncio.sleep(2)
        return httpx.Response(200)

    client = httpx.AsyncClient
    monkeypatch.setattr(ai_provider.httpx, "AsyncClient", lambda **kwargs: client(
        **kwargs, transport=httpx.MockTransport(delayed_response)
    ))
    monkeypatch.setattr(ai_provider, "CHAT_PROVIDER_DEADLINE_S", 0.02)
    with pytest.raises(TimeoutError):
        ai_provider._post_with_deadline("https://api.example.invalid/chat", {}, {})


def test_missing_keys_use_manual_mode_without_http(monkeypatch, provider_settings):
    provider_settings.amd_tokenlab_api_key = ""
    provider_settings.gemini_api_key = ""
    monkeypatch.setattr(ai_provider, "_post_with_deadline", lambda *_: pytest.fail("unexpected HTTP call"))
    request = ChatRequest(messages=[ChatMessage(role="user", content="उत्सर्जन समझाइए")], language="hi")
    response = process_chat(request)
    assert response.engine == "manual_mode"
    assert response.provider_error_code == "not_configured"
    assert response.language == "hi"
    assert not response.external_api_called
