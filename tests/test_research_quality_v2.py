"""Complete partitions are mandatory; sparse data and explicit empty pages are valid."""

from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_research_contracts import statement
from test_research_evidence import NOW
from test_research_interface import ControlledSource, request

from qtrade_data_contracts.research_quality_read import ResearchQualitySummary
from qtrade_data_core.ports import DataFailure
from qtrade_data_core.research import ResearchRawPage, ResearchService
from qtrade_data_core.research_quality import evaluate
from qtrade_data_core.research_quality_read import summarize
from qtrade_data_files.research import FileResearchArchive
from qtrade_data_http.client import StaticScopeAuthorizer


def partial_artifact(tmp_path):
    req = request(scope_id=uuid4(), request_id=uuid4(), instrument_ids=("600519.SH", "601288.SH"))
    auth = StaticScopeAuthorizer({f"{req.actor_id}:{req.scope_id}": "manage"})
    plan = ResearchService(auth, (ControlledSource(),)).preview(req)
    archive = FileResearchArchive(tmp_path)
    raw = archive.capture(
        plan, plan.partitions[0], ResearchRawPage(({"amount": "100"},), None, None), NOW
    )
    record = statement(
        scope_id=req.scope_id, mapping_version=plan.capability.mapping_version, collected_at=NOW
    )
    artifact = archive.standardize(plan, (raw,), (record,), NOW)
    return archive, plan, raw, record, artifact, auth


def test_missing_partition_old_rule_warned_new_rule_blocks_and_keeps_raw(tmp_path):
    archive, plan, raw, _, artifact, _ = partial_artifact(tmp_path)
    old = evaluate(plan, artifact, archive, NOW, rule_version="research-quality.v1")
    current = evaluate(plan, artifact, archive, NOW)
    assert old.status == "warning" and current.status == "blocked"
    assert (
        old.rule_version == "research-quality.v1" and current.rule_version == "research-quality.v2"
    )
    assert "raw_plan_incomplete" in {i.code for i in current.issues}
    assert current.quality_id != old.quality_id
    assert archive.raw(raw) and archive.records(artifact)
    assert summarize(current).issue_count == len(current.issues)


def test_explicit_empty_partition_is_evidence_not_fabricated_records(tmp_path):
    archive, plan, raw, record, partial, _ = partial_artifact(tmp_path)
    empty = archive.capture(plan, plan.partitions[1], ResearchRawPage((), None, None), NOW)
    complete = archive.standardize(plan, (raw, empty), (record,), NOW)
    result = evaluate(plan, complete, archive, NOW)
    assert result.status == "warning" and result.rule_version == "research-quality.v2"
    assert "raw_plan_incomplete" not in {i.code for i in result.issues}
    assert complete.record_count == 1 and archive.raw(empty) == ()
    assert archive.records(partial) == archive.records(complete)
    assert partial.artifact_id != complete.artifact_id


def test_clock_and_record_mapping_errors_are_blocking(tmp_path):
    archive, plan, _, record, artifact, _ = partial_artifact(tmp_path)
    for updated, code in [
        ({"mapping_version": "other-mapping"}, "record_plan_identity"),
        ({"collected_at": NOW + timedelta(seconds=1)}, "record_clock"),
    ]:
        bad = record.model_copy(update=updated)
        result = evaluate(
            plan, artifact, SimpleNamespace(records=lambda _, saved=bad: (saved,)), NOW
        )
        assert code in {i.code for i in result.issues} and result.status == "blocked"
    future = artifact.model_copy(update={"created_at": NOW + timedelta(seconds=1)})
    assert "acquisition_clock" in {i.code for i in evaluate(plan, future, archive, NOW).issues}
    with pytest.raises(DataFailure, match="unsupported"):
        evaluate(plan, artifact, archive, NOW, rule_version="research-quality.future")


def test_quality_summary_preserves_all_occurrences_and_rejects_false_status(tmp_path):
    archive, plan, _, _, artifact, _ = partial_artifact(tmp_path)
    quality = evaluate(plan, artifact, archive, NOW)
    issue = quality.issues[0]
    repeated = quality.model_copy(update={"issues": (issue,) * 1000})
    summary = summarize(repeated)
    assert summary.issue_count == 1000 and len(summary.reasons) == 1
    assert summary.reasons[0].checks == 1000
    overflow = quality.model_copy(
        update={
            "issues": tuple(issue.model_copy(update={"code": f"reason-{i}"}) for i in range(65))
        }
    )
    with pytest.raises(DataFailure, match="unavailable"):
        summarize(overflow)
    for change in ({"issue_count": 999}, {"status": "passed"}, {"schema_version": True}):
        with pytest.raises(ValidationError):
            ResearchQualitySummary.model_validate_json(
                summary.model_copy(update=change).model_dump_json()
            )
