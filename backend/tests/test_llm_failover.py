from unittest.mock import MagicMock, patch
from app.services.openai_client import OpenAIService


def test_failover_from_openai_quota_exhausted_to_gemini_free(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-exhausted")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test-gemini-backup")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setenv("MEDTRUST_ENV_FILE", "nonexistent_env_for_test")

    svc = OpenAIService()
    assert svc.is_configured() is True

    calls: list[str] = []

    def fake_make_client(spec):
        calls.append(spec["name"])
        mock_client = MagicMock()
        if spec["name"] == "openai":
            mock_client.chat.completions.create.side_effect = RuntimeError("Error code: 429 - insufficient_quota")
        else:
            choice = MagicMock()
            choice.message.content = '{"answer": "Handled safely by Gemini backup"}'
            resp = MagicMock()
            resp.choices = [choice]
            mock_client.chat.completions.create.return_value = resp
        return mock_client

    with patch.object(svc, "_make_client", side_effect=fake_make_client):
        result = svc.chat_json("Return JSON", "Hello")

    assert result == {"answer": "Handled safely by Gemini backup"}
    assert calls == ["openai", "gemini"]
    assert svc.last_provider == "gemini"


def test_failover_cascades_openai_gemini_to_groq_and_grok(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test-gemini")
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test-groq")
    monkeypatch.setenv("XAI_API_KEY", "xai-test-grok")
    monkeypatch.setenv("MEDTRUST_ENV_FILE", "nonexistent_env_for_test")

    svc = OpenAIService()
    calls: list[str] = []

    def fake_make_client(spec):
        calls.append(spec["name"])
        mock_client = MagicMock()
        if spec["name"] in {"openai", "gemini", "groq"}:
            mock_client.chat.completions.create.side_effect = RuntimeError("429 quota exceeded")
        else:
            choice = MagicMock()
            choice.message.content = '{"status": "grok_ok"}'
            resp = MagicMock()
            resp.choices = [choice]
            mock_client.chat.completions.create.return_value = resp
        return mock_client

    with patch.object(svc, "_make_client", side_effect=fake_make_client):
        result = svc.chat_json("Return JSON", "Test cascade")

    assert result == {"status": "grok_ok"}
    assert calls == ["openai", "gemini", "groq", "grok"]
    assert svc.last_provider == "grok"
