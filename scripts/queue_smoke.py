"""Real HTTP + independent worker processes, including queued jobs across restarts."""
import concurrent.futures,json,os,socket,subprocess,sys,tempfile,time
from pathlib import Path
import httpx
root=Path(__file__).resolve().parents[1]
def port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def wait(url):
    for _ in range(100):
        try:
            if httpx.get(url,timeout=1).status_code==200:return
        except httpx.HTTPError:pass
        time.sleep(.1)
    raise RuntimeError(f'not ready: {url}')
def stop(p):
    p.terminate()
    try:p.wait(timeout=5)
    except subprocess.TimeoutExpired:p.kill();p.wait()
with tempfile.TemporaryDirectory() as tmp:
    env=os.environ.copy()
    for k in ('DATABASE_URL','RABBITMQ_URL','MCP_ENABLED','REDIS_URL','LOCAL_LLM_PORT','GEMINI_API_KEY','MLFLOW_TRACKING_URI','OTEL_EXPORTER_OTLP_TRACES_ENDPOINT','PROMETHEUS_URL','REQUESTS_PER_MINUTE','AGENTFORGE_API_KEY','AGENTFORGE_REVIEW_KEY','A2A_KNOWLEDGE_URL','LLM_AGENT_MODE'):env.pop(k,None)
    env.update(SQLITE_PATH=str(Path(tmp)/'db.sqlite'),WORKFLOW_ENGINE='native',QUEUE_BACKEND='local',PYTHONPATH=str(root))
    api_port=port();base=f'http://127.0.0.1:{api_port}';procs=[]
    def start(args,extra=None):
        p=subprocess.Popen([sys.executable,*args],cwd=root,env={**env,**(extra or {})},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);procs.append(p);return p
    def api():
        p=start(['-m','uvicorn','agentforge.api:app','--host','127.0.0.1','--port',str(api_port)]);wait(base+'/ready');return p
    def worker():
        p=port();proc=start(['-m','agentforge.local_worker'],{'WORKER_METRICS_PORT':str(p)});wait(f'http://127.0.0.1:{p}/metrics');return proc,p
    def post(i):
        payload={'mode':'engineering','prompt':f'Inspect queue {i}','incident':'queue_backlog'} if i%2 else {'mode':'retail','prompt':f'Cooling mattress {i}','budget':700,'hot':True}
        r=httpx.post(base+'/v1/jobs',json=payload,headers={'Idempotency-Key':f'job-{i}'},timeout=15);r.raise_for_status();return r.json()['id']
    try:
        a=api();key=post(0);assert httpx.get(base+'/v1/jobs/'+key).json()['status']=='queued'
        # Restart API before any workers have started: job remains durable.
        stop(a);a=api();assert post(0)==key
        started=time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            ids=list(pool.map(post,list(range(24))+list(range(24))))
        assert len(set(ids))==24
        w1,p1=worker();w2,p2=worker()
        results=[]
        with httpx.Client(base_url=base,timeout=10) as c:
            deadline=time.monotonic()+45
            for key in sorted(set(ids)):
                while True:
                    r=c.get('/v1/jobs/'+key);r.raise_for_status();j=r.json()
                    if j['status']!='queued':break
                    assert time.monotonic()<deadline,'jobs timed out';time.sleep(.05)
                assert j['status']=='completed' and j['progress']['attempts']==1
                results.append(j)
            approval_ids=[j['result']['approval_id'] for j in results if j['result'].get('approval_id')]
            assert len(approval_ids)==len(set(approval_ids))==12
            # Worker outage, queue an additional job, then restart a worker.
            stop(w1);stop(w2);new=post(100);assert c.get('/v1/jobs/'+new).json()['status']=='queued'
            w3,p3=worker()
            for _ in range(100):
                j=c.get('/v1/jobs/'+new).json()
                if j['status']=='completed':break
                time.sleep(.05)
            else:raise RuntimeError('restart recovery failed')
            assert 'agentforge_queue_events_total' in httpx.get(f'http://127.0.0.1:{p3}/metrics').text
        print(json.dumps({'status':'passed','transport':'real HTTP; independent SQLite-backed worker processes','unique_jobs':24,'submissions':48,'completed':24,'unique_approvals':12,'attempts_per_job':1,'api_restart_recovery':True,'worker_restart_recovery':True,'extra_recovered_job':1,'elapsed_seconds':round(time.perf_counter()-started,3),'note':'Local deterministic workflow; not RabbitMQ or LLM benchmark.'},indent=2))
    finally:
        for p in reversed(procs):
            if p.poll() is None:stop(p)
