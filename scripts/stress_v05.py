"""Reproducible real HTTP/SQLite stress and crash recovery; no cloud calls.
Run from project root: python scripts/stress_v05.py
"""
import asyncio, json, os, random, socket, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path
from contextlib import closing
import httpx
ROOT = Path(__file__).resolve().parents[1]

def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));return sock.getsockname()[1]

def stop(p):
    if p.poll() is None:
        p.terminate()
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:p.kill();p.wait()

async def ready(c,url,p):
    end=time.monotonic()+15
    while time.monotonic()<end:
        if p.poll() is not None:raise RuntimeError('Process exited')
        try:
            if (await c.get(url,timeout=.5)).status_code==200:return
        except httpx.HTTPError:pass
        await asyncio.sleep(.05)
    raise RuntimeError('Readiness timeout: '+url)

async def main():
    rng=random.Random(20261208); processes=[]; begin=time.perf_counter()
    with tempfile.TemporaryDirectory() as d:
        database=Path(d)/'stress.sqlite'; env=dict(os.environ)
        for k in ('DATABASE_URL','RABBITMQ_URL','REDIS_URL','LOCAL_LLM_PORT','GEMINI_API_KEY','LLM_AGENT_MODE','LLM_TOOL_MODE','A2A_KNOWLEDGE_URL','MCP_ENABLED','PROMETHEUS_URL','MLFLOW_TRACKING_URI','OTEL_EXPORTER_OTLP_TRACES_ENDPOINT','REQUESTS_PER_MINUTE','AGENTFORGE_API_KEY','AGENTFORGE_REVIEW_KEY'):env.pop(k,None)
        env.update(SQLITE_PATH=str(database),WORKFLOW_ENGINE='native',QUEUE_BACKEND='local',AGENTFORGE_LOCAL_ONLY='1',LOCAL_WORKER_THREADS='2',PYTHONUNBUFFERED='1')
        p0=port();base=f'http://127.0.0.1:{p0}'
        def start(args, extra=None, **kw):
            p=subprocess.Popen([sys.executable,*args],cwd=ROOT,env={**env,**(extra or {})},stderr=subprocess.DEVNULL,**kw);processes.append(p);return p
        async with httpx.AsyncClient(base_url=base,trust_env=False,timeout=20,limits=httpx.Limits(max_connections=16,max_keepalive_connections=16)) as c:
            async def api():
                p=start(['-m','uvicorn','agentforge.api:app','--host','127.0.0.1','--port',str(p0),'--no-access-log'],stdout=subprocess.DEVNULL);await ready(c,'/ready',p);return p
            async def worker():
                p1=port();p=start(['-m','agentforge.local_worker'],{'WORKER_METRICS_PORT':str(p1)},stdout=subprocess.DEVNULL);await ready(c,f'http://127.0.0.1:{p1}/metrics',p);return p
            task={'mode':'engineering','prompt':'Inspect backlog','incident':'queue_backlog'}
            try:
                a=await api()
                # Random invalid data and invalid but well-formed JSON; never expect a server error.
                bad=[b'{"mode":"retail","prompt":"x","budget":NaN}',b'{"mode":"retail","prompt":"\\ud800"}',b'['*2000+b']'*2000,b'{"mode":"retail","prompt":"a","prompt":"b"}',b'{"mode":"retail","prompt":"x","budget":1e999}']
                bad += [b'\xff'+rng.randbytes(rng.randint(0,128)) for _ in range(495)]
                invalid_fields=[{'mode':'retail','prompt':'x','budget':rng.choice([0,-1,100001,'bad',{},[]])} for _ in range(100)]
                async def reject_raw(body):
                    r=await c.post('/v1/run',content=body,headers={'content-type':'application/json'});assert r.status_code==400,(r.status_code,repr(body[:80]));return r.status_code
                async def reject_fields(body):
                    r=await c.post('/v1/jobs',json=body);assert r.status_code==422;return r.status_code
                await asyncio.gather(*(reject_raw(x) for x in bad));await asyncio.gather(*(reject_fields(x) for x in invalid_fields))
                assert (await c.get('/health',headers={'host':'evil.example'})).status_code==400
                assert (await c.post('/v1/run',json=task,headers={'origin':'https://evil.example'})).status_code==403
                # Crash an independent lease owner before completion, without manually editing database timestamps.
                r=await c.post('/v1/jobs',json=task,headers={'Idempotency-Key':'crash'});r.raise_for_status();crash_id=r.json()['id']
                child=start(['-c',"import sys,time;from agentforge import queue;queue.LEASE_SECONDS=2;assert queue.claim(sys.argv[1]);print('CLAIMED',flush=True);time.sleep(60)",crash_id],stdout=subprocess.PIPE,text=True)
                line=await asyncio.wait_for(asyncio.to_thread(child.stdout.readline),timeout=10);assert line.strip()=='CLAIMED';child.kill();child.wait();child.stdout.close()
                # A live worker recovers after the actual two-second lease expires.
                w1=await worker();w2=await worker()
                ids=list(range(256))*2;rng.shuffle(ids)
                async def submit(i):
                    body={**task,'prompt':f'Inspect backlog {i}'} if i%2 else {'mode':'retail','prompt':f'Cooling mattress {i}','budget':700,'hot':True}
                    r=await c.post('/v1/jobs',json=body,headers={'Idempotency-Key':f'job-{i}'});r.raise_for_status();return r.json()['id']
                started=time.perf_counter();keys=await asyncio.gather(*(submit(i) for i in ids));unique=set(keys);assert len(unique)==256
                stop(a);a=await api()
                async def completed(key):
                    end=time.monotonic()+45
                    while time.monotonic()<end:
                        r=await c.get('/v1/jobs/'+key);r.raise_for_status();j=r.json()
                        if j['status']!='queued':assert j['status']=='completed';return j
                        await asyncio.sleep(.1)
                    raise RuntimeError('Timed out: '+key)
                jobs=await asyncio.gather(*(completed(k) for k in unique));crash=await completed(crash_id);assert crash['progress']['attempts']==2
                approvals=[j['result']['approval_id'] for j in jobs if j['result'].get('approval_id')];assert len(approvals)==len(set(approvals))==128
                # Concurrent decisions on the same record: exactly one commit.
                approval=approvals[0]
                async def decision(i):
                    r=await c.post('/v1/approvals/'+approval,json={'decision':'approved' if i%2 else 'rejected','reviewer':'stress','reason':'review'});return r.status_code
                decisions=await asyncio.gather(*(decision(i) for i in range(32)));assert decisions.count(200)==1 and decisions.count(409)==31
                elapsed=time.perf_counter()-started
                stop(w1);stop(w2);stop(a)
                with closing(sqlite3.connect(database)) as db:
                    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
                    assert db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]==257
                    assert db.execute('SELECT COUNT(*) FROM approvals').fetchone()[0]==129
                    assert db.execute("SELECT COUNT(*) FROM jobs WHERE status='completed'").fetchone()[0]==257
                return {'status':'passed','seed':20261208,'invalid_raw_requests_rejected':len(bad),'invalid_schema_requests_rejected':len(invalid_fields),'submissions':len(keys),'unique_jobs':len(unique),'completed_jobs_including_crash_recovery':257,'worker_processes':2,'threads_per_worker':2,'max_http_connections':16,'real_crash_lease_recovered':True,'crash_job_attempts':2,'api_restart_recovered':True,'approval_race_requests':32,'approval_commits':1,'approval_conflicts':31,'unique_approval_rows':129,'sqlite_integrity':'ok','queue_and_approval_elapsed_seconds':round(elapsed,3),'total_seconds':round(time.perf_counter()-begin,3),'scope':'Local deterministic workflow; SQLite worker processes; excludes RabbitMQ and model inference.'}
            finally:
                for p in reversed(processes):stop(p)

if __name__=='__main__':print(json.dumps(asyncio.run(main()),indent=2))
