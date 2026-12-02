"""Read-only deployed rejection/receipt/body/PG proof; no provider requests."""

import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
private = root / ".tools/verification-local"
targets = []
for suffix in ("", "-partial"):
    targets.extend(
        json.loads(
            (private / f"response-checks-research-response{suffix}-fixtures.json").read_text()
        )
    )
code = """
import json
from pathlib import Path
from uuid import UUID
from hashlib import sha256
import psycopg
from qtrade_collector.config import configuration
from qtrade_data_files.research import FileResearchArchive
from qtrade_data_postgres.research_jobs import PostgresResearchJobs
from qtrade_data_postgres.research_acquisition import PostgresResearchResponses
from qtrade_data_postgres.migrate import DIRECTORY
config=configuration();repo=PostgresResearchJobs(config['DATA_COLLECTION_DATABASE_URL'])
store=PostgresResearchResponses(config['DATA_COLLECTION_DATABASE_URL'])
archive=FileResearchArchive(Path(config['COLLECTOR_ARCHIVE_ROOT']));results=[]
for target in json.loads(TARGETS_JSON):
    scope,request=UUID(target['scope_id']),UUID(target['request_id'])
    plan=repo.plan(scope,request);job=repo.job(scope,request)
    assert job['state']=='failed' and job['publication_id'] is None
    assert repo.stage(scope,request)=='registered'
    receipts=store.page(plan,100,None).receipts
    checks=store.failures(plan,100,None).failures
    assert len(checks)==len(receipts)==target['receipt_count']
    assert {f.receipt.receipt_id for f in checks}=={r.receipt_id for r in receipts}
    for f in checks:
        body=archive.response_body(f.receipt)
        assert len(body)==f.receipt.body_bytes
        assert sha256(body).hexdigest()==f.receipt.body_sha256
        assert f.normalized_record_count is None
        assert f.receipt.complete is target['receipt']['complete']
    with psycopg.connect(config['DATA_COLLECTION_DATABASE_URL']) as conn:
        for table in ('research_raw_batch','research_artifact','research_publication'):
            # Artifact/publication tables identify the request in typed JSON.
            if table=='research_raw_batch':
                count=conn.execute('SELECT count(*) FROM qtrade_data.research_raw_batch '
                    'WHERE scope_id=%s AND request_id=%s',(scope,request)).fetchone()[0]
            elif table=='research_artifact':
                count=conn.execute("SELECT count(*) FROM qtrade_data.research_artifact "
                    "WHERE scope_id=%s AND manifest->>'request_id'=%s",
                    (scope,str(request))).fetchone()[0]
            else:
                count=conn.execute("SELECT count(*) FROM qtrade_data.research_publication "
                    "WHERE scope_id=%s AND manifest->'artifact'->>'request_id'=%s",
                    (scope,str(request))).fetchone()[0]
            assert count==0
    results.append(dict(fixture=True,kind=target['kind'],complete=target['receipt']['complete'],
        checks=len(checks),exact_bytes_hashes=True,unknown_standard_count=True,no_publication=True))
with psycopg.connect(config['DATA_COLLECTION_DATABASE_URL']) as conn:
    rows=conn.execute('SELECT version,checksum FROM qtrade_data.schema_migration '
        'ORDER BY version').fetchall()
assert len(rows)==23
assert all(sha256((DIRECTORY/version).read_bytes()).hexdigest()==checksum
    for version,checksum in rows)
print(json.dumps(dict(passed=True,immutable_migrations=23,checks=results)))
"""
result = subprocess.run(
    ["docker", "exec", "-i", "qtrade-collector-collector-1", "python", "-"],
    input="TARGETS_JSON=" + repr(json.dumps(targets)) + "\n" + code,
    text=True,
    capture_output=True,
)
if result.returncode:
    raise SystemExit("Research response check archive verification failed; private output withheld")
proof = json.loads(result.stdout)
path = private / "review/research-response-checks-archive.json"
path.write_text(json.dumps(proof, indent=2))
path.chmod(0o600)
print(
    "PASS exact private responses, immutable checks/receipts, no RAW/publication "
    "and all 23 migration checksums"
)
