"""Launch actual API and separate knowledge-agent processes, verify HTTP integration."""
import os,sys,tempfile,subprocess,time,socket,json,httpx
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def ready(url):
    for _ in range(80):
        try:
            if httpx.get(url,timeout=1).status_code==200:return
        except httpx.HTTPError:pass
        time.sleep(.1)
    raise RuntimeError('Process not ready: '+url)
with tempfile.TemporaryDirectory() as tmp:
    env=os.environ.copy()
    for k in ('DATABASE_URL','RABBITMQ_URL','MCP_ENABLED','REDIS_URL','LOCAL_LLM_PORT','GEMINI_API_KEY','MLFLOW_TRACKING_URI','OTEL_EXPORTER_OTLP_TRACES_ENDPOINT','PROMETHEUS_URL','REQUESTS_PER_MINUTE','AGENTFORGE_API_KEY','LLM_AGENT_MODE'):env.pop(k,None)
    a,b=port(),port();env.update(SQLITE_PATH=str(Path(tmp)/'db.sqlite'),WORKFLOW_ENGINE='native',A2A_KNOWLEDGE_URL=f'http://127.0.0.1:{b}/a2a',PYTHONPATH=str(root))
    # Serve the same router in an independently running HTTP service.
    procs=[]
    try:
        procs.append(subprocess.Popen([sys.executable,'-c',f'from fastapi import FastAPI;from agentforge.a2a import router;import uvicorn;app=FastAPI();app.include_router(router);uvicorn.run(app,host="127.0.0.1",port={b})'],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
        ready(f'http://127.0.0.1:{b}/.well-known/agent-card.json')
        procs.append(subprocess.Popen([sys.executable,'-m','uvicorn','agentforge.api:app','--host','127.0.0.1','--port',str(a)],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
        base=f'http://127.0.0.1:{a}';ready(base+'/ready')
        with httpx.Client(base_url=base) as c:
            r=c.post('/v1/run',json={'mode':'retail','prompt':'cool gel balance','budget':700});r.raise_for_status();retail=r.json();assert retail['retrieved_evidence'] and retail['status']=='completed'
            r=c.post('/v1/run',json={'mode':'engineering','prompt':'check backlog','incident':'queue_backlog'});r.raise_for_status();incident=r.json();assert incident['retrieved_evidence'][0]['id']=='runbook-queue'
            r=c.post('/v1/approvals/'+incident['approval_id'],json={'decision':'approved','reviewer':'local smoke','reason':'reviewed only'});r.raise_for_status();assert not r.json()['executed']
            assert 'agentforge_tasks_total' in c.get('/metrics').text
            assert 'AgentForge AI' in c.get('/').text
            print(json.dumps({'status':'passed','transport':'real HTTP between independent processes','retail':retail,'incident':incident,'approval':r.json()},indent=2))
    finally:
        for p in reversed(procs):
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
