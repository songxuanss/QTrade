from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from qtrade_application.backtesting import BacktestService, BacktestSubmission
from qtrade_domain.authorization import Role, Workspace, WorkspaceAccess
from qtrade_domain.ports import ErrorCode, PortError


def access():
    return WorkspaceAccess(
        workspace=Workspace(uuid4(), "sweep-test", "personal", uuid4(), False, False, datetime.now(UTC)),
        user_id=uuid4(),
        role=Role.ANALYST,
    )


class Strategies:
    def validate_parameters(self, access, strategy_id, version, parameters):
        if parameters.get("slow") == 13:
            raise PortError(ErrorCode.INVALID_INPUT, "invalid parameter: slow")
        return dict(parameters)


class Harness(BacktestService):
    def __init__(self):
        self._strategies = Strategies()
        self.created = []

    def _shared_run_context(self, access, request):
        return (object(), object(), object(), (), ())

    def _create_from_shared(self, access, request, shared):
        self.created.append(request.parameters)
        return f"run-{len(self.created)}"

    def create(self, access, request):
        return self._create_from_shared(access, request, self._shared_run_context(access, request))


def submission(grid):
    return BacktestSubmission(
        strategy_id=uuid4(),
        strategy_version=1,
        dataset_id=uuid4(),
        start=datetime(2026, 11, 25, tzinfo=UTC),
        end=datetime(2026, 12, 2, tzinfo=UTC),
        initial_cash=Decimal("100000"),
        currency="CNY",
        cost_model_version="cost.v1",
        parameters={},
        parameter_grid=grid,
    )


def test_grid_expands_into_individual_runs():
    svc = Harness()
    runs = svc.create_sweep(access(), submission({"fast": [3, 5], "slow": [10, 20]}))
    assert len(runs) == 4
    assert {tuple(sorted(p.items())) for p in svc.created} == {
        (("fast", 3), ("slow", 10)),
        (("fast", 3), ("slow", 20)),
        (("fast", 5), ("slow", 10)),
        (("fast", 5), ("slow", 20)),
    }


def test_run_limit_is_enforced_before_queuing():
    svc = Harness()
    with pytest.raises(PortError) as caught:
        svc.create_sweep(access(), submission({"fast": [3, 5], "slow": [10, 20]}), max_runs=3)
    assert caught.value.code == ErrorCode.INVALID_INPUT
    assert svc.created == []


def test_invalid_candidate_aborts_whole_sweep():
    svc = Harness()
    with pytest.raises(PortError):
        svc.create_sweep(access(), submission({"slow": [10, 13]}))
    assert svc.created == []


def test_empty_grid_rejected():
    svc = Harness()
    with pytest.raises(PortError):
        svc.create_sweep(access(), submission({}))


def test_duplicate_combinations_are_deduplicated():
    svc = Harness()
    runs = svc.create_sweep(access(), submission({"fast": [3, 3], "slow": [10]}))
    assert len(runs) == 1
