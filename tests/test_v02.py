import pytest, importlib.util, json, httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from agentforge.rag import retrieve,embed
from agentforge.a2a import router,remote_retrieve
from agentforge.workflow import run_task
from agentforge.models import Task
from agentforge import limits
@pytest.mark.parametrize('query,expected',[('queue backlog','runbook-queue'),('high latency','runbook-latency'),('catalog unavailable','runbook-catalog'),('cool gel balance','cool-gel'),('studio classic pocket','classic-pocket'),('cloud memory foam','cloud-foam'),('firm hybrid','firm-hybrid')])
def test_retrieval(query,expected): assert retrieve(query)[0]['id']==expected
@pytest.mark.parametrize('query',['','!','  ','...'])
def test_empty(query):assert retrieve(query)==[]
@pytest.mark.parametrize('k',[0,11,-1])
def test_invalid_k(k):
    with pytest.raises(ValueError):retrieve('test',k)
def test_embedding():assert sum(x*x for x in embed('hello world'))==pytest.approx(1)
def test_a2a():
    app=FastAPI();app.include_router(router)
    with TestClient(app) as c:
        card=c.get('/.well-known/agent-card.json').json();assert card['protocolVersion']=='0.3.0'
        r=c.post('/a2a',json={'jsonrpc':'2.0','id':1,'method':'message/send','params':{'message':{'role':'user','kind':'message','messageId':'test','parts':[{'kind':'text','text':'queue backlog'}]}}}).json()
        assert r['result']['parts'][0]['data']['documents'][0]['id']=='runbook-queue'
@pytest.mark.parametrize('body,code',[({},-32600),({'jsonrpc':'2.0','id':1,'method':'tasks/get'},-32601),({'jsonrpc':'2.0','id':1,'method':'message/send'},-32602)])
def test_rpc_errors(body,code):
    app=FastAPI();app.include_router(router)
    with TestClient(app) as c:assert c.post('/a2a',json=body).json()['error']['code']==code
def test_a2a_client(monkeypatch):
    monkeypatch.setenv('A2A_KNOWLEDGE_URL','http://knowledge/a2a')
    def post(url,json,**kw):return httpx.Response(200,request=httpx.Request('POST',url),json={'id':json['id'],'result':{'parts':[{'data':{'documents':retrieve('queue backlog')}}]}})
    monkeypatch.setattr(httpx,'post',post);assert remote_retrieve('queue backlog')[0]['id']=='runbook-queue'
def test_knowledge_api(client):
    assert client.get('/v1/knowledge?q=queue%20backlog').json()[0]['id']=='runbook-queue'
    assert client.get('/v1/knowledge?q=a&k=99').status_code==422
@pytest.mark.parametrize('decision',['approved','rejected'])
def test_approval(client,decision):
    result=client.post('/v1/run',json={'mode':'engineering','prompt':'inspect','incident':'queue_backlog'}).json();key=result['approval_id']
    assert client.get('/v1/approvals/'+key).json()['status']=='pending'
    body={'decision':decision,'reviewer':'demo reviewer','reason':'reviewed'}
    r=client.post('/v1/approvals/'+key,json=body).json();assert r['status']==decision and r['executed'] is False
    assert client.post('/v1/approvals/'+key,json=body).status_code==409
    assert client.get('/v1/approvals/not-found').status_code==404
def test_rate_limit(client,monkeypatch):
    limits._hits.clear();monkeypatch.setenv('REQUESTS_PER_MINUTE','2')
    for _ in range(2):assert client.get('/v1/knowledge?q=queue').status_code==200
    assert client.get('/v1/knowledge?q=queue').status_code==429
    limits._hits.clear()
@pytest.mark.skipif(importlib.util.find_spec('mcp') is None,reason='MCP optional dependency not installed')
def test_mcp_live():
    from agentforge.mcp_client import invoke
    assert invoke('search_knowledge',{'query':'queue backlog'})[0]['id']=='runbook-queue'
    assert invoke('recommend_products',{'budget':800})[0]['id']=='cool-gel'
    assert invoke('incident_runbook',{'incident':'queue_backlog'})['approval_required']

def test_live_metrics_not_configured(client):
    assert client.get('/v1/operations').json()=={'source':'not configured','metrics':{}}

def test_live_metrics_mock(monkeypatch):
    from agentforge.operations import snapshot,QUERIES
    monkeypatch.setenv('PROMETHEUS_URL','http://prometheus:9090')
    class C:
        def __init__(self,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def get(self,path,params):
            assert path=='/api/v1/query' and params['query'] in QUERIES.values()
            return httpx.Response(200,request=httpx.Request('GET','http://prometheus'),json={'status':'success','data':{'result':[{'value':[1,'2']}]}})
    monkeypatch.setattr(httpx,'Client',C);assert snapshot()=={'source':'live Prometheus','metrics':{k:'2' for k in QUERIES}}

def test_llm_roles(monkeypatch):
    from agentforge import llm
    monkeypatch.setenv('LLM_AGENT_MODE','1');monkeypatch.setattr(llm,'explain',lambda data:('advice','mock'))
    r=run_task(Task(mode='retail',prompt='recommend'))
    assert r['business_advice']['provider']=='mock' and r['qa_advice']['unverified_advice']=='advice'
    with pytest.raises(ValueError):llm.agent_advice('shell',{})

def test_mcp_allowlist():
    import asyncio
    from agentforge.mcp_client import call
    with pytest.raises(ValueError):asyncio.run(call('shell',{}))

def test_regression():
    from scripts.evaluate import evaluate
    result=evaluate();assert result['passed']==result['total']==64

def test_manifests():
    import yaml
    from pathlib import Path
    docs=list(yaml.safe_load_all(Path('infra/k8s/demo-stack.yaml').read_text()))
    services={d['metadata']['name'] for d in docs if d['kind']=='Service'}
    assert services=={'db','rabbit','redis','knowledge','jaeger','mlflow','api','worker','prometheus','grafana'}
    assert Path('infra/k8s/demo-stack.yaml').read_text()==Path('infra/helm/agentforge/templates/stack.yaml').read_text()

def test_atomic_job_approval():
    from agentforge import store,approvals
    store.init();approvals.init();key=store.create({'mode':'engineering'})
    result={'approval_required':True,'proposed_actions':['Inspect logs']}
    assert store.finish(key,'completed',result)
    assert not store.finish(key,'completed',result)
    approval_id=store.get(key)['result']['approval_id']
    assert approvals.get(approval_id)['status']=='pending'
    with store.connect() as (c,p):assert c.execute('SELECT COUNT(*) FROM approvals').fetchone()[0]==1
