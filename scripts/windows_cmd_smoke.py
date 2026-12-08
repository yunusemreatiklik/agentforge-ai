import json,os,sys,time,subprocess,tempfile,socket
from pathlib import Path
import psutil,httpx
def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
reports=[]
for cmd,mode in [('START_FAST.cmd','local'),('START_LIGHT.cmd','disabled')]:
    with tempfile.TemporaryDirectory() as tmp:
        a,w=port(),port()
        args=[str(Path(os.environ['SystemRoot'])/'System32/cmd.exe'),'/d','/c',cmd,'-NoBrowser','-Port',str(a),'-WorkerMetricsPort',str(w),'-Database',str(Path(tmp)/'db')]
        env=dict(os.environ,AGENTFORGE_NO_PAUSE='1')
        p=subprocess.Popen(args,env=env,stdout=sys.stderr,stderr=sys.stderr)
        children=[]
        try:
            with httpx.Client(base_url=f'http://127.0.0.1:{a}',trust_env=False) as client:
                for i in range(300):
                    if p.poll() is not None:raise RuntimeError('CMD exited early')
                    try:
                        if client.get('/ready').is_success:
                            if mode=='disabled' or httpx.get(f'http://127.0.0.1:{w}/metrics').is_success:break
                    except httpx.HTTPError:pass
                    time.sleep(.2)
                else:raise TimeoutError()
                caps=client.get('/v1/capabilities').json()
                assert caps['queue_backend']==mode and not caps['llm_configured']
                result=client.post('/v1/run',json={'prompt':'Find mattress','mode':'retail'}).json()
                assert result['status']=='completed'
            children=psutil.Process(p.pid).children(recursive=True)
            target=a if mode=='disabled' else w
            owner=next(ch for ch in children if any(c.status=='LISTEN' and c.laddr.port==target for c in ch.net_connections(kind='tcp')))
            owner.kill()
            assert p.wait(timeout=15)==1
            _,alive=psutil.wait_procs(children,timeout=5)
            assert not alive
            reports.append({'entry':cmd,'queue':mode,'direct_result':'completed','intentional_child_failure_exit':1,'surviving_children':0})
        finally:
            if p.poll() is None:
                for ch in reversed(psutil.Process(p.pid).children(recursive=True)):
                    try: ch.kill()
                    except psutil.NoSuchProcess:pass
                p.kill();p.wait()
print(json.dumps(reports,indent=2))
