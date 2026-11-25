"""Controlled incomplete/repair artifacts in real PG/archive; no vendor or queued work."""

import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
private = root / ".tools/verification-local"
params = {
    "scope": json.loads((private / "budget-scope.json").read_text())["scope_id"],
    "actor": json.loads((private / "budget-actors.json").read_text())["admin"],
}
code = """
import json,psycopg
from datetime import UTC,datetime,date
from pathlib import Path
from uuid import UUID,uuid4
from qtrade_collector.config import configuration
from qtrade_data_contracts.research_transport import ResearchPlanRequest
from qtrade_data_core.research import ResearchRawPage,ResearchService
from qtrade_data_core.research_release import ResearchReleaseService
from qtrade_data_core.ports import DataFailure
from qtrade_data_files.research import FileResearchArchive
from qtrade_data_http.client import RemoteDataAuthorizer
from qtrade_data_mairui.collection import MaiRuiCollection
from qtrade_data_mairui.research import MaiRuiFinancial
from qtrade_data_postgres.research_publications import PostgresResearchPublications
from qtrade_data_postgres.research_jobs import PostgresResearchJobs
c=configuration();params=json.loads(PARAMS_JSON)
auth=RemoteDataAuthorizer(c['COLLECTOR_AUTHORIZER_URL'],c['COLLECTOR_SERVICE_TOKEN'],allow_http=True)
repo=PostgresResearchPublications(c['DATA_COLLECTION_DATABASE_URL'])
archive=FileResearchArchive(Path(c['COLLECTOR_ARCHIVE_ROOT']))
class Fixture(MaiRuiFinancial):
    source='verification.research.quality.v2'
    def capabilities(self):
        return tuple(v.model_copy(update={'name':'受控完整分片质量fixture','evidence':'fixture'})
                     for v in super().capabilities())
provider=Fixture(MaiRuiCollection('fixture-only',cache=Path('/tmp/qtrade-quality-fixture')),'income')
# The base constructor assigns its source on the instance; class attributes do
# not override that assignment. Keep controlled artifacts visibly separate.
provider.source='verification.research.quality.v2'
results=[]
for case,repetitions in [('blocked',1),('repaired',21)]:
    req=ResearchPlanRequest(actor_id=UUID(params['actor']),scope_id=UUID(params['scope']),
        request_id=uuid4(),correlation_id=uuid4(),source=provider.source,
        kind='financial_statement',instrument_ids=('600519.SH','601288.SH'),
        date_axis='report_period',start=date(2015,1,1),end=date(2016,1,1),mode='all')
    plan=ResearchService(auth,(provider,)).preview(req);repo.register(plan)
    release=ResearchReleaseService(auth,archive,repo)
    for i in range(repetitions):
        at=datetime.now(UTC)
        page=ResearchRawPage(({'_instrument_id':'600519.SH','jzrq':'2015-06-30',
            'plrq':'2015-08-28','amount':str(100+i)},),None,None)
        raw=archive.capture(plan,plan.partitions[0],page,at);repo.append_raw(raw)
        records=provider.normalize(req,page,raw.collected_at)
        artifact=archive.standardize(plan,(raw,),records,datetime.now(UTC))
        repo.append_artifact(artifact)
        try: release.publish(req.actor_id,req.scope_id,artifact.artifact_id)
        except DataFailure as error: assert error.code=='unverified'
        else: raise AssertionError('missing partition unexpectedly published')
    with psycopg.connect(c['DATA_COLLECTION_DATABASE_URL']) as conn:
        count=conn.execute('SELECT count(*) FROM qtrade_data.research_publication '
            "WHERE scope_id=%s AND manifest->'artifact'->>'request_id'=%s",
            (req.scope_id,str(req.request_id))).fetchone()[0]
        assert count==0
    publication=None
    if case=='repaired':
        empty=archive.capture(plan,plan.partitions[1],ResearchRawPage((),None,None),datetime.now(UTC))
        repo.append_raw(empty)
        fixed=archive.standardize(plan,(raw,empty),records,datetime.now(UTC));repo.append_artifact(fixed)
        publication=release.publish(req.actor_id,req.scope_id,fixed.artifact_id)
        assert publication.quality.status=='warning' and publication.artifact.record_count==1
        assert archive.records(artifact)==records and archive.raw(empty)==()
    with psycopg.connect(c['DATA_COLLECTION_DATABASE_URL']) as conn:
        conn.execute('INSERT INTO qtrade_data.research_job'
            '(scope_id,request_id,state,attempts,error_code,publication_id) '
            'VALUES(%s,%s,%s,1,%s,%s)',
            (req.scope_id,req.request_id,'completed' if publication else 'failed',
             None if publication else 'unverified',
             publication.publication_id if publication else None))
    page=PostgresResearchJobs(c['DATA_COLLECTION_DATABASE_URL']).quality_page(req.scope_id,req.request_id,100,None)
    assert len(page.checks)==repetitions+(1 if publication else 0)
    results.append(dict(scope_id=str(req.scope_id),request_id=str(req.request_id),case=case,
        checks=len(page.checks),fixture=True,
        publication_id=str(publication.publication_id) if publication else None,
        blocked_rejected_before_repair=True,first_artifact_id=str(artifact.artifact_id)))
print(json.dumps(results))
"""
result = subprocess.run(
    ["docker", "exec", "-i", "qtrade-collector-collector-1", "python", "-"],
    input="PARAMS_JSON=" + repr(json.dumps(params)) + "\n" + code,
    text=True,
    capture_output=True,
)
if result.returncode:
    raise SystemExit("Research quality fixture failed; private output withheld")
path = private / "research-quality-v2-fixtures.json"
path.write_text(json.dumps(json.loads(result.stdout), indent=2))
path.chmod(0o600)
print("Prepared two terminal controlled quality cases; no source/Worker download claim")
