"""Deployment smoke probe for the catalog member-resolve path (real adapters).

The catalog "下载全部成员 / 预览并保存成员" buttons resolve pool members through
MaiRuiReference (provider) and persist an immutable snapshot through the
configured universe repository. A wrong DATA_COLLECTION_DATABASE_URL in a
deployment makes every resolve fail with a generic 503 while unit tests (which
use a correct test DB) stay green and the UI degrades silently. This probe runs
the real resolve body from the deployed environment so that class of wiring
error fails loudly at acceptance instead of in front of a user.

Copy this file into the api container and invoke:
    docker cp scripts/verification-universe-resolve.py <api>:/tmp/ && \
    docker exec <api> python /tmp/verification-universe-resolve.py <scope-uuid> <actor-uuid>

Authorization is intentionally not re-probed here (it is covered by unit tests);
the probe targets provider egress/normalization and repository reachability, the
two environment-dependent halves of resolve. Only counts/ids leave the container.
"""

import json
import os
import sys
from uuid import UUID

from qtrade_data_core.ports import DataFailure
from qtrade_data_mairui.reference import MaiRuiReference
from qtrade_data_postgres.universes import PostgresUniverses


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: verification-universe-resolve.py <scope> <actor>")
    scope, actor = UUID(sys.argv[1]), UUID(sys.argv[2])
    licence = os.environ.get("MAIRUI_LICENCE", "")
    database = os.environ.get("DATA_COLLECTION_DATABASE_URL", os.environ["DATABASE_URL"])
    results: dict[str, object] = {"database_host": database.split("@")[-1]}
    try:
        if not licence:
            raise DataFailure("unavailable")
        provider = MaiRuiReference(licence)
        definitions = provider.definitions()
        results["definitions"] = len(definitions)
        if not definitions:
            raise DataFailure("unavailable")
        target = next(
            (item for item in definitions if item.source_status == "available"), None
        )
        if target is None:
            raise DataFailure("unverified")
        results["universe_id"] = target.universe_id
        content = provider.members(scope, target)
        results["members"] = len(content.members)
        if not content.members:
            raise DataFailure("unavailable")
        repository = PostgresUniverses(database)
        snapshot = repository.append(actor, content)
        results["snapshot_id"] = str(snapshot.snapshot_id)
        results["snapshot_version"] = snapshot.version
    except DataFailure as error:
        # Withhold private connection/detail text; the code is enough to act on.
        print(json.dumps({**results, "ok": False, "error_code": error.code}))
        raise SystemExit("universe resolve probe failed; private details withheld") from None
    except Exception as error:  # noqa: BLE001 - deployment probe surfaces class only
        print(json.dumps({**results, "ok": False, "error_code": type(error).__name__}))
        raise SystemExit("universe resolve probe errored; private details withheld") from None
    print(json.dumps({**results, "ok": True}))


if __name__ == "__main__":
    main()
