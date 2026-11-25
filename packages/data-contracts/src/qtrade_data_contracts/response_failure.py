"""Additive v2 response checks; v1 normalization rejection wire stays unchanged."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from .models import Text
from .processing_failure import CollectionProcessingFailure

ResponseFailureCode = Literal["unauthorized", "rate_limited", "unavailable", "unverified"]
ResponseFailureReason = Literal["http_status_rejected", "provider_status_rejected", "invalid_json"]


class CollectionResponseFailure(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    schema_version: Literal[2]
    failure_id: UUID
    scope_id: UUID
    part_id: UUID
    job_id: UUID
    attempt: Annotated[int, Field(ge=1)]
    checker_version: Literal["collection-response-validation.v1"]
    mapping_version: Text
    stage: Literal["response_validation"]
    reason: ResponseFailureReason
    error_code: ResponseFailureCode
    status: Literal["blocked"]
    normalized_record_count: None = None
    raw_capture_ids: Annotated[tuple[UUID, ...], Field(min_length=1, max_length=4096)]
    failed_at: AwareDatetime

    @field_validator("schema_version", mode="before")
    @classmethod
    def version(cls, value: object) -> object:
        if type(value) is not int or value != 2:
            raise ValueError("unsupported response check schema")
        return value

    @model_validator(mode="after")
    def valid_rejection(self) -> Self:
        if len(set(self.raw_capture_ids)) != len(self.raw_capture_ids):
            raise ValueError("duplicate response receipt reference")
        if self.reason == "invalid_json" and self.error_code != "unavailable":
            raise ValueError("JSON rejection cannot claim authorization or quota denial")
        return self


ProcessingFailure = CollectionProcessingFailure | CollectionResponseFailure
