import json
import httpx
import pytest
from agentforge import llm, operations
from scripts.launch_local import environment

BAD_JSON = [
 b'{"mode":"retail","prompt":"x","budget":NaN}',
 b'{"mode":"retail","prompt":"x","budget":Infinity}',
 b'{"mode":"retail","prompt":"x","budget":1e999}',
 b'{"mode":"retail","prompt":"\\ud800"}',
 b'{"mode":"retail","prompt":"x","oops":"\\ud800"}',
 b'{"mode":"retail","prompt":"x","oops":NaN}',
 b'['*2000+b']'*2000,
 b'['*65+b'0'+b']'*65,
 b'{"mode":"retail","prompt":"x","prompt":"y"}',
 b'{"mode":"retail","prompt":"\xff"}',
 b'{"mode":"retail","prompt":',
]
@pytest.mark.parametrize('path',['/v1/run','/v1/jobs'])
@pytest.mark.parametrize('body',BAD_JSON)
def test_malformed_json_rejected(client,path,body):
    assert client.post(path,content=body,headers={'content-type':'application/json'}).status_code==400

@pytest.mark.parametrize('body',[{'mode':'retail','prompt':'Türkçe 😃'}, {'mode':'retail','prompt':'正常'}, {'mode':'retail','prompt':'x','budget':800}])
def test_valid_json_not_broken(client,body):
    assert client.post('/v1/run',json=body).status_code==200

def test_no_raw_input_validation_error(client):
    r=client.post('/v1/run',json={'mode':'retail','prompt':'x','private':'sensitive-demo-value'})
    assert r.status_code==422 and 'sensitive-demo-value' not in r.text

@pytest.mark.parametrize('host',['evil.example','127.0.0.1.evil.example','localhost.evil','127.0.0.2','127.0.0.1@evil.example'])
def test_local_host_rejection(client,monkeypatch,host):
    monkeypatch.setenv('AGENTFORGE_LOCAL_ONLY','1')
    assert client.get('/health',headers={'host':host}).status_code==400

@pytest.mark.parametrize('host',['localhost','127.0.0.1:8000','[::1]:8000'])
def test_valid_local_host(client,monkeypatch,host):
    monkeypatch.setenv('AGENTFORGE_LOCAL_ONLY','1')
    assert client.get('/health',headers={'host':host}).status_code==200

@pytest.mark.parametrize('origin',['https://evil.example','null','http://localhost:9999'])
def test_local_cross_origin_rejection(client,monkeypatch,origin):
    monkeypatch.setenv('AGENTFORGE_LOCAL_ONLY','1')
    r=client.post('/v1/run',json={'mode':'retail','prompt':'x'},headers={'host':'localhost:8000','origin':origin})
    assert r.status_code==403

def test_same_origin_and_native_client(client,monkeypatch):
    monkeypatch.setenv('AGENTFORGE_LOCAL_ONLY','1')
    for headers in [{'host':'localhost:8000','origin':'http://localhost:8000'},{'host':'localhost:8000'}]:
        assert client.post('/v1/run',json={'mode':'retail','prompt':'x'},headers=headers).status_code==200

def test_launcher_enables_local_security():
    assert environment({})['AGENTFORGE_LOCAL_ONLY']=='1'

def test_explicit_queue_disabled(client,monkeypatch):
    monkeypatch.setenv('QUEUE_BACKEND','disabled');monkeypatch.setenv('RABBITMQ_URL','fake')
    assert client.get('/v1/capabilities').json()['queue_backend']=='disabled'
    assert client.post('/v1/jobs',json={'mode':'retail','prompt':'x'}).status_code==503

@pytest.mark.parametrize('text',[[],['unexpected'],{},None,42,'','   ','\ud800'])
def test_malformed_llm_text_falls_back(monkeypatch,text):
    monkeypatch.setenv('GEMINI_API_KEY','fake')
    class Response:
        def raise_for_status(self):pass
        def json(self):return {'candidates':[{'content':{'parts':[{'text':text}]}}]}
    monkeypatch.setattr(llm.gemini.client(),'post',lambda *a,**kw:Response())
    assert llm.explain({})==('', 'fallback')

@pytest.mark.parametrize('bad_docs',[None,{},[{}],[{'id':'x','source':'demo-catalog:x','text':'x','score':float('nan')}],[{'id':'x','source':'demo-catalog:x','text':'x','score':2}],[{'id':'x','source':'demo-catalog:x','text':'\ud800','score':.5}],[{'id':'x','source':'untrusted:x','text':'x','score':.5}]])
def test_a2a_invalid_upstream_is_recoverable(client,monkeypatch,bad_docs):
    monkeypatch.setenv('A2A_KNOWLEDGE_URL','http://knowledge/a2a')
    class Response:
        def __init__(self,id):self.id=id
        def raise_for_status(self):pass
        def json(self):return {'id':self.id,'result':{'parts':[{'data':{'documents':bad_docs}}]}}
    monkeypatch.setattr(httpx,'post',lambda url,json,**kw:Response(json['id']))
    r=client.post('/v1/run',json={'mode':'retail','prompt':'x'})
    assert r.status_code==503 and r.headers['retry-after']=='5'
    assert client.get('/health').status_code==200

def test_dependency_outage_retries_and_recovers(client,monkeypatch):
    from agentforge import queue,runner,store
    monkeypatch.setenv('A2A_KNOWLEDGE_URL','http://knowledge/a2a');monkeypatch.setenv('QUEUE_BACKEND','local')
    def fail(*a,**kw):raise httpx.ConnectError('offline')
    monkeypatch.setattr(httpx,'post',fail)
    task={'mode':'retail','prompt':'x'}
    assert client.post('/v1/run',json=task).status_code==503
    key=client.post('/v1/jobs',json=task).json()['id']
    assert runner.process_job(key)=='retry'
    monkeypatch.delenv('A2A_KNOWLEDGE_URL')
    with store.connect() as (c,p):c.execute(f'UPDATE job_queue SET available=0 WHERE id={p}',(key,))
    assert runner.process_job(key)=='completed'
    assert client.get('/v1/jobs/'+key).json()['progress']['attempts']==2

def test_mcp_unavailable_error(client,monkeypatch):
    from agentforge import mcp_client
    async def fail(*a,**kw):raise TimeoutError()
    monkeypatch.setattr(mcp_client,'call',fail);monkeypatch.setenv('MCP_ENABLED','1')
    assert client.post('/v1/run',json={'mode':'retail','prompt':'x'}).status_code==503

@pytest.mark.parametrize('value',[{},None,[],{'status':'success','data':{'result':[{'value':[1,1.5]}]}}])
def test_prometheus_invalid_response_falls_back(monkeypatch,value):
    monkeypatch.setenv('PROMETHEUS_URL','http://prometheus')
    class Response:
        def raise_for_status(self):pass
        def json(self):return value
    class Client:
        def __init__(self,**kw):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def get(self,*a,**kw):return Response()
    monkeypatch.setattr(httpx,'Client',Client)
    assert operations.snapshot()=={'source':'Prometheus unavailable','metrics':{}}
