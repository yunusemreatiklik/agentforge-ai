import pytest

def test_health(client):
    assert client.get('/health').json()=={'status':'ok'}
    assert client.get('/ready').status_code==200
    assert 'AgentForge AI' in client.get('/').text

def test_run_metrics(client):
    assert client.post('/v1/run',json={'mode':'retail','prompt':'find product'}).json()['status']=='completed'
    assert 'agentforge_tasks_total' in client.get('/metrics').text

def test_auth(client,monkeypatch):
    monkeypatch.setenv('AGENTFORGE_API_KEY','test-key')
    payload={'mode':'retail','prompt':'find product'}
    assert client.post('/v1/run',json=payload).status_code==401
    assert client.post('/v1/run',json=payload,headers={'X-API-Key':'test-key'}).status_code==200

@pytest.mark.parametrize('body',[{}, {'mode':'invalid','prompt':'x'},{'mode':'retail','prompt':''},{'mode':'retail','prompt':'x','budget':0},{'mode':'retail','prompt':'x','firmness':11},{'mode':'retail','prompt':'x','unknown':1}])
def test_validation(client,body): assert client.post('/v1/run',json=body).status_code==422

def test_job_unavailable(client):
    assert client.post('/v1/jobs',json={'mode':'engineering','prompt':'check'}).status_code==503
    assert client.get('/v1/jobs/unknown').status_code==404

@pytest.mark.parametrize('fails',[False,True])
def test_job_publish(client,monkeypatch,fails):
    from agentforge import broker
    monkeypatch.setenv('RABBITMQ_URL','fake')
    async def publish(key):
        if fails: raise RuntimeError('test')
    monkeypatch.setattr(broker,'publish',publish)
    r=client.post('/v1/jobs',json={'mode':'engineering','prompt':'check'})
    assert r.status_code==202
    assert client.get('/v1/jobs/'+r.json()['id']).json()['status']=='queued'
