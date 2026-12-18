from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from enricher import extractor as x
from enricher.schema import LLMExtraction


async def test_fallback(monkeypatch, data):
    monkeypatch.setenv("GROQ_API_KEY", "fake")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake")
    clients = [MagicMock(), MagicMock()]
    clients[0].chat.completions.create_with_completion = AsyncMock(
        side_effect=RuntimeError("429 try again in 2s")
    )
    raw = SimpleNamespace(usage=SimpleNamespace(prompt_tokens=800, completion_tokens=50))
    clients[1].chat.completions.create_with_completion = AsyncMock(return_value=(data, raw))
    monkeypatch.setattr(x, "AsyncOpenAI", MagicMock())
    monkeypatch.setattr(x.instructor, "from_openai", MagicMock(side_effect=clients))
    sleep = AsyncMock()
    monkeypatch.setattr(x.asyncio, "sleep", sleep)
    result, usage, errors = await x._complete(LLMExtraction, "system", "user")
    assert result == data and usage.prompt_tokens == 800 and usage.estimated_cost_usd == 0
    assert "429" in errors[0] and sleep.await_count == 2
    assert x._estimate_cost(x.get_providers()[0], 1000, 100, 500) == 0.000321
