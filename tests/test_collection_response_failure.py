"""Acquisition rejection keeps HTTP evidence, never standard rows or publication."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from pydantic import TypeAdapter, ValidationError
from test_independent_collection import part, request

from qtrade_data_contracts.collection import FactorDefinition
from qtrade_data_contracts.response_failure import CollectionResponseFailure, ProcessingFailure
from qtrade_data_core.collection import CollectionService
from qtrade_data_core.ports import DataFailure
from qtrade_data_files.archive import FileCollectionArchive
from qtrade_data_http.client import StaticScopeAuthorizer
from qtrade_data_mairui.collection import MaiRuiCollection


def run(tmp_path, status=200, body=b"invalid-json-private", *, factors=False, fail_save=False):
    task = (
        part(
            request(
                source="mairui.factor.history",
                dataset_kind="factors",
                granularity="1d",
                fields=("pe_ttm",),
            )
        )
        if factors
        else part()
    )
    calls = []

    def respond(req):
        calls.append(req.url.path)
        if "tcalendar" in req.url.path:
            return httpx.Response(200, json=["20250901"])
        return httpx.Response(status, content=body)

    provider = MaiRuiCollection(
        "fixture-only",
        pro=True,
        cache=tmp_path / "cache",
        client=httpx.Client(transport=httpx.MockTransport(respond)),
    )
    provider.factors = lambda: (
        FactorDefinition(
            factor_id="pe_ttm",
            name="PE",
            category="valuation",
            unit="unknown",
            description="fixture",
            calc_version="unknown",
            update_frequency="unknown",
            available=True,
        ),
    )
    definition = next(d for d in provider.datasets() if d.source == task.request.source)
    task = replace(task, mapping_version=definition.mapping_version, attempt=1, lease_token=uuid4())
    archive = FileCollectionArchive(tmp_path / "archive")
    if fail_save:
        archive.record_processing_failure = lambda *args: (_ for _ in ()).throw(
            DataFailure("unavailable")
        )
    failed, complete = [], []
    repo = SimpleNamespace(
        claim=lambda now: task,
        fail=lambda *args: failed.append(args),
        complete=lambda *args: complete.append(args),
    )
    auth = StaticScopeAuthorizer({f"{task.request.actor_id}:{task.request.scope_id}": "manage"})
    CollectionService(auth, repo, archive, (provider,)).run_once()
    return task, archive, failed, complete, calls


@pytest.mark.parametrize("factors", [False, True])
@pytest.mark.parametrize(
    "status,body,code,reason",
    [
        (401, b"private-denial", "unauthorized", "http_status_rejected"),
        (429, b"private-limit", "rate_limited", "http_status_rejected"),
        (200, b"private-invalid-json", "unavailable", "invalid_json"),
        (
            200,
            b'{"code":403,"message":"private-vendor-text"}',
            "unauthorized",
            "provider_status_rejected",
        ),
        (200, b'{"code":false}', "unavailable", "provider_status_rejected"),
        (200, b'{"code":[]}', "unavailable", "provider_status_rejected"),
    ],
)
def test_archived_rejections_have_versioned_checks_and_original_retry_policy(
    tmp_path, factors, status, body, code, reason
):
    task, archive, failed, complete, calls = run(tmp_path, status, body, factors=factors)
    assert failed[0][1] == code and not complete
    assert (failed[0][2] is not None) == (code in {"rate_limited", "unavailable"})
    (check,) = archive.processing_failures(task)
    assert isinstance(check, CollectionResponseFailure)
    assert check.reason == reason and check.stage == "response_validation"
    assert check.normalized_record_count is None and check.error_code == code
    assert (
        "private-" not in check.model_dump_json() and "fixture-only" not in check.model_dump_json()
    )
    assert archive.recover(task) is None and not archive.qualities(task)
    assert not archive.normalization_inputs(task)
    directory = archive.root / str(task.request.scope_id) / str(task.part_id)
    assert not (directory / "manifest.json").exists()
    saved = next(directory.glob("processing-failure-*.json")).read_bytes()
    archive.record_processing_failure(
        task, check.model_copy(update={"failed_at": datetime.now(UTC) + timedelta(days=1)})
    )
    assert next(directory.glob("processing-failure-*.json")).read_bytes() == saved
    assert FileCollectionArchive(archive.root).processing_failures(task) == (check,)


def test_failed_check_write_keeps_raw_response_and_does_not_report_saved_rejection(tmp_path):
    task, archive, failed, complete, _ = run(tmp_path, 401, b"private-denial", fail_save=True)
    assert failed[0][1] == "unavailable" and failed[0][2] is not None and not complete
    assert archive.processing_failures(task) == () and archive.recover(task) is None
    assert list(
        (archive.root / str(task.request.scope_id) / str(task.part_id) / "source-captures").glob(
            "payload-*.json"
        )
    )


def test_response_check_refuses_wrong_attempt_missing_or_tampered_http(tmp_path):
    task, archive, _, _, _ = run(tmp_path)
    (check,) = archive.processing_failures(task)
    for invalid in (replace(task, lease_token=uuid4()), replace(task, attempt=2)):
        with pytest.raises(DataFailure):
            archive.record_processing_failure(invalid, check)
    directory = archive.root / str(task.request.scope_id) / str(task.part_id) / "source-captures"
    receipt = json.loads((directory / f"receipt-{check.raw_capture_ids[-1]}.json").read_bytes())
    body = directory / f"payload-{receipt['content_sha256']}.json"
    body.write_bytes(b"tampered")
    with pytest.raises(DataFailure):
        archive.record_processing_failure(task, check)


@pytest.mark.parametrize(
    "change",
    [
        {"schema_version": True},
        {"schema_version": 1},
        {"normalized_record_count": 0},
        {"message": "private"},
        {"raw_capture_ids": []},
        {"reason": "arbitrary supplier text"},
        {"status": "passed"},
    ],
)
def test_public_response_check_is_strict_and_union_keeps_v1_boundary(tmp_path, change):
    task, archive, *_ = run(tmp_path)
    (check,) = archive.processing_failures(task)
    assert TypeAdapter(ProcessingFailure).validate_json(check.model_dump_json()) == check
    with pytest.raises(ValidationError):
        CollectionResponseFailure.model_validate_json(
            json.dumps(check.model_dump(mode="json") | change)
        )


def test_unscoped_metadata_rejection_keeps_original_error_without_fabricated_receipt(tmp_path):
    task = part(
        request(
            source="mairui.factor.history",
            dataset_kind="factors",
            granularity="1d",
            fields=("pe_ttm",),
        )
    )
    provider = MaiRuiCollection(
        "fixture-only",
        pro=True,
        cache=tmp_path / "cache",
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(401, content=b"private-denial")
            )
        ),
    )
    task = replace(task, mapping_version="mairui.factor-history.v1", attempt=1, lease_token=uuid4())
    archive = FileCollectionArchive(tmp_path / "archive")
    failed = []
    repo = SimpleNamespace(
        claim=lambda now: task,
        fail=lambda *args: failed.append(args),
        complete=lambda *args: pytest.fail("metadata rejection published"),
    )
    auth = StaticScopeAuthorizer({f"{task.request.actor_id}:{task.request.scope_id}": "manage"})
    CollectionService(auth, repo, archive, (provider,)).run_once()
    assert failed[0][1] == "unauthorized" and failed[0][2] is None
    assert archive.processing_failures(task) == () and archive.recover(task) is None


def test_response_receipt_identity_cannot_be_relabelled_with_unchanged_body(tmp_path):
    task, archive, *_ = run(tmp_path)
    (check,) = archive.processing_failures(task)
    directory = archive.root / str(task.request.scope_id) / str(task.part_id) / "source-captures"
    original = check.raw_capture_ids[0]
    body = json.loads((directory / f"receipt-{original}.json").read_bytes())
    forged = uuid4()
    body["capture_id"] = str(forged)
    (directory / f"receipt-{forged}.json").write_text(json.dumps(body))
    changed = check.model_copy(update={"failure_id": uuid4(), "raw_capture_ids": (forged,)})
    with pytest.raises(DataFailure):
        archive.record_processing_failure(task, changed)
