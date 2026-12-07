"""Intraday freshness: per-granularity thresholds on completed-bar time.

Parallel to daily freshness; never masquerades as daily evidence. Episodes
mirror the daily notice identity pattern so consumers get stable
opened/recovered events.
"""

from datetime import UTC
from typing import Annotated, Literal, Self
from uuid import UUID, uuid5

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .collection import check_instrument, digest
from .models import DataContract, Text

IntradayPeriod = Literal["1m", "5m", "15m", "30m", "1h"]


class IntradayFreshnessKey(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    scope_id: UUID
    source: Text
    instrument_id: Text
    granularity: IntradayPeriod
    mapping_version: Text

    @model_validator(mode="after")
    def valid_key(self) -> Self:
        check_instrument(self.instrument_id)
        return self


class IntradayFreshnessSnapshot(DataContract):
    key: IntradayFreshnessKey
    # End time of the last completed bar, not the maximum raw label.
    last_completed_bar: AwareDatetime | None
    threshold_seconds: Annotated[int, Field(ge=60, le=86400)]
    lag_seconds: Annotated[int, Field(ge=0, le=3600)]
    # "closed" means the market is closed and the archived bars already cover
    # the latest session close: it requires an over-threshold age like "late",
    # but it is a healthy terminal state for the day, not an incident.
    status: Literal["current", "late", "closed", "unknown"]
    checked_at: AwareDatetime
    basis: Text

    @model_validator(mode="after")
    def consistent_snapshot(self) -> Self:
        if self.scope_id != self.key.scope_id or not self.basis:
            raise ValueError("intraday freshness scope or basis mismatch")
        if self.status == "unknown":
            if self.last_completed_bar is not None:
                raise ValueError("unknown freshness cannot carry a completed bar")
            return self
        if self.last_completed_bar is None or self.last_completed_bar > self.checked_at:
            raise ValueError("completed bar evidence required and cannot be future")
        age = (self.checked_at - self.last_completed_bar).total_seconds()
        if (self.status == "current") != (age <= self.threshold_seconds):
            raise ValueError("intraday freshness status disagrees with bar age")
        return self


class IntradayFreshnessNotice(DataContract):
    actor_id: UUID
    notice_id: UUID
    episode_id: UUID
    kind: Literal["opened", "recovered"]
    opened_at: AwareDatetime
    occurred_at: AwareDatetime
    snapshot: IntradayFreshnessSnapshot

    @model_validator(mode="after")
    def consistent_transition(self) -> Self:
        key_hash = digest(self.snapshot.key.model_dump(mode="json"))
        episode = uuid5(
            self.scope_id,
            f"intraday-freshness-episode:{key_hash}:{self.opened_at.astimezone(UTC).isoformat()}",
        )
        if (
            self.scope_id != self.snapshot.scope_id
            or self.occurred_at != self.snapshot.checked_at
            or self.opened_at > self.occurred_at
            or self.episode_id != episode
            or self.notice_id != uuid5(episode, self.kind)
        ):
            raise ValueError("intraday notice identity or clock mismatch")
        if self.kind == "opened":
            if self.opened_at != self.occurred_at or self.snapshot.status != "late":
                raise ValueError("intraday incident requires a late observation")
        elif self.opened_at >= self.occurred_at or self.snapshot.status not in {
            "current",
            "closed",
        }:
            # Recovery also covers the market closing with the day's final bar
            # archived: the incident is over even though no new bar can arrive.
            raise ValueError("intraday recovery requires later current data")
        return self


class IntradayFreshnessNoticeLease(DataContract):
    consumer_id: Text
    token: UUID
    expires_at: AwareDatetime
    notice: IntradayFreshnessNotice