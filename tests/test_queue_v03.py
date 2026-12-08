import concurrent.futures
import time
import pytest
from agentforge import queue,store,approvals,runner,broker
from agentforge.models import Task

PAYLOAD=Task(mode='engineering',prompt='investigate',incident='queue_backlog').model_dump()

def initialize():
    store.init();approvals.init();queue.init()

def test_concurrent_idempotency():
    initialize()
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        result=list(pool.map(lambda _:queue.submit(PAYLOAD,'same-key'),range(24)))
    assert len({key for key,created in result})==1
    assert sum(created for key,created in result)==1
    assert len(queue.due())==1

def test_concurrent_claim_and_finish():
    initialize();key,_=queue.submit(PAYLOAD)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        claims=list(pool.map(lambda _:queue.claim(key),range(24)))
    winning=[x for x in claims if x]
    assert len(winning)==1
    token,attempt,payload=winning[0]
    assert attempt==1 and payload==PAYLOAD
    result={'status':'completed','approval_required':True,'proposed_actions':['Review backlog']}
    assert not queue.finish(key,'wrong-token','completed',result)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        commits=list(pool.map(lambda _:queue.finish(key,token,'completed',result),range(24)))
    assert sum(commits)==1
    assert store.get(key)['status']=='completed'
    assert approvals.get(store.get(key)['result']['approval_id'])['status']=='pending'
    with store.connect() as (c,p):assert c.execute('SELECT COUNT(*) FROM approvals').fetchone()[0]==1
    assert not queue.claim(key) and key not in queue.due()

def test_expired_worker_fenced(monkeypatch):
    initialize();key,_=queue.submit(PAYLOAD)
    old,_,_=queue.claim(key)
    with store.connect() as (c,p):c.execute(f'UPDATE job_queue SET lease_until=0 WHERE id={p}',(key,))
    assert not queue.finish(key,old,'completed',{})
    new,attempt,_=queue.claim(key)
    assert old!=new and attempt==2
    monkeypatch.setattr(queue,'LEASE_SECONDS',300)
    assert not queue.finish(key,old,'completed',{})
    assert queue.finish(key,new,'completed',{})

def test_outbox_recovery(monkeypatch):
    initialize();key,_=queue.submit(PAYLOAD)
    assert queue.due(dispatch=True)==[key]
    assert queue.reserve_dispatch(key)
    assert not queue.reserve_dispatch(key) and not queue.due(dispatch=True)
    queue.dispatch_failed(key)
    with store.connect() as (c,p):c.execute(f'UPDATE job_queue SET dispatch_after=0 WHERE id={p}',(key,))
    assert queue.due(dispatch=True)==[key]
    assert queue.reserve_dispatch(key)

def test_retry_and_exhaustion(monkeypatch):
    initialize();key,_=queue.submit(PAYLOAD)
    def failure(task):raise RuntimeError('simulated unavailable')
    monkeypatch.setattr(runner,'run_task',failure)
    for i in range(3):
        assert runner.process_job(key)==('retry' if i<2 else 'failed')
        if i<2:
            assert queue.due()==[]
            with store.connect() as (c,p):c.execute(f'UPDATE job_queue SET available=0 WHERE id={p}',(key,))
    assert store.get(key)['result']['error']=='Worker exhausted retries'
    assert runner.process_job(key)=='ignored'

def test_retry_recovers(monkeypatch):
    initialize();key,_=queue.submit(PAYLOAD)
    original=runner.run_task
    monkeypatch.setattr(runner,'run_task',lambda task:(_ for _ in ()).throw(RuntimeError('temporary')))
    assert runner.process_job(key)=='retry'
    with store.connect() as (c,p):c.execute(f'UPDATE job_queue SET available=0 WHERE id={p}',(key,))
    monkeypatch.setattr(runner,'run_task',original)
    assert runner.process_job(key)=='completed'
    assert queue.progress(key)['attempts']==2

def test_local_api_idempotency(client,monkeypatch):
    monkeypatch.setenv('QUEUE_BACKEND','local')
    h={'Idempotency-Key':'retry-safe'}
    r=client.post('/v1/jobs',json=PAYLOAD,headers=h);assert r.status_code==202
    key=r.json()['id'];assert not r.json()['reused']
    r=client.post('/v1/jobs',json=PAYLOAD,headers=h);assert r.json()['reused'] and r.json()['id']==key
    assert client.post('/v1/jobs',json={**PAYLOAD,'prompt':'different'},headers=h).status_code==409
    assert client.post('/v1/jobs',json=PAYLOAD,headers={'Idempotency-Key':' '}).status_code==422
    assert runner.process_job(key)=='completed'
    assert client.get('/v1/jobs/'+key).json()['progress']['attempts']==1

def test_broker_failure_keeps_durable_job(client,monkeypatch):
    monkeypatch.setenv('RABBITMQ_URL','fake')
    async def fail(key):raise RuntimeError('broker unavailable')
    monkeypatch.setattr(broker,'publish',fail)
    r=client.post('/v1/jobs',json=PAYLOAD,headers={'Idempotency-Key':'outbox'})
    assert r.status_code==202
    key=r.json()['id'];assert store.get(key)['status']=='queued'
    assert runner.process_job(key)=='completed'

def test_retry_conflict_and_no_key():
    initialize();a,_=queue.submit(PAYLOAD);b,_=queue.submit(PAYLOAD);assert a!=b
    queue.submit(PAYLOAD,'same')
    with pytest.raises(queue.Conflict):queue.submit({**PAYLOAD,'prompt':'changed'},'same')

def test_exhausted_crash_leases(monkeypatch):
    initialize();key,_=queue.submit(PAYLOAD)
    for i in range(queue.MAX_ATTEMPTS):
        assert queue.claim(key)[1]==i+1
        with store.connect() as (c,p):c.execute(f'UPDATE job_queue SET lease_until=0 WHERE id={p}',(key,))
    assert runner.process_job(key)=='failed'
    assert 'lease expired' in store.get(key)['result']['error']
