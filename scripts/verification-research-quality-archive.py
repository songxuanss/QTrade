"""Read-only private RAW/quality/publication and old-rule reproducibility proof."""

import argparse
import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
private = root / ".tools/verification-local"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--fixtures-only", action="store_true")
args = parser.parse_args()
values = {
    "fixtures": json.loads((private / "research-quality-v2-fixtures.json").read_text()),
    "live": [],
}
if not args.fixtures_only:
    for name in ("financial", "distribution"):
        values["live"].append(
            json.loads(
                (private / f"review/research-quality-v2-{name}-ui-results.json").read_text()
            )["download"]
        )
values["legacy"] = json.loads(
    (private / "review/research-response-checks-financial-ui-results.json").read_text()
)["download"]
code = """
import json,psycopg
from pathlib import Path
from uuid import UUID
from hashlib import sha256
from qtrade_collector.config import configuration
from qtrade_data_files.research import FileResearchArchive
from qtrade_data_postgres.research_jobs import PostgresResearchJobs
from qtrade_data_postgres.migrate import DIRECTORY
from qtrade_data_core.research_quality import evaluate
c=configuration();p=json.loads(INPUT_JSON)
repo=PostgresResearchJobs(c['DATA_COLLECTION_DATABASE_URL'])
archive=FileResearchArchive(Path(c['COLLECTOR_ARCHIVE_ROOT']));results=[]
for f in p['fixtures']:
    scope,request=UUID(f['scope_id']),UUID(f['request_id'])
    plan=repo.plan(scope,request);job=repo.job(scope,request)
    assert plan.request.source=='verification.research.quality.v2'
    checks=repo.quality_page(scope,request,100,None).checks
    assert len(checks)==f['checks']
    with psycopg.connect(c['DATA_COLLECTION_DATABASE_URL']) as conn:
        rows=conn.execute('SELECT artifact_id,result FROM qtrade_data.research_quality '
            "WHERE scope_id=%s AND artifact_id IN (SELECT artifact_id FROM "
            "qtrade_data.research_artifact WHERE scope_id=%s AND request_id=%s)",
            (scope,scope,request)).fetchall()
        for artifact_id,wire in rows:
            artifact=repo.artifact_manifest(scope,artifact_id)
            expected=evaluate(plan,artifact,archive,
                __import__('datetime').datetime.fromisoformat(wire['checked_at'].replace('Z','+00:00')))
            assert expected.model_dump(mode='json')==wire
            if wire['status']=='blocked':
                count=conn.execute('SELECT count(*) FROM qtrade_data.research_publication '
                    'WHERE scope_id=%s AND artifact_id=%s',(scope,artifact_id)).fetchone()[0]
                assert count==0 and archive.records(artifact)
    if f['case']=='repaired':
        manifest=repo.manifest(scope,UUID(f['publication_id']))
        assert manifest.artifact.record_count==1 and len(manifest.artifact.raw_batches)==2
        assert sorted(b.raw_record_count for b in manifest.artifact.raw_batches)==[0,1]
        assert len(archive.records(manifest.artifact))==1
    else: assert job['state']=='failed' and job['publication_id'] is None
    results.append(dict(fixture=True,case=f['case'],checks=len(checks),raw_preserved=True,
        no_blocked_publication=True,explicit_empty_not_fabricated=f['case']=='repaired'))
for value in [p['legacy'],*p['live']]:
    scope,request=UUID(value['scope_id']),UUID(value['request_id'])
    manifest=repo.manifest(scope,UUID(value['publication_id']))
    assert manifest.content_version==value['content_version']
    assert manifest.artifact.records_sha256==value['records_sha256']
    assert len(archive.records(manifest.artifact))==value['records']
    rule=manifest.quality.rule_version
    reproduced=evaluate(repo.plan(scope,request),manifest.artifact,archive,
        manifest.quality.checked_at,rule_version=rule)
    assert reproduced==manifest.quality
    results.append(dict(fixture=False,rule=rule,records=value['records'],
        immutable_reference=True,exact_quality_reproduced=True))
with psycopg.connect(c['DATA_COLLECTION_DATABASE_URL']) as conn:
    rows=conn.execute('SELECT version,checksum FROM qtrade_data.schema_migration').fetchall()
assert len(rows)==23
assert all(sha256((DIRECTORY/v).read_bytes()).hexdigest()==h for v,h in rows)
print(json.dumps(dict(passed=True,migrations=23,results=results)))
"""
result = subprocess.run(
    ["docker", "exec", "-i", "qtrade-collector-collector-1", "python", "-"],
    input="INPUT_JSON=" + repr(json.dumps(values)) + "\n" + code,
    text=True,
    capture_output=True,
)
if result.returncode:
    raise SystemExit("Research quality archive proof failed; private details withheld")
path = private / (
    "review/research-quality-v2-archive-fixtures.json"
    if args.fixtures_only
    else "review/research-quality-v2-archive.json"
)
path.write_text(json.dumps(json.loads(result.stdout), indent=2))
path.chmod(0o600)
print(
    "PASS RAW retention, blocked publication isolation, rule reproduction and immutable references"
)
