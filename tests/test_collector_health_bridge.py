"""Collector reachability is explicit disclosure, never cached freshness."""

from types import SimpleNamespace
from uuid import uuid4

from fastapi import FastAPI, Header
from fastapi.testclient import TestClient

from qtrade_api.collector import collector_router
from qtrade_data_core.ports import DataFailure


def make_app(client):
    access = SimpleNamespace(
        user_id=uuid4(), workspace=SimpleNamespace(workspace_id=uuid4())
    )

    class Security:
        def workspace(self, permission, mutate=False):
            def auth(role: str = Header("read")):
                return access

            return auth

    app = FastAPI()
    app.include_router(collector_router(client, Security(), None, None))
    return TestClient(app), access


def url(access):
    return f"/api/v1/workspaces/{access.workspace.workspace_id}/data/collector/health"


def test_health_reachable():
    class Remote:
        def request(self, method, path, **kwargs):
            assert (method, path) == ("GET", "/ready")
            return {}

    client, access = make_app(Remote())
    response = client.get(url(access))
    assert response.status_code == 200
    body = response.json()
    assert body["reachable"] is True and body["code"] is None


def test_health_offline_discloses_unavailable():
    class Remote:
        def request(self, method, path, **kwargs):
            raise DataFailure("unavailable")

    client, access = make_app(Remote())
    body = client.get(url(access)).json()
    assert body["reachable"] is False and body["code"] == "unavailable"


def test_health_unconfigured_is_explicit():
    client, access = make_app(None)
    body = client.get(url(access)).json()
    assert body["reachable"] is False and body["code"] == "unconfigured"