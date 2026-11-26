"""Post-close reconciliation: history is authoritative; conflicts fail closed.

Provisional intraday observations are compared bar-by-bar against the finalized
history fetch. Agreeing observations yield one immutable finalized publication;
conflicting values never publish and keep both sides as evidence. Observation
gaps are disclosed as limitations, not silently treated as complete coverage.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from qtrade_data_contracts.collection import (
    CollectedBar,
    CollectionJobRequest,
    CollectionPeriod,
    CollectionPublication,
    RawPayloadKind,
)
from qtrade_data_core.collection import (
    CollectionArchive,
    CollectionPart,
    CollectionProvider,
    JobRepository,
)
from qtrade_data_core.ports import DataFailure


@dataclass(frozen=True)
class FinalizationReport:
    publication: CollectionPublication | None
    matched: int
    conflicts: tuple[dict[str, object], ...] = ()
    missing: tuple[datetime, ...] = ()
    limitations: tuple[str, ...] = ()
    evidence: dict[str, object] = field(default_factory=dict)


def _bar_values(bar: CollectedBar) -> tuple[Decimal, ...]:
    return (bar.open, bar.high, bar.low, bar.close, bar.volume, bar.value or Decimal(0))


class IntradayFinalizer:
    def __init__(
        self, provider: CollectionProvider, archive: CollectionArchive, repository: JobRepository
    ):
        self.provider, self.archive, self.repository = provider, archive, repository

    def finalize(
        self,
        *,
        scope_id: UUID,
        actor_id: UUID,
        instrument_id: str,
        instrument_name: str,
        source: str,
        granularity: CollectionPeriod,
        mapping_version: str,
        day: date,
        timezone: str,
        sessions: tuple[tuple[time, time], ...],
    ) -> FinalizationReport:
        if not sessions:
            raise DataFailure("unsupported")
        zone = ZoneInfo(timezone)
        start = datetime.combine(day, min(s for s, _ in sessions), zone)
        end = datetime.combine(day, max(e for _, e in sessions), zone)
        request = CollectionJobRequest(
            schema_version=1,
            scope_id=scope_id,
            actor_id=actor_id,
            request_id=uuid4(),
            correlation_id=uuid4(),
            source=source,
            dataset_kind="bars",
            instrument_ids=(instrument_id,),
            granularity=granularity,
            start=start,
            end=end,
            mode="all",
            stage="finalized",
        )
        part = CollectionPart(
            uuid4(),
            request.request_id,
            request,
            instrument_id,
            None,
            start,
            end,
            mapping_version,
            instrument_name,
        )
        def capture(kind: RawPayloadKind, payload: object) -> None:
            self.archive.capture_raw(part, kind, payload)

        result = self.provider.fetch(part, capture=capture)
        finalized = {
            bar.timestamp: bar for bar in result.records if isinstance(bar, CollectedBar)
        }
        if not finalized:
            raise DataFailure("unavailable")
        provisional: dict[datetime, CollectedBar] = {}
        prototype = CollectionPart(
            part.part_id,
            part.job_id,
            request.model_copy(update={"stage": "provisional", "mode": "missing"}),
            instrument_id,
            None,
            start,
            end,
            mapping_version,
            instrument_name,
        )
        for occupied in self.repository.coverage(prototype):
            if occupied.state != "completed" or occupied.instrument_id != instrument_id:
                continue
            publication = self.archive.recover(occupied)
            if publication is None or publication.stage != "provisional":
                continue
            for record in self.archive.records(publication):
                if isinstance(record, CollectedBar) and start <= record.timestamp < end:
                    provisional[record.timestamp] = record
        conflicts: list[dict[str, object]] = []
        for timestamp, observed in sorted(provisional.items()):
            authoritative = finalized.get(timestamp)
            if authoritative is None:
                conflicts.append(
                    {
                        "timestamp": timestamp.isoformat(),
                        "kind": "extra_observation",
                        "observed": [str(v) for v in _bar_values(observed)],
                    }
                )
            elif _bar_values(observed) != _bar_values(authoritative):
                conflicts.append(
                    {
                        "timestamp": timestamp.isoformat(),
                        "kind": "value_mismatch",
                        "observed": [str(v) for v in _bar_values(observed)],
                        "authoritative": [str(v) for v in _bar_values(authoritative)],
                    }
                )
        missing = tuple(sorted(set(finalized) - set(provisional)))
        if conflicts:
            # Both sides stay as evidence: raw history was captured before
            # normalization; provisional batches remain in the archive.
            return FinalizationReport(
                publication=None,
                matched=len(provisional) - len(conflicts),
                conflicts=tuple(conflicts),
                missing=missing,
                evidence={"conflict_count": len(conflicts)},
            )
        limitations = (
            (f"盘中观察缺口 {len(missing)} 根，定稿以历史接口为准",) if missing else ()
        )
        publication = self.archive.publish(part, result)
        # Register the finalized part so it enters the delivery inventory and
        # the ordinary idempotent import chain; files alone are not deliverable.
        self.repository.submit(
            part.job_id, request, (part,), (), {instrument_id: instrument_name}
        )
        self.repository.complete_unleased(part, publication)
        return FinalizationReport(
            publication=publication,
            matched=len(provisional),
            missing=missing,
            limitations=limitations,
            evidence={
                "finalized_bars": len(finalized),
                "provisional_bars": len(provisional),
            },
        )