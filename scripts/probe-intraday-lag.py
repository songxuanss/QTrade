"""Bounded live-session lag probe for the intraday latest-bar endpoint.

Samples the newest completed bar against wall clock during a trading session,
detects whether an unfinished period is returned, and records a conservative
lag recommendation. Credentials never enter the evidence or stdout.
"""

import hashlib
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
ZONE = ZoneInfo("Asia/Shanghai")
SAMPLES = 5
PACE_SECONDS = 30
GRANULARITY_MINUTES = 5


def main() -> None:
    env = {**dotenv_values(ROOT / ".env"), **os.environ}
    licence = env.get("MAIRUI_LICENCE")
    if not licence:
        raise RuntimeError("Configured source authorization is required")
    directory = ROOT / ".tools/data-probe"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    observations = []
    seen_completed: set[str] = set()
    appearance_lags: list[float] = []
    with httpx.Client(timeout=httpx.Timeout(30, connect=5)) as client:
        for index in range(SAMPLES):
            now = datetime.now(ZONE)
            response = client.get(
                f"https://api.mairuiapi.com/hsstock/latest/600519.SH/5/n/{licence}",
                params={"lt": "5"},
            )
            rows = response.json() if response.status_code == 200 else []
            labels = (
                sorted(str(row["t"]) for row in rows if isinstance(row, dict) and "t" in row)
                if isinstance(rows, list)
                else []
            )
            newest = labels[-1] if labels else None
            completed = [
                label
                for label in labels
                if datetime.fromisoformat(label).replace(tzinfo=ZONE) <= now
            ]
            # Provider lag = first appearance of a newly completed bar minus its
            # end time; elapsed age of an old bar is not provider lag. The first
            # sample seeds the baseline so cold-start bars are not misread.
            for label in completed:
                if label not in seen_completed:
                    if index > 0:
                        end = datetime.fromisoformat(label).replace(tzinfo=ZONE)
                        appearance_lags.append(round((now - end).total_seconds(), 1))
                    seen_completed.add(label)
            newest_completed = completed[-1] if completed else None
            incomplete = None
            if newest is not None:
                incomplete = datetime.fromisoformat(newest).replace(tzinfo=ZONE) > now
            observations.append(
                {
                    "sample": index,
                    "wall_local": now.isoformat(),
                    "wall_utc": now.astimezone(UTC).isoformat(),
                    "http_status": response.status_code,
                    "labels": labels,
                    "newest_bar_end": newest,
                    "newest_completed_bar_end": newest_completed,
                    "includes_unfinished_period": incomplete,
                }
            )
            if index < SAMPLES - 1:
                time.sleep(PACE_SECONDS)
    recommendation = int(max(appearance_lags) + 30) if appearance_lags else None
    report = {
        "observed_at": datetime.now(UTC).isoformat(),
        "evidence": "live bounded intraday sample",
        "instrument": "600519.SH",
        "granularity": "5m",
        "samples": SAMPLES,
        "pace_seconds": PACE_SECONDS,
        "observations": observations,
        "completed_bar_appearance_lags_seconds": appearance_lags,
        "lag_recommendation_seconds": recommendation,
        "basis": "live latest-bar probe; recommendation = max first-appearance lag + 30s margin",
    }
    text = json.dumps(report, ensure_ascii=False, indent=2).replace(licence, "<redacted>")
    digest = hashlib.sha256(text.encode()).hexdigest()
    target = directory / f"intraday-lag-{digest[:16]}.json"
    target.write_text(text)
    target.chmod(0o600)
    print(
        json.dumps(
            {
                "file": target.name,
                "completed_bar_appearance_lags_seconds": appearance_lags,
                "lag_recommendation_seconds": recommendation,
                "includes_unfinished_period": [
                    o["includes_unfinished_period"] for o in observations
                ],
                "newest_bar_end": [o["newest_bar_end"] for o in observations],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()