"""Controlled route/wire compatibility; database linkage is tested separately."""

import json
from uuid import uuid4

from fastapi.testclient import TestClient
from test_collection_response_failure import run
from test_processing_failure_contract import failure

from qtrade_data_core.ports import DataFailure


def test_new_response_endpoint_does_not_change_old_normalization_wire(tmp_path, monkeypatch):
    task, archive, *_ = run(tmp_path / "capture")
    (response_check,) = archive.processing_failures(task)
    old = failure().model_copy(
        update={"scope_id": task.request.scope_id, "part_id": task.part_id, "job_id": task.job_id}
    )
    token = "fixture-token-" + "x" * 32
    monkeypatch.setenv("COLLECTOR_SERVICE_TOKEN", token)
    monkeypatch.setenv("DATA_COLLECTION_DATABASE_URL", "postgresql://unused/unused")
    monkeypatch.setenv("COLLECTOR_ARCHIVE_ROOT", str(tmp_path / "http"))
    monkeypatch.setenv(
        "COLLECTOR_SCOPE_GRANTS_JSON",
        json.dumps({f"{task.request.actor_id}:{task.request.scope_id}": "read"}),
    )
    monkeypatch.delenv("COLLECTOR_AUTHORIZER_URL", raising=False)
    monkeypatch.delenv("MAIRUI_LICENCE", raising=False)
    from qtrade_collector.main import create_app

    app = create_app()
    service = app.state.collection_service

    def records(actor, scope, job, part):
        service.auth.require(actor, scope, "read")
        if (job, part) != (task.job_id, task.part_id):
            raise DataFailure("not_found")
        return old, response_check

    monkeypatch.setattr(service, "processing_failures", records)
    client = TestClient(app)
    headers = {
        "Authorization": "Bearer " + token,
        "X-Data-Actor": str(task.request.actor_id),
        "X-Data-Scope": str(task.request.scope_id),
    }
    path = f"/jobs/{task.job_id}/parts/{task.part_id}/"
    assert client.get("/v1" + path + "processing-failures", headers=headers).json() == [
        old.model_dump(mode="json")
    ]
    endpoint = "/v2" + path + "response-failures"
    result = client.get(endpoint, headers=headers)
    assert result.status_code == 200 and result.json() == [response_check.model_dump(mode="json")]
    assert result.headers["cache-control"] == "no-store"
    assert "body_base64" not in result.text and "lease_token" not in result.text
    assert client.get(endpoint).status_code == 401
    assert client.get(endpoint, headers=headers | {"X-Data-Scope": str(uuid4())}).status_code == 403
    assert (
        client.get(
            f"/v2/jobs/{uuid4()}/parts/{task.part_id}/response-failures", headers=headers
        ).status_code
        == 404
    )
