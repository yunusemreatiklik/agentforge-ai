"""Exercise the actual local supervisor, inspect RSS, verify cleanup on worker failure.
psutil is a test-only dependency. No cloud model or Docker needed.
"""
import json,os,socket,subprocess,sys,tempfile,time
from pathlib import Path
import httpx,psutil
ROOT=Path(__file__).resolve().parents[1]

def port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]

def ready(url,proc):
    deadline=time.monotonic()+35
    while time.monotonic()<deadline:
        if proc.poll() is not None:raise RuntimeError('Launcher exited before ready')
        try:
            if httpx.get(url,timeout=.5,trust_env=False).status_code==200:return
        except httpx.HTTPError:pass
        time.sleep(.05)
    raise RuntimeError('Service not ready: '+url)

def run(direct):
    with tempfile.TemporaryDirectory() as tmp:
        api,worker=port(),port()
        while worker==api:worker=port()
        base=f'http://127.0.0.1:{api}'
        args=[sys.executable,str(ROOT/'scripts/launch_local.py'),'--no-browser','--port',str(api),'--worker-port',str(worker),'--database',str(Path(tmp)/'demo.db')]
        if direct:args+=['--direct-only']
        env=os.environ.copy()
        for k in ('AGENTFORGE_API_KEY','AGENTFORGE_REVIEW_KEY','REQUESTS_PER_MINUTE'):env.pop(k,None)
        start=time.perf_counter();p=subprocess.Popen(args,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        descendants=[]
        try:
            ready(base+'/ready',p)
            if not direct:ready(f'http://127.0.0.1:{worker}/metrics',p)
            startup=time.perf_counter()-start
            parent=psutil.Process(p.pid);descendants=parent.children(recursive=True)
            # Windows venv redirectors add a process per interpreter. Count
            # service roles by listening socket, including wrappers only in RSS.
            owners = {c.laddr.port: q for q in descendants for c in q.net_connections(kind='tcp')
                      if c.status == psutil.CONN_LISTEN and c.laddr.ip == '127.0.0.1'}
            assert api in owners and (direct or worker in owners)
            cpu_start = sum(sum(q.cpu_times()[:2]) for q in [parent, *descendants])
            measured_at = time.perf_counter()
            with httpx.Client(base_url=base,trust_env=False,timeout=10) as client:
                caps=client.get('/v1/capabilities').json();assert caps['queue_backend']==('disabled' if direct else 'local')
                task={'mode':'retail','prompt':'Cooling mattress','budget':700,'hot':True}
                before=time.perf_counter();r=client.post('/v1/run',json=task);r.raise_for_status();assert r.json()['status']=='completed';direct_ms=(time.perf_counter()-before)*1000
                queued_ms=None
                if not direct:
                    before=time.perf_counter();j=client.post('/v1/jobs',json=task);j.raise_for_status();key=j.json()['id']
                    for _ in range(100):
                        result=client.get('/v1/jobs/'+key).json()
                        if result['status']=='completed':break
                        time.sleep(.025)
                    else:raise RuntimeError('Queue never completed')
                    queued_ms=(time.perf_counter()-before)*1000
            processes=[parent,*descendants];memory=sum(q.memory_info().rss for q in processes)/1024**2
            # A real child failure must be detected and cause cleanup of its siblings.
            cpu_seconds = sum(sum(q.cpu_times()[:2]) for q in processes) - cpu_start
            sample_seconds = time.perf_counter() - measured_at
            owners[api if direct else worker].kill();assert p.wait(timeout=12)==1
            for child in descendants:
                try:child.wait(timeout=5)
                except psutil.NoSuchProcess:pass
            return {'mode':'direct' if direct else 'fast','startup_seconds':round(startup,3),'workload_cpu_seconds':round(cpu_seconds,4),'workload_elapsed_seconds':round(sample_seconds,4),'combined_rss_mib':round(memory,1),'direct_request_ms':round(direct_ms,3),'queued_completion_ms':round(queued_ms,3) if queued_ms is not None else None,'child_failure_cleanup':True}
        finally:
            if p.poll() is None:p.kill();p.wait()
            for child in descendants:
                try:
                    if child.is_running():child.kill();child.wait(timeout=5)
                except psutil.NoSuchProcess:pass
            if p.stdout:p.stdout.close()

if __name__=='__main__':
    print(json.dumps({'status':'passed','scope':'Current test host, existing Python dependencies, loopback HTTP, no LLM or Docker; sum of process RSS includes shared pages and is not unique physical RAM.', 'profiles':[run(True),run(False)]},indent=2))
