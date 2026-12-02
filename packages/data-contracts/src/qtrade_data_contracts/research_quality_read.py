"""Bounded historical quality summaries; aggregate reasons without losing counts."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from .models import Digest, Text
from .research import ResearchV2


class ResearchQualityReason(ResearchV2):
    code: Text
    severity: Literal["block", "warning"]
    reason: Text
    checks: Annotated[int, Field(ge=1)]


class ResearchQualitySummary(ResearchV2):
    quality_id: UUID
    artifact_id: UUID
    rule_version: Text
    records_sha256: Digest
    checked_at: AwareDatetime
    status: Literal["passed", "warning", "blocked"]
    issue_count: Annotated[int, Field(ge=0)]
    reasons: Annotated[tuple[ResearchQualityReason, ...], Field(max_length=64)]

    @model_validator(mode="after")
    def coherent_summary(self) -> Self:
        if self.issue_count != sum(r.checks for r in self.reasons):
            raise ValueError("quality reason counts disagree")
        keys = [(r.code, r.severity, r.reason) for r in self.reasons]
        if keys != sorted(set(keys)):
            raise ValueError("quality reasons must be unique and ordered")
        status = (
            "blocked"
            if any(r.severity == "block" for r in self.reasons)
            else ("warning" if self.reasons else "passed")
        )
        if self.status != status:
            raise ValueError("quality summary status disagrees")
        return self


class ResearchQualityPage(ResearchV2):
    scope_id: UUID
    request_id: UUID
    checks: Annotated[tuple[ResearchQualitySummary, ...], Field(max_length=100)]
    next_id: UUID | None

    @model_validator(mode="after")
    def coherent_page(self) -> Self:
        keys = [(q.checked_at, str(q.quality_id)) for q in self.checks]
        if keys != sorted(set(keys), reverse=True) or len(
            {q.quality_id for q in self.checks}
        ) != len(self.checks):
            raise ValueError("quality checks must be unique and ordered")
        if self.next_id is not None and (
            not self.checks or self.next_id != self.checks[-1].quality_id
        ):
            raise ValueError("quality cursor must identify the final check")
        return self
