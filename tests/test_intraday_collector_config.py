"""Intraday collector runtime config: independent pace, evidence pair or block."""

import pytest

from qtrade_collector.config import intraday_runtime
from qtrade_data_core.schedule_policy import CompletedBarLag


def test_default_pace_and_no_evidence_stays_blocked():
    interval, lag = intraday_runtime({})
    assert interval == 3.0 and lag is None


def test_independent_pace_and_frozen_evidence():
    interval, lag = intraday_runtime(
        {
            "COLLECTOR_INTRADAY_INTERVAL_SECONDS": "10",
            "COLLECTOR_INTRADAY_LAG_SECONDS": "90",
            "COLLECTOR_INTRADAY_LAG_BASIS": ".tools/data-probe intraday session evidence",
        }
    )
    assert interval == 10.0
    assert lag == CompletedBarLag(90, ".tools/data-probe intraday session evidence")


@pytest.mark.parametrize(
    "config",
    [
        {"COLLECTOR_INTRADAY_INTERVAL_SECONDS": "61"},
        {"COLLECTOR_INTRADAY_INTERVAL_SECONDS": "-1"},
        {"COLLECTOR_INTRADAY_LAG_SECONDS": "90"},
        {"COLLECTOR_INTRADAY_LAG_BASIS": "evidence without seconds"},
        {"COLLECTOR_INTRADAY_LAG_SECONDS": "abc", "COLLECTOR_INTRADAY_LAG_BASIS": "x"},
        {"COLLECTOR_INTRADAY_LAG_SECONDS": "3601", "COLLECTOR_INTRADAY_LAG_BASIS": "x"},
    ],
)
def test_invalid_config_fails_fast(config):
    with pytest.raises(ValueError):
        intraday_runtime(config)