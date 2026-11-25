"""Read-only deployed controlled-response proof, never a live-source claim."""

import json
import subprocess
from pathlib import Path

r = Path(__file__).resolve().parents[1]
values = [
    json.loads((r / f".tools/verification-local/response-failure-{s}-fixture.json").read_text())
    for s in (401, 200)
]
code = """
import json, base64, hashlib
from pathlib import Path
from uuid import UUID, uuid5
from qtrade_collector.config import configuration
from qtrade_data_postgres.jobs import PostgresJobs
from qtrade_data_files.archive import FileCollectionArchive

c = configuration()
repo = PostgresJobs(c["DATA_COLLECTION_DATABASE_URL"])
archive = FileCollectionArchive(Path(c["COLLECTOR_ARCHIVE_ROOT"]))
results = []
for v in VALUES:
    s, j, p = map(UUID, (v["scope_id"], v["job_id"], v["part_id"]))
    job = repo.job(s, j)
    part = repo.part_for_job(s, j, p)
    assert job["state"] == "failed" and job["parts"][0]["publication"] is None
    (failure,) = archive.processing_failures(part)
    assert str(failure.failure_id) == v["failure_id"] and failure.normalized_record_count is None
    for rid in failure.raw_capture_ids:
        d = archive.root / str(s) / str(p) / "source-captures"
        receipt = json.loads((d / f"receipt-{rid}.json").read_bytes())
        blob = (d / f"payload-{receipt['content_sha256']}.json").read_bytes()
        assert hashlib.sha256(blob).hexdigest() == receipt["content_sha256"]
        assert rid == uuid5(
            p,
            f"{receipt['kind']}:{receipt['lease_token']}:{receipt['attempt']}:{receipt['content_sha256']}",
        )
        value = json.loads(blob)
        body = base64.b64decode(value["body_base64"], validate=True)
        assert body and value["http_status"] == v["http_status"] and value["complete"]
    assert archive.recover(part) is None
    results.append(
        dict(
            fixture=True,
            kind=v["kind"],
            http_status=v["http_status"],
            response_bytes_nonempty=True,
            hashes_valid=True,
            receipt_identity_valid=True,
            no_publication=True,
            unknown_standard_count=True,
        )
    )
print(json.dumps(dict(passed=True, results=results)))
"""
p = subprocess.run(
    ["docker", "exec", "-i", "qtrade-collector-collector-1", "python", "-"],
    input="VALUES=" + repr(values) + "\n" + code,
    text=True,
    capture_output=True,
)
if p.returncode:
    raise SystemExit("Response archive proof failed; details withheld")
proof = json.loads(p.stdout)
pth = r / ".tools/verification-local/review/response-failure-archive-proof.json"
pth.write_text(json.dumps(proof, indent=2))
pth.chmod(0o600)
print(json.dumps(proof))
