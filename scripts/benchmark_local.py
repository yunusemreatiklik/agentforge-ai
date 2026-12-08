"""Small reproducible local HTTP benchmark (not production SLO or LLM latency)."""
import concurrent.futures,json,os,socket,statistics,subprocess,sys,tempfile,time
from pathlib import Path
import httpx
root=Path(__file__).resolve().parents[1]
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
with tempfile.TemporaryDirectory() as tmp:
    env=os.environ.copy()
    for key in ('DATABASE_URL','RABBITMQ_URL','MCP_ENABLED','REDIS_URL','LOCAL_LLM_PORT','GEMINI_API_KEY','MLFLOW_TRACKING_URI','OTEL_EXPORTER_OTLP_TRACES_ENDPOINT','PROMETHEUS_URL','REQUESTS_PER_MINUTE','AGENTFORGE_API_KEY','AGENTFORGE_REVIEW_KEY','A2A_KNOWLEDGE_URL','LLM_AGENT_MODE','LLM_TOOL_MODE','QUEUE_BACKEND'):env.pop(key,None)
    env.update(SQLITE_PATH=str(Path(tmp)/'db.sqlite'),WORKFLOW_ENGINE='native',PYTHONPATH=str(root))
    p=subprocess.Popen([sys.executable,'-m','uvicorn','agentforge.api:app','--host','127.0.0.1','--port',str(port)],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        with httpx.Client(base_url=f'http://127.0.0.1:{port}',timeout=15,limits=httpx.Limits(max_connections=8)) as c:
            for _ in range(100):
                try:
                    if c.get('/ready').status_code==200:break
                except httpx.HTTPError:pass
                time.sleep(.1)
            else:raise RuntimeError('API unavailable')
            def run(i):
                payload={'mode':'retail','prompt':'Cooling mattress','budget':700,'hot':True} if i%2==0 else {'mode':'engineering','prompt':'Inspect backlog','incident':'queue_backlog'}
                t=time.perf_counter();r=c.post('/v1/run',json=payload);elapsed=(time.perf_counter()-t)*1000;r.raise_for_status();body=r.json();assert body['status']=='completed';assert body['evaluation']['passed']==body['evaluation']['total'];return elapsed
            for i in range(8):run(i)
            t=time.perf_counter()
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:lat=list(pool.map(run,range(200)))
            duration=time.perf_counter()-t;sorted_lat=sorted(lat)
            print(json.dumps({'status':'passed','requests':len(lat),'concurrency':8,'failed':0,'p50_ms':round(statistics.median(lat),3),'p95_ms':round(sorted_lat[189],3),'p99_ms':round(sorted_lat[197],3),'requests_per_second':round(len(lat)/duration,2),'duration_seconds':round(duration,3),'scope':'local loopback HTTP, SQLite, deterministic synthetic workload; not LLM or distributed performance'},indent=2))
    finally:
        p.terminate()
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:p.kill();p.wait()
