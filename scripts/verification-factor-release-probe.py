"""Bounded real supplier probe; output safe dates/counts, never provider URLs."""

import json
import sys
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from qtrade_collector.main import create_app
from qtrade_data_contracts.collection import CollectionJobRequest, CollectionPublication, digest
from qtrade_data_core.collection import CollectionPart
from qtrade_data_core.ports import DataFailure
from qtrade_data_core.usage_execution import usage_scope


def main():
    scope, actor = UUID(sys.argv[1]), UUID(sys.argv[2])
    service = create_app().state.collection_service
    service.auth.require(actor, scope, "manage")
    if len(sys.argv) == 5 and sys.argv[3] == "--audit-job":
        # Reuse successful immutable publications. Only the calendar is fetched;
        # this mode never creates a job or repeats a factor-history request.
        job = service.read(actor, scope, UUID(sys.argv[4]))
        request = CollectionJobRequest.model_validate_json(json.dumps(job["request"], default=str))
        if request.source != "mairui.factor.history" or job["state"] != "completed":
            raise ValueError("a completed factor-history job is required")
        zone = ZoneInfo("Asia/Shanghai")
        first = request.start.astimezone(zone).date()
        last = (request.end - timedelta(microseconds=1)).astimezone(zone).date()
        with usage_scope(actor, scope):
            calendar = sorted(
                {
                    day
                    for year in range(first.year, last.year + 1)
                    for day in service.providers[0]._calendar(year)
                    if first.isoformat() <= day <= last.isoformat()
                }
            )
        fields = {field: [] for field in request.fields}
        for part in job["parts"]:
            publication = CollectionPublication.model_validate_json(
                json.dumps(part["publication"], default=str)
            )
            records = service.archive.records(publication)
            raw = service.archive.raw_records(publication)
            assert sorted(str(record.trade_date) for record in records) == sorted(
                datetime.strptime(str(row["trade_date"]), "%Y%m%d").date().isoformat()
                for row in raw
            ), "raw and published observation labels differ"
            fields[part["field"]].extend(str(record.trade_date) for record in records)
        consistent = all(
            len(days) == len(set(days)) and set(days) == set(calendar) for days in fields.values()
        )
        print(
            json.dumps(
                {
                    "job_id": sys.argv[4],
                    "status": "consistent" if consistent else "inconsistent",
                    "raw_standard_date_labels_match": True,
                    "calendar_days": len(calendar),
                    "calendar_sha256": digest(calendar),
                    "first": str(first),
                    "last": str(last),
                    "fields": {
                        field: {
                            "observations": len(days),
                            "duplicates": len(days) - len(set(days)),
                            "missing_dates": sorted(set(calendar) - set(days)),
                            "off_calendar_dates": sorted(set(days) - set(calendar)),
                        }
                        for field, days in fields.items()
                    },
                }
            )
        )
        # A completed download is not a passing calendar-completeness audit.
        raise SystemExit(0 if consistent else 2)
    now = datetime.now(UTC)
    end = now.astimezone(ZoneInfo("Asia/Shanghai")).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    output = {
        "checked_at": now.isoformat(),
        "integration": "real supplier probe, no jobs or publication",
        "results": [],
    }
    for field in ("pe_ttm", "roe_ttm"):
        request = CollectionJobRequest(
            schema_version=1,
            scope_id=scope,
            actor_id=actor,
            request_id=uuid4(),
            correlation_id=uuid4(),
            source="mairui.factor.history",
            dataset_kind="factors",
            instrument_ids=("600519.SH",),
            granularity="1d",
            start=end - timedelta(days=14),
            end=end,
            fields=(field,),
        )
        part = CollectionPart(
            uuid4(),
            request.request_id,
            request,
            "600519.SH",
            field,
            request.start,
            request.end,
            "mairui.factor-history.v1",
        )
        receipts = []

        def capture(kind, payload, part=part, receipts=receipts):
            receipt = service.archive.capture_raw(part, kind, payload)
            receipts.append({"kind": kind, "rows": receipt.response_rows})

        row = {"factor_id": field}
        try:
            with usage_scope(actor, scope):
                result = service.providers[0].fetch(part, capture=capture)
            row.update(
                records=len(result.records),
                dates=sorted({str(r.trade_date) for r in result.records}),
            )
        except DataFailure as error:
            row["error_code"] = error.code
        row["receipts"] = receipts
        output["results"].append(row)
    print(json.dumps(output))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Supplier probe failed; private details withheld") from None
