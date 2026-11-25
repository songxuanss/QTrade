"""Complete frozen RAW partition/page chains shared by release and replay."""

from qtrade_data_contracts.research_archive import ResearchRawManifest
from qtrade_data_contracts.research_transport import ResearchPlan
from qtrade_data_core.ports import DataFailure


def ordered_inputs(
    plan: ResearchPlan, inputs: tuple[ResearchRawManifest, ...]
) -> tuple[ResearchRawManifest, ...]:
    """Require every frozen partition and one complete, connected cursor chain.

    Sorting by batch UUID is not page order. Never fill missing pages from the
    network, nor choose arbitrarily among conflicting versions of one cursor.
    """
    groups: dict[tuple[str, object, object], list[ResearchRawManifest]] = {}
    for raw in inputs:
        if (raw.scope_id, raw.request_id, raw.plan_sha256, raw.source, raw.kind) != (
            plan.request.scope_id,
            plan.request.request_id,
            plan.plan_sha256,
            plan.capability.source,
            plan.capability.kind,
        ):
            raise DataFailure("unverified")
        groups.setdefault((raw.instrument_id, raw.start, raw.end), []).append(raw)
    expected = [(p.instrument_id, p.start, p.end) for p in plan.partitions]
    if len(set(expected)) != len(expected) or set(groups) != set(expected):
        raise DataFailure("unverified")
    result: list[ResearchRawManifest] = []
    for key in expected:
        pages = groups[key]
        by_cursor = {b.cursor: b for b in pages}
        if len(by_cursor) != len(pages):
            raise DataFailure("unverified")
        cursor = None
        seen: set[str | None] = set()
        while True:
            if cursor in seen or cursor not in by_cursor:
                raise DataFailure("unverified")
            seen.add(cursor)
            raw = by_cursor[cursor]
            result.append(raw)
            cursor = raw.next_cursor
            if cursor is None:
                if len(seen) != len(pages):
                    raise DataFailure("unverified")
                break
    return tuple(result)
