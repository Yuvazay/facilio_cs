"""Data contracts between stages. story.json mirrors SKILL.md step 5."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Tag = Literal[
    "CONTRACT", "MEASURED", "PLANNED", "TARGET", "ESTIMATE", "QUOTED", "DISCUSSION", "UNTAGGED"
]
TAGS = ("CONTRACT", "MEASURED", "PLANNED", "TARGET", "ESTIMATE", "QUOTED", "DISCUSSION", "UNTAGGED")
# Facts that may never feed published copy.
UNUSABLE_TAGS = ("DISCUSSION", "UNTAGGED")


class Fact(BaseModel):
    id: str
    text: str
    section: str = ""
    tag: Tag = "UNTAGGED"
    confidence: float = 0.0
    approved: bool = False

    @property
    def usable(self) -> bool:
        if self.tag in UNUSABLE_TAGS:
            return False
        return not (self.tag == "QUOTED" and not self.approved)


class Conflict(BaseModel):
    a: str
    b: str
    used: str = ""


class Intake(BaseModel):
    source: str
    cache_key: str = ""
    facts: list[Fact]
    conflicts: list[Conflict] = Field(default_factory=list)
    other_customers: list[str] = Field(default_factory=list)

    def by_id(self) -> dict[str, Fact]:
        return {f.id: f for f in self.facts}


class ResearchFact(BaseModel):
    fact: str
    source_url: str
    source_date: str
    query: str = ""


class Research(BaseModel):
    cache_key: str = ""
    facts: list[ResearchFact] = Field(default_factory=list)
    research_missing: bool = False
    providers_tried: list[str] = Field(default_factory=list)


class Stat(BaseModel):
    value: str
    label: str
    tag: str = ""
    refs: list[str] = Field(default_factory=list)


class BeforeAfter(BaseModel):
    row: str
    before: str = ""
    after: str
    tag: str = ""
    before_refs: list[str] = Field(default_factory=list)
    refs: list[str] = Field(default_factory=list)


class Step(BaseModel):
    when: str
    what: str
    refs: list[str] = Field(default_factory=list)


class Agent(BaseModel):
    name: str
    status: Literal["SIGNED", "PLANNED", "LIVE"]
    status_date: str = ""
    before: str = ""
    after: str = ""
    scale: str = ""
    tag: str = ""
    before_refs: list[str] = Field(default_factory=list)
    refs: list[str] = Field(default_factory=list)

    @field_validator("status", mode="before")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper() if isinstance(v, str) else v


class CutItem(BaseModel):
    fact: str
    reason: str


class StoryDraft(BaseModel):
    """What the model writes."""

    headline: str
    subhead: str
    meta_title: str
    meta_description: str
    cta_heading: str = ""
    stat_strip: list[Stat]
    before_after: list[BeforeAfter]
    timeline: list[Step]
    agents: list[Agent] = Field(default_factory=list)
    rollout: str = ""
    closing_line: str = ""
    cut_log: list[CutItem] = Field(default_factory=list)
    conflicts: list[Conflict] = Field(default_factory=list)


class Story(StoryDraft):
    """story.json: the draft plus fields the app fills in."""

    cache_key: str = ""
    customer: str
    region: str = ""
    slug: str
    research: list[ResearchFact] = Field(default_factory=list)
    research_missing: bool = False
    footer_note: str = ""


class CheckReport(BaseModel):
    passed: bool
    failures: list[str] = Field(default_factory=list)
    attempts: int = 1
