import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from agentforge.a2a import router

PAYLOAD={'mode':'engineering','prompt':'inspect','incident':'queue_backlog'}

def test_body_limit(client):
    assert client.post('/v1/run',content=b'x'*32769,headers={'content-type':'application/json'}).status_code==413
    assert client.post('/v1/run',json=PAYLOAD).status_code==200

def test_chunked_body_limit(client):
    def chunks():
        yield b'x'*20000;yield b'x'*20000
    assert client.post('/v1/run',content=chunks(),headers={'content-type':'application/json'}).status_code==413

def test_security_headers_and_script(client):
    r=client.get('/');assert r.headers['x-frame-options']=='DENY' and "script-src 'self'" in r.headers['content-security-policy']
    assert '/dashboard.js' in r.text and '<script>' not in r.text
    assert client.get('/dashboard.js').status_code==200

def test_separate_reviewer_authority(client,monkeypatch):
    monkeypatch.setenv('AGENTFORGE_API_KEY','run-key');monkeypatch.setenv('AGENTFORGE_REVIEW_KEY','review-key')
    h={'X-API-Key':'run-key'};res=client.post('/v1/run',json=PAYLOAD,headers=h).json();path='/v1/approvals/'+res['approval_id'];body={'decision':'approved','reviewer':'demo','reason':'reviewed'}
    assert client.post(path,json=body,headers=h).status_code==403
    assert client.get(path,headers=h).json()['status']=='pending'
    assert client.post(path,json=body,headers={'X-Review-Key':'review-key'}).status_code==401
    assert client.post(path,json=body,headers={**h,'X-Review-Key':'review-key'}).json()['executed'] is False

def test_capabilities(client,monkeypatch):
    assert client.get('/v1/capabilities').json()['queue_backend']=='disabled'
    monkeypatch.setenv('QUEUE_BACKEND','local');r=client.get('/v1/capabilities').json();assert r['queue_backend']=='local' and r['version']=='0.7.0' and r['infrastructure_mutations'] is False

@pytest.mark.parametrize('bad',[None,5,{},'text'])
def test_a2a_invalid_parts(bad):
    app=FastAPI();app.include_router(router)
    with TestClient(app) as c:
        body={'jsonrpc':'2.0','id':1,'method':'message/send','params':{'message':{'role':'user','kind':'message','messageId':'x','parts':bad}}}
        assert c.post('/a2a',json=body).json()['error']['code']==-32602
