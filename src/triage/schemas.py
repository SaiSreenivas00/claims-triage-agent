"""Data models for claims and triage decisions.

Every value the LLM produces is validated against these models, so a
malformed or incomplete answer is caught before it can be used.
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ClaimExtract(BaseModel):
    """Structured fields pulled out of a claim document."""

    claim_id: str
    policy_id: str
    claimant_name: str
    claim_type: Literal["home", "motor", "travel", "other"]
    incident_date: date
    report_date: date
    amount_claimed: float = Field(ge=0)
    description: str

    @model_validator(mode="after")
    def report_not_before_incident(self) -> ClaimExtract:
        if self.report_date < self.incident_date:
            raise ValueError("report_date cannot be earlier than incident_date")
        return self


class Route(str, Enum):
    FAST_TRACK = "FAST_TRACK"
    STANDARD_REVIEW = "STANDARD_REVIEW"
    REFER_TO_INVESTIGATOR = "REFER_TO_INVESTIGATOR"
    NOT_COVERED = "NOT_COVERED"


class TriageDecision(BaseModel):
    """The agent's recommendation. A human makes the final call on anything
    other than a fast-track claim."""

    claim_id: str
    route: Route
    covered: bool | None = None
    estimated_payout: float | None = None
    risk_flags: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(min_length=1)
    summary: str
    needs_human_review: bool = True
    guardrail_overrides: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def human_review_unless_fast_track(self) -> TriageDecision:
        if self.route != Route.FAST_TRACK:
            self.needs_human_review = True
        return self
