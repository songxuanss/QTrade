"""Private rejection evidence stays scoped, typed, immutable and nonpublishing."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_research_evidence import NOW, evidence

from qtrade_data_contracts.research_response_failure import (
    ResearchResponseFailure,
    ResearchResponseFailurePage,
    failure_identity,
)
from qtrade_data_core.ports import DataFailure
from qtrade_data_core.research_acquisition import (
    ResearchAcquisitionEvidence,
    ResearchSourceResponse,
)
from qtrade_data_core.research_jobs import ResearchJobsService
from qtrade_data_core.response_failure import ResponseRejected
from qtrade_data_http.client import StaticScopeAuthorizer


def rejection(archive, plan, *, complete=True, reason="invalid_json", code="unavailable"):
    receipt = archive.capture_response(
        plan,
        plan.partitions[0],
        None,
        uuid4(),
        0,
        ResearchSourceResponse("research.data", 200, b"private fixture", complete),
        NOW,
    )
    return ResearchResponseFailure(
        failure_id=failure_identity(receipt, reason, code),
        receipt=receipt,
        reason=reason,
        error_code=code,
        failed_at=NOW,
    )


@pytest.mark.parametrize(
    "extra",
    [
        {"body": "secret"},
        {"url": "secret"},
        {"normalized_record_count": 0},
        {"schema_version": True},
        {"schema_version": 3},
        {"reason": "vendor message"},
        {"failed_at": "2020-01-01T00:00:00Z"},
    ],
)
def test_strict_safe_rejection(tmp_path, extra):
    archive, plan, *_ = evidence(tmp_path)
    check = rejection(archive, plan)
    with pytest.raises(ValidationError):
        ResearchResponseFailure.model_validate_json(
            json.dumps(check.model_dump(mode="json") | extra)
        )
    assert "private fixture" not in check.model_dump_json()


def test_failure_receipt_and_page_binding(tmp_path):
    archive, plan, *_ = evidence(tmp_path)
    check = rejection(archive, plan)
    for changed in (
        {"failure_id": uuid4()},
        {"receipt": check.receipt.model_copy(update={"complete": False})},
    ):
        with pytest.raises(ValidationError):
            ResearchResponseFailure.model_validate_json(
                check.model_copy(update=changed).model_dump_json()
            )
    for change in ({"scope_id": uuid4()}, {"next_id": uuid4()}, {"failures": (check, check)}):
        with pytest.raises(ValidationError):
            ResearchResponseFailurePage(
                **(
                    {
                        "scope_id": check.receipt.scope_id,
                        "request_id": check.receipt.request_id,
                        "failures": (check,),
                        "next_id": None,
                    }
                    | change
                )
            )


@pytest.mark.parametrize(
    "reason,code,complete",
    [
        ("response_incomplete", "unauthorized", False),
        ("response_incomplete", "timeout", True),
        ("invalid_json", "unauthorized", True),
        ("invalid_json", "unavailable", False),
    ],
)
def test_partial_response_cannot_claim_decoded_rejection(tmp_path, reason, code, complete):
    archive, plan, *_ = evidence(tmp_path)
    with pytest.raises(ValidationError):
        rejection(archive, plan, complete=complete, reason=reason, code=code)


def test_only_last_response_rejected_and_store_failure_preserves_raw(tmp_path):
    archive, plan, *_ = evidence(tmp_path)
    receipts, checks = [], []
    store = SimpleNamespace(
        append=lambda p, r: receipts.append(r), append_failure=lambda p, f: checks.append(f)
    )

    class Provider:
        def fetch_with_capture(self, request, partition, cursor, sink):
            self.sink = sink
            sink(ResearchSourceResponse("research.data", 200, b"[]", True))
            sink(ResearchSourceResponse("research.data", 403, b"private denial", True))
            raise ResponseRejected("unauthorized", "http_status_rejected")

    provider = Provider()

    def save_check(plan, check):
        with pytest.raises(DataFailure, match="conflict"):
            provider.sink(ResearchSourceResponse("research.data", 200, b"[]", True))
        checks.append(check)

    store.append_failure = save_check

    with pytest.raises(DataFailure, match="unauthorized"):
        ResearchAcquisitionEvidence(archive, store).fetch(
            plan, provider, plan.partitions[0], None, lambda: NOW
        )
    assert len(receipts) == 2 and len(checks) == 1
    assert checks[0].receipt == receipts[-1] and checks[0].error_code == "unauthorized"

    def broken(*args):
        raise OSError("private storage details")

    store.append_failure = broken
    with pytest.raises(DataFailure, match="unavailable"):
        ResearchAcquisitionEvidence(archive, store).fetch(
            plan, Provider(), plan.partitions[0], None, lambda: NOW
        )
    assert archive.response_body(receipts[-1]) == b"private denial"


def test_denied_reader_cannot_reach_failure_storage():
    def forbidden(*args):
        raise AssertionError("denied request reached storage")

    service = ResearchJobsService(
        StaticScopeAuthorizer({}),
        None,
        SimpleNamespace(job=forbidden, plan=forbidden),
        responses=SimpleNamespace(failures=forbidden),
    )
    with pytest.raises(DataFailure, match="forbidden"):
        service.response_failures(uuid4(), uuid4(), uuid4())
