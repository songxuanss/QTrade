"""Intraday bridge proxies collector disclosure under workspace scope."""

from types import SimpleNamespace
from uuid import uuid4

from fastapi import FastAPI, Header
from fastapi.testclient import TestClient

from qtrade_api.collector import collector_router


def make_app(remote):
    access = SimpleNamespace(
        user_id=uuid4(), workspace=SimpleNamespace(workspace_id=uuid4())
    )

    class Security:
        def workspace(self, permission, mutate=False):
            def auth(role: str = Header("read")):
                return access

            return auth

    app = FastAPI()
    app.include_router(collector_router(remote, Security(), None, None))
    return TestClient(app), access


def test_intraday_bridges_proxy_scoped():
    calls = []

    class Remote:
        def request(self, method, path, **kwargs):
            calls.append((method, path))
            return []

    client, access = make_app(Remote())
    base = f"/api/v1/workspaces/{access.workspace.workspace_id}/data/collector"
    assert client.get(f"{base}/intraday/freshness").json() == []
    assert client.get(f"{base}/intraday/finalizations").json() == []
    assert calls == [
        ("GET", "/v1/intraday/freshness"),
        ("GET", "/v1/intraday/finalizations"),
    ]