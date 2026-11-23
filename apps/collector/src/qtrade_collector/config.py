"""Private file configuration plus environment overrides; never printable secrets."""

import os
from pathlib import Path

from qtrade_data_core.schedule_policy import CompletedBarLag


def intraday_runtime(config: dict[str, str]) -> tuple[float, CompletedBarLag | None]:
    """Independent intraday pace plus operator-frozen lag evidence.

    Missing evidence keeps the intraday capability blocked; a half-declared
    evidence pair is a configuration error, never a guessed lag.
    """
    interval = float(config.get("COLLECTOR_INTRADAY_INTERVAL_SECONDS", "3"))
    if not 0 <= interval <= 60:
        raise ValueError("invalid intraday pacing")
    lag_raw = config.get("COLLECTOR_INTRADAY_LAG_SECONDS", "")
    basis = config.get("COLLECTOR_INTRADAY_LAG_BASIS", "")
    if not lag_raw and not basis:
        return interval, None
    if not lag_raw or not basis:
        raise ValueError("intraday lag evidence requires seconds and basis together")
    return interval, CompletedBarLag(int(lag_raw), basis)


def configuration() -> dict[str, str]:
    values: dict[str, str] = {}
    path = os.environ.get("COLLECTOR_CONFIG_FILE")
    if path:
        for line in Path(path).read_text().splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("\"'")
    return {**values, **os.environ}
