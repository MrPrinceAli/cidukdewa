"""Typed contracts for API requests and AI structured output (PRD section 7.5)."""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator


class Category(str, Enum):
    ONLINE_GAMBLING = "ONLINE_GAMBLING"
    ILLEGAL_FINANCIAL_SERVICE_SUSPECTED = "ILLEGAL_FINANCIAL_SERVICE_SUSPECTED"
    PHISHING = "PHISHING"
    DIGITAL_SCAM = "DIGITAL_SCAM"
    ILLEGAL_INVESTMENT = "ILLEGAL_INVESTMENT"
    JOB_SCAM = "JOB_SCAM"
    ILLEGAL_DRUGS = "ILLEGAL_DRUGS"
    OTHER_SUSPICIOUS_ACTIVITY = "OTHER_SUSPICIOUS_ACTIVITY"
    BENIGN = "BENIGN"
    UNKNOWN = "UNKNOWN"


class TriageLabel(str, Enum):
    SUSPECTED = "SUSPECTED"
    WEAK = "WEAK"
    NEEDS_MORE_EVIDENCE = "NEEDS_MORE_EVIDENCE"
    LIKELY_BENIGN = "LIKELY_BENIGN"
    UNKNOWN = "UNKNOWN"


class RecommendedAction(str, Enum):
    REVIEW = "REVIEW"
    NEEDS_MORE_EVIDENCE = "NEEDS_MORE_EVIDENCE"
    ARCHIVE = "ARCHIVE"


class ObservedFact(BaseModel):
    claim: str
    evidence_ids: list[str] = Field(default_factory=list)
    quote_or_observation: str = ""


class Inference(BaseModel):
    statement: str
    basis_evidence_ids: list[str] = Field(default_factory=list)


class ContradictoryEvidence(BaseModel):
    description: str
    evidence_ids: list[str] = Field(default_factory=list)


class MissingInformation(BaseModel):
    description: str


class AIAnalysis(BaseModel):
    """Structured output every AI agent must validate against."""

    category: Category = Category.UNKNOWN
    triage_label: TriageLabel = TriageLabel.UNKNOWN
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    observed_facts: list[ObservedFact] = Field(default_factory=list)
    inferences: list[Inference] = Field(default_factory=list)
    contradictory_evidence: list[ContradictoryEvidence] = Field(default_factory=list)
    missing_information: list[MissingInformation] = Field(default_factory=list)
    benign_explanations_to_check: list[str] = Field(default_factory=list)
    recommended_human_action: RecommendedAction = RecommendedAction.REVIEW
    recommended_reporting_channel: str = "ADUAN_KONTEN"
    not_a_legal_determination: bool = True

    @field_validator("not_a_legal_determination")
    @classmethod
    def _force_disclaimer(cls, value: bool) -> bool:
        # The disclaimer is non-negotiable regardless of model output.
        return True


# --- API request contracts -------------------------------------------------


class CandidateCreate(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    source_id: str | None = None
    note: str | None = Field(default=None, max_length=2000)


class ImportRequest(BaseModel):
    source_id: str | None = None
    urls: list[str] = Field(default_factory=list)
    csv_text: str | None = None


class ReviewRequest(BaseModel):
    decision: str = Field(pattern="^(APPROVE|REJECT|NEEDS_MORE_EVIDENCE)$")
    reason: str = Field(min_length=3, max_length=4000)


class RecordResultRequest(BaseModel):
    organizer_status: str = Field(
        pattern="^(NOT_SUBMITTED|PENDING|VALID|REJECTED|DUPLICATE|DISQUALIFIED)$"
    )
    organizer_reference: str | None = Field(default=None, max_length=500)
    organizer_reason: str | None = Field(default=None, max_length=2000)
    submitted: bool = True


class VerifyDecisionRequest(BaseModel):
    verdict: str = Field(pattern="^(illegal|not_illegal|unsure)$")
    reason: str = Field(min_length=3, max_length=4000)
    category: str | None = Field(default=None, max_length=64)
    prepare: bool = False
