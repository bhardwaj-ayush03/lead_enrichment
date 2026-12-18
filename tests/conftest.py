import pytest

from enricher.schema import LLMExtraction


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for key in (
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "TAVILY_API_KEY",
        "LANGSMITH_TRACING",
        "LANGCHAIN_TRACING_V2",
    ):
        monkeypatch.delenv(key, raising=False)

    def deny(*args, **kwargs):
        pytest.fail("Network access in offline test")

    monkeypatch.setattr("socket.socket.connect", deny)
    monkeypatch.setattr("socket.getaddrinfo", deny)


@pytest.fixture
def data():
    return LLMExtraction(overview="Acme builds tools. Teams use them.", icp="Teams", confidence=0.8)
