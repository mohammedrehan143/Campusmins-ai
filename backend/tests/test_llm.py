import sys
import types
from types import SimpleNamespace

from app.core.config import settings
from app.services.llm import GroqAnswerClient


def test_groq_sdk_receives_configured_model_timeout_and_messages(monkeypatch):
    captured = {}

    class FakeCompletions:
        @staticmethod
        def create(**kwargs):
            captured["request"] = kwargs
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Grounded response."))])

    class FakeGroq:
        def __init__(self, **kwargs):
            captured["client"] = kwargs
            self.chat = SimpleNamespace(completions=FakeCompletions())

    fake_module = types.ModuleType("groq")
    fake_module.Groq = FakeGroq
    monkeypatch.setitem(sys.modules, "groq", fake_module)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "llama-3.3-70b-versatile")
    monkeypatch.setattr(settings, "GROQ_TIMEOUT_SECONDS", 17.0)
    monkeypatch.setattr(settings, "GROQ_MAX_RETRIES", 2)
    monkeypatch.setattr(settings, "GROQ_MAX_COMPLETION_TOKENS", 900)
    messages = [{"role": "user", "content": "Use supplied evidence."}]

    answer = GroqAnswerClient.generate(messages)

    assert answer == "Grounded response."
    assert captured["client"] == {"api_key": "test-key", "timeout": 17.0, "max_retries": 2}
    assert captured["request"]["model"] == "llama-3.3-70b-versatile"
    assert captured["request"]["messages"] == messages
    assert captured["request"]["max_completion_tokens"] == 900


def test_groq_provider_errors_return_controlled_fallback(monkeypatch, caplog):
    class RateLimitError(Exception):
        status_code = 429

    class FakeCompletions:
        @staticmethod
        def create(**kwargs):
            raise RateLimitError("secret-bearing provider details")

    class FakeGroq:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    fake_module = types.ModuleType("groq")
    fake_module.Groq = FakeGroq
    monkeypatch.setitem(sys.modules, "groq", fake_module)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")

    assert GroqAnswerClient.generate([{"role": "user", "content": "test"}]) is None
    assert "status=429" in caplog.text
    assert "secret-bearing" not in caplog.text
