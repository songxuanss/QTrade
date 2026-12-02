"""One bounded, lossless reason projection for historical quality decisions."""

from collections import Counter

from qtrade_data_contracts.research_publication import ResearchQualityResult
from qtrade_data_contracts.research_quality_read import (
    ResearchQualityReason,
    ResearchQualitySummary,
)
from qtrade_data_core.ports import DataFailure


def summarize(result: ResearchQualityResult) -> ResearchQualitySummary:
    counts = Counter((i.code, i.severity, i.reason) for i in result.issues)
    if len(counts) > 64:
        # No hidden tail or arbitrary first-N record list: every reason and
        # occurrence is represented, or this projection explicitly refuses.
        raise DataFailure("unavailable")
    return ResearchQualitySummary(
        quality_id=result.quality_id,
        artifact_id=result.artifact_id,
        rule_version=result.rule_version,
        records_sha256=result.records_sha256,
        checked_at=result.checked_at,
        status=result.status,
        issue_count=len(result.issues),
        reasons=tuple(
            ResearchQualityReason(code=c, severity=s, reason=r, checks=n)
            for (c, s, r), n in sorted(counts.items())
        ),
    )
