"""MaiRui intraday provider: latest bars, half-open history, sessions, lag gate."""

from datetime import date, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest

from qtrade_data_contracts.collection import CollectionJobRequest
from qtrade_data_core.collection import CollectionPart
from qtrade_data_core.ports import DataFailure
from qtrade_data_core.schedule_policy import CompletedBarLag
from qtrade_data_mairui.collection import A_SHARE_SESSIONS, MaiRuiCollection

ZONE = ZoneInfo("Asia/Shanghai")


def local(hour, minute, day=23):
    return datetime(2026, 11, day, hour, minute, tzinfo=ZONE)


def row(label, close=1436.0):
    return {
        "t": f"2026-11-23 {label}",
        "o": 1435.0,
        "h": 1437.0,
        "l": 1434.0,
        "c": close,
        "v": 100,
        "a": 14360000,
        "sf": 0,
    }


def make_part(
    start,
    end,
    granularity="5m",
    source="mairui.history.bars",
    mapping="mairui.history-bars.v3",
    stage="finalized",
):
    request = CollectionJobRequest(
        schema_version=1,
        scope_id=uuid4(),
        actor_id=uuid4(),
        correlation_id=uuid4(),
        request_id=uuid4(),
        source=source,
        dataset_kind="bars",
        instrument_ids=("600519.SH",),
        granularity=granularity,
        start=start,
        end=end,
        stage=stage,
    )
    return CollectionPart(
        uuid4(),
        request.request_id,
        request,
        request.instrument_ids[0],
        None,
        start,
        end,
        mapping,
        "贵州茅台",
    )


def provider(tmp_path, rows, seen, **kwargs):
    def handle(request):
        path = request.url.path
        seen.append((path, dict(request.url.params)))
        if "tcalendar/list/2026" in path:
            return httpx.Response(200, json=["20261123"])
        return httpx.Response(200, json=rows)

    return MaiRuiCollection(
        "private-test-license",
        cache=tmp_path,
        client=httpx.Client(transport=httpx.MockTransport(handle)),
        **kwargs,
    )


def test_latest_bars_reuse_ordinary_transformation(tmp_path):
    seen = []
    adapter = provider(tmp_path, [row("14:50:00"), row("14:55:00"), row("15:00:00")], seen)
    part = make_part(local(14, 45), local(15, 0))
    result = adapter.fetch_latest(part)
    assert [bar.timestamp.astimezone(ZONE) for bar in result.records] == [
        local(14, 45),
        local(14, 50),
        local(14, 55),
    ]
    latest_calls = [(path, params) for path, params in seen if "/latest/" in path]
    assert latest_calls and "/hsstock/latest/600519.SH/5/n/" in latest_calls[0][0]
    assert latest_calls[0][1]["lt"] == "5"


def test_pro_one_minute_latest_uses_pro_path(tmp_path):
    seen = []
    adapter = provider(
        tmp_path, [row("14:59:00"), row("15:00:00")], seen, pro=True
    )
    part = make_part(
        local(14, 55),
        local(15, 0),
        granularity="1m",
        source="mairui.pro.bars",
        mapping="mairui.pro-bars.v1",
    )
    result = adapter.fetch_latest(part)
    assert len(result.records) == 2
    assert any("/hsstock/pro/latest/600519.SH/1/n/" in path for path, _ in seen)


def test_latest_empty_is_not_success(tmp_path):
    adapter = provider(tmp_path, [], [])
    with pytest.raises(DataFailure, match="unavailable"):
        adapter.fetch_latest(make_part(local(14, 45), local(15, 0)))


def test_history_range_is_half_open_with_interval_end_labels(tmp_path):
    seen = []
    adapter = provider(
        tmp_path, [row("10:05:00"), row("10:10:00"), row("10:15:00")], seen
    )
    part = make_part(local(10, 0), local(10, 10))
    result = adapter.fetch(part)
    # Bar starting 10:10 equals the exclusive end and must not be selected.
    assert [bar.timestamp.astimezone(ZONE) for bar in result.records] == [
        local(10, 0),
        local(10, 5),
    ]
    history_calls = [params for path, params in seen if "/history/" in path]
    assert history_calls[0]["st"] == "20261123100000"
    # Provider labels are interval ends: et covers the 10:10 label minus 1us.
    assert history_calls[0]["et"] == "20261123101459"


def test_full_session_history_is_finalization_authority(tmp_path):
    labels = [
        f"{hour:02d}:{minute:02d}:00"
        for start, end in ((9 * 60 + 35, 11 * 60 + 30), (13 * 60 + 5, 15 * 60))
        for hour, minute in (divmod(value, 60) for value in range(start, end + 1, 5))
    ]
    assert len(labels) == 48
    seen = []
    adapter = provider(tmp_path, [row(label) for label in labels], seen)
    part = make_part(local(9, 30), local(15, 0))
    result = adapter.fetch(part)
    assert len(result.records) == 48
    assert result.records[0].timestamp.astimezone(ZONE) == local(9, 30)
    assert result.records[-1].timestamp.astimezone(ZONE) == local(14, 55)
    # Finalization reads the history endpoint, never the latest-bar shortcut.
    assert any("/history/" in path for path, _ in seen)
    assert not any("/latest/" in path for path, _ in seen)


def test_provisional_fetch_carries_frozen_lag_evidence(tmp_path):
    lag = CompletedBarLag(90, "probe evidence reference")
    adapter = provider(tmp_path, [row("10:05:00"), row("10:10:00")], [], intraday_lag=lag)
    result = adapter.fetch(make_part(local(10, 0), local(10, 10), stage="provisional"))
    assert result.evidence["intraday_lag_seconds"] == 90
    assert result.evidence["intraday_lag_basis"] == "probe evidence reference"
    finalized = adapter.fetch(make_part(local(10, 0), local(10, 10)))
    assert "intraday_lag_seconds" not in finalized.evidence


def test_sessions_follow_trading_calendar(tmp_path):
    adapter = provider(tmp_path, [], [])
    assert adapter.trading_days(2026) == (date(2026, 11, 23),)
    assert adapter.sessions(date(2026, 11, 23)) == A_SHARE_SESSIONS
    assert adapter.sessions(date(2026, 11, 22)) == ()


def test_lag_evidence_gate(tmp_path):
    lag = CompletedBarLag(90, "probe evidence reference")
    without = provider(tmp_path, [], [])
    assert without.completed_bar_lag("mairui.history.bars", "5m") is None
    with_lag = provider(tmp_path, [], [], intraday_lag=lag)
    assert with_lag.completed_bar_lag("mairui.history.bars", "5m") == lag
    assert with_lag.completed_bar_lag("mairui.pro.bars", "1m") is None
    pro = provider(tmp_path, [], [], pro=True, intraday_lag=lag)
    assert pro.completed_bar_lag("mairui.pro.bars", "1m") == lag
    assert with_lag.completed_bar_lag("other.source", "5m") is None
    assert with_lag.completed_bar_lag("mairui.history.bars", "1d") is None