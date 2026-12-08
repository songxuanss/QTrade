"""Measure the sweep shared-context optimization against the repeated-create path.

Runs against the real deployed strategy version and dataset; the engine and
manifest adapters are stubbed so only service/database work is timed.
"""

import os
import time
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

from qtrade_application.artifacts import ManifestService
from qtrade_application.backtesting import BacktestService, BacktestSubmission
from qtrade_application.strategies import StrategyService
from qtrade_domain.authorization import Role, Workspace, WorkspaceAccess
from qtrade_object_store.s3 import S3ObjectStore
from qtrade_postgres.backtesting import PostgresBacktestRunStore
from qtrade_postgres.datasets import PostgresDatasetRepository
from qtrade_postgres.strategies import PostgresStrategyStore

STRATEGY_ID = UUID("15c2f2c3-1386-444a-9669-1222b46c6d0d")
DATASET_ID = UUID("7f7f2f9c-0a80-5dd2-a399-068662f0eb2c")
WORKSPACE_ID = UUID("aee93c44-c6e5-448d-8371-827e4ad1b2e4")
ACTOR_ID = UUID("19211d07-686d-4b97-8d3b-1041dc810603")


class Engine:
    def submit(self, run, manifest):
        return SimpleNamespace(
            job_id=uuid4(),
            workspace_id=run.workspace_id,
            status="queued",
            progress=0,
            error_code=None,
        )




def _objects():
    return S3ObjectStore.connect(
        bucket=os.environ.get("OBJECT_STORE_BUCKET", "qtrade"),
        endpoint_url=os.environ.get("OBJECT_STORE_URL"),
        allow_http=os.environ.get("QTRADE_ENV") == "local",
        access_key=os.environ.get("OBJECT_STORE_ACCESS_KEY"),
        secret_key=os.environ.get("OBJECT_STORE_SECRET_KEY"),
    )


def build_service(url: str) -> BacktestService:
    return BacktestService(
        runs=PostgresBacktestRunStore(url),
        strategies=StrategyService(PostgresStrategyStore(url), SimpleNamespace()),
        lifecycle=PostgresStrategyStore(url),
        datasets=PostgresDatasetRepository(url),
        manifests=ManifestService(_objects()),
        engine=Engine(),
        objects=SimpleNamespace(),
        identity=SimpleNamespace(
            name="benchmark",
            version="0",
            adapter_version="0",
            environment_image_digest="sha256:" + "0" * 64,
        ),
    )


def main() -> None:
    url = os.environ["DATABASE_URL"]
    service = build_service(url)
    access = WorkspaceAccess(
        workspace=Workspace(
            WORKSPACE_ID, "benchmark", "personal", ACTOR_ID, False, False, datetime.now(UTC)
        ),
        user_id=ACTOR_ID,
        role=Role.ADMIN,
    )
    request = BacktestSubmission(
        strategy_id=STRATEGY_ID,
        strategy_version=1,
        dataset_id=DATASET_ID,
        start=datetime(2026, 1, 1, tzinfo=UTC),
        end=datetime(2026, 11, 24, 16, 0, tzinfo=UTC),
        initial_cash=Decimal("100000"),
        currency="CNY",
        cost_model_version="cost.v1",
        parameters={},
        parameter_grid={"fast": [3, 5], "slow": [10, 20]},
    )
    started = time.perf_counter()
    runs = service.create_sweep(access, request)
    optimized = time.perf_counter() - started
    started = time.perf_counter()
    for parameters in (
        {"fast": 3, "slow": 10},
        {"fast": 3, "slow": 20},
        {"fast": 5, "slow": 10},
        {"fast": 5, "slow": 20},
    ):
        service.create(access, replace(request, parameters=parameters, parameter_grid=None))
    repeated = time.perf_counter() - started
    print({
        "runs": len(runs),
        "optimized_seconds": round(optimized, 3),
        "repeated_create_seconds": round(repeated, 3),
        "improvement_ratio": round(repeated / optimized, 2) if optimized else None,
    })


if __name__ == "__main__":
    main()
