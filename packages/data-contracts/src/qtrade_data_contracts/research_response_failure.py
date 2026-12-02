"""Versioned response rejection facts, independently paged from RAW conversion."""

from typing import Annotated, Literal, Self
from uuid import UUID, uuid5

from pydantic import AwareDatetime, Field, model_validator

from .collection import digest
from .research import ResearchV2
from .research_acquisition import ResearchResponseReceipt

ResearchResponseReason = Literal[
    "http_status_rejected",
    "provider_status_rejected",
    "invalid_json",
    "response_incomplete",
    "payload_rejected",
]
ResearchResponseCode = Literal[
    "unauthorized", "rate_limited", "unavailable", "unverified", "timeout"
]
CHECKER = "research-response-validation.v1"


def failure_identity(
    receipt: ResearchResponseReceipt, reason: ResearchResponseReason, code: ResearchResponseCode
) -> UUID:
    return uuid5(receipt.receipt_id, digest({"checker": CHECKER, "reason": reason, "code": code}))


class ResearchResponseFailure(ResearchV2):
    failure_id: UUID
    receipt: ResearchResponseReceipt
    checker_version: Literal["research-response-validation.v1"] = "research-response-validation.v1"
    stage: Literal["response_validation"] = "response_validation"
    reason: ResearchResponseReason
    error_code: ResearchResponseCode
    status: Literal["blocked"] = "blocked"
    normalized_record_count: None = None
    failed_at: AwareDatetime

    @model_validator(mode="after")
    def coherent_failure(self) -> Self:
        if self.failure_id != failure_identity(self.receipt, self.reason, self.error_code):
            raise ValueError("response rejection identity mismatch")
        if self.failed_at < self.receipt.captured_at:
            raise ValueError("rejection predates its response")
        if self.reason == "response_incomplete":
            if self.receipt.complete or self.error_code not in {"timeout", "unavailable"}:
                raise ValueError("incomplete response cannot claim a decoded rejection")
        elif not self.receipt.complete or self.error_code == "timeout":
            raise ValueError("decoded rejection requires a complete response")
        if self.reason == "invalid_json" and self.error_code != "unavailable":
            raise ValueError("invalid JSON cannot claim an authorization denial")
        if self.reason == "payload_rejected" and self.error_code != "unverified":
            raise ValueError("payload rejection requires a structural error")
        return self


class ResearchResponseFailurePage(ResearchV2):
    scope_id: UUID
    request_id: UUID
    failures: Annotated[tuple[ResearchResponseFailure, ...], Field(max_length=100)]
    next_id: UUID | None

    @model_validator(mode="after")
    def scoped_page(self) -> Self:
        keys = [(f.failed_at, str(f.failure_id)) for f in self.failures]
        if keys != sorted(set(keys), reverse=True):
            raise ValueError("response checks must be unique and ordered")
        if len({f.failure_id for f in self.failures}) != len(self.failures):
            raise ValueError("duplicate response check identity")
        if any(
            (f.receipt.scope_id, f.receipt.request_id) != (self.scope_id, self.request_id)
            for f in self.failures
        ):
            raise ValueError("response check page scope/request mismatch")
        if self.next_id is not None and (
            not self.failures or self.next_id != self.failures[-1].failure_id
        ):
            raise ValueError("response check cursor must identify the final record")
        return self
