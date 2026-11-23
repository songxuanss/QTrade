"""Intraday grid slots: anchor rollover, bounded recovery, contract guards."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest
from test_collection_schedules import draft

from qtrade_data_contracts.schedules import MarketScheduleSelection
from qtrade_data_core.schedule_clock import due_slots, next_slot, previous_slot

ZONE = ZoneInfo("Asia/Shanghai")


def grid_draft(**changes):
    values = dict(
        cadence="intraday",
        interval_minutes=5,
        local_time=time(9, 30),
        selection=MarketScheduleSelection(
            kind="market",
            source="mairui.history.bars",
            dataset_kind="bars",
            granularity="5m",
            instrument_ids=("600519.SH",),
        ),
    )
    values.update(changes)
    return draft(**values)


def test_next_slot_steps_on_grid_and_strictly_after():
    value = grid_draft()
    assert next_slot(value, datetime(2026, 10, 9, 10, 3, tzinfo=ZONE)) == datetime(
        2026, 10, 9, 10, 5, tzinfo=ZONE
    )
    assert next_slot(value, datetime(2026, 10, 9, 10, 0, tzinfo=ZONE)) == datetime(
        2026, 10, 9, 10, 5, tzinfo=ZONE
    )


def test_next_slot_before_anchor_and_overnight_rollover():
    value = grid_draft()
    assert next_slot(value, datetime(2026, 10, 9, 9, 0, tzinfo=ZONE)) == datetime(
        2026, 10, 9, 9, 30, tzinfo=ZONE
    )
    # The grid restarts at each day's anchor; night minutes are not slots.
    assert next_slot(value, datetime(2026, 10, 9, 23, 58, tzinfo=ZONE)) == datetime(
        2026, 10, 10, 9, 30, tzinfo=ZONE
    )


def test_previous_slot_stays_within_day_and_rolls_to_prior_last_slot():
    value = grid_draft()
    assert previous_slot(value, datetime(2026, 10, 9, 10, 3, tzinfo=ZONE)) == datetime(
        2026, 10, 9, 10, 0, tzinfo=ZONE
    )
    assert previous_slot(value, datetime(2026, 10, 9, 10, 0, tzinfo=ZONE)) == datetime(
        2026, 10, 9, 9, 55, tzinfo=ZONE
    )
    assert previous_slot(value, datetime(2026, 10, 9, 9, 30, tzinfo=ZONE)) == datetime(
        2026, 10, 8, 23, 55, tzinfo=ZONE
    )


def test_due_slots_recovers_bounded_grid_and_next_due():
    value = grid_draft()
    recovery = due_slots(
        value,
        datetime(2026, 10, 9, 10, 0, tzinfo=ZONE),
        datetime(2026, 10, 9, 10, 12, tzinfo=ZONE),
    )
    assert recovery.slots == (
        datetime(2026, 10, 9, 10, 0, tzinfo=ZONE),
        datetime(2026, 10, 9, 10, 5, tzinfo=ZONE),
        datetime(2026, 10, 9, 10, 10, tzinfo=ZONE),
    )
    assert recovery.next_due == datetime(2026, 10, 9, 10, 15, tzinfo=ZONE)


def test_due_slots_crosses_midnight_via_next_anchor():
    value = grid_draft()
    recovery = due_slots(
        value,
        datetime(2026, 10, 9, 23, 50, tzinfo=ZONE),
        datetime(2026, 10, 10, 9, 35, tzinfo=ZONE),
    )
    assert recovery.slots == (
        datetime(2026, 10, 9, 23, 50, tzinfo=ZONE),
        datetime(2026, 10, 9, 23, 55, tzinfo=ZONE),
        datetime(2026, 10, 10, 9, 30, tzinfo=ZONE),
        datetime(2026, 10, 10, 9, 35, tzinfo=ZONE),
    )


def test_contract_requires_interval_only_for_intraday():
    with pytest.raises(ValueError):
        grid_draft(interval_minutes=None)
    with pytest.raises(ValueError):
        draft(cadence="daily", interval_minutes=5)
    with pytest.raises(ValueError):
        grid_draft(
            selection=draft().selection.model_copy(update={"granularity": "1d"})
        )