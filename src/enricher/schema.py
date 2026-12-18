from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, EmailStr, Field, field_validator


class TeamMember(BaseModel):
    name: str = Field(description="Full name of the person")
    title: str | None = Field(default=None, description="Role or title, e.g. 'CEO'")
    employer: str = Field(
        description=(
            "The company this person works for, according to the content. "
            "For a customer quote or case study, give the customer's company, "
            "not the company being analyzed."
        )
    )
    linkedin_url: str | None = Field(
        default=None,
        description="LinkedIn profile URL, only if present in the provided content",
    )

    @field_validator("linkedin_url")
    @classmethod
    def must_be_linkedin(cls, v: str | None) -> str | None:
        """Discard links without a LinkedIn profile path."""
        if v and "linkedin.com/in/" not in v:
            return None  # drop anything that isn't a real profile URL
        return v


class LeadersExtraction(BaseModel):
    team: list[TeamMember] = Field(
        default_factory=list,
        description="Founders and C-level executives of the company named in the snippets",
    )


class LLMExtraction(BaseModel):
    """What the LLM is asked to produce. Kept separate from the final result
    so the model never has to fill in fields that code computes (status, cost)."""

    overview: str = Field(description="Exactly 2 sentences on what the company does")
    icp: str = Field(description="Who the product is built for (target audience)")
    contacts: list[EmailStr] = Field(
        default_factory=list,
        description="Public emails found in the content (contact@, sales@, support@). Never invent.",
    )
    team: list[TeamMember] = Field(
        default_factory=list,
        description="Leaders/team members explicitly named in the content. Never invent.",
    )
    confidence: float = Field(
        ge=0.0, le=1.0, description="Self-estimated data quality/completeness, 0.0 to 1.0"
    )

    @field_validator("overview")
    @classmethod
    def two_sentences(cls, v: str) -> str:
        """Check the overview length using terminal punctuation."""
        # rough check: 2 sentences = 2 terminal punctuation marks (+/- 1 tolerated)
        count = sum(v.count(c) for c in ".!?")
        if not 1 <= count <= 3:
            raise ValueError("overview must be a concise 2-sentence summary")
        return v.strip()


class Status(StrEnum):
    OK = "ok"  # all good
    PARTIAL = "partial"  # some pages failed or data incomplete
    FAILED = "failed"  # nothing usable


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0


class DomainResult(BaseModel):
    """Final per-domain record written to output.json."""

    domain: str
    status: Status
    data: LLMExtraction | None = None
    pages_visited: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)
