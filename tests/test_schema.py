import pytest
from pydantic import ValidationError

from enricher.schema import LLMExtraction, TeamMember


@pytest.mark.parametrize(
    "change",
    [
        dict(confidence=-0.1),
        dict(confidence=1.1),
        dict(contacts=["invalid"]),
        dict(overview="One."),
        dict(overview="One. Two. Three."),
    ],
)
def test_invalid(data, change):
    with pytest.raises(ValidationError):
        LLMExtraction(**(data.model_dump() | change))


@pytest.mark.parametrize(
    "url",
    [
        "https://bad.com",
        "https://notlinkedin.com/in/al",
        "https://bad.org/linkedin.com/in/a",
        "https://linkedin.com/in/",
    ],
)
def test_invalid_profile(url):
    assert TeamMember(name="Al", employer="Acme", linkedin_url=url).linkedin_url is None
