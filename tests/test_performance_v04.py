import math,hashlib,re,random
import pytest
from agentforge import rag,store,queue,approvals,local_worker
from agentforge.models import Task
from agentforge.runner import process_job

def reference_embed(text):
    v=[0.0]*rag.DIM
    for token in re.findall(r'\w+',text.lower()):
        i=int.from_bytes(hashlib.sha256(token.encode()).digest()[:4],'big')%rag.DIM
        v[i]+=1
    n=math.sqrt(sum(x*x for x in v)) or 1
    return [x/n for x in v]

def reference(query,k):
    v=reference_embed(query)
    rows=[{**d,'score':round(sum(a*b for a,b in zip(v,reference_embed(d['text']))),6)} for d in rag.DOCS]
    return sorted((r for r in rows if r['score']>0),key=lambda r:(-r['score'],r['id']))[:k]

@pytest.mark.parametrize('query',['queue backlog','high latency','cooling mattress','', '!!!','Türkçe yumuşak yatak','a '*1000,'firm hybrid cloud foam','pressure pressure support'])
def test_exact_reference(query):
    assert rag.embed(query)==reference_embed(query)
    for k in (1,3,7,10):assert rag.retrieve(query,k)==reference(query,k)

def test_random_reference():
    rng=random.Random(44);tokens='cooling mattress queue backlog latency pressure support foam random unknown'.split()
    for _ in range(100):
        query=' '.join(rng.choices(tokens,k=rng.randint(1,25)))
        assert rag.retrieve(query,7)==reference(query,7)

def test_results_are_not_shared_mutable_state():
    row=rag.retrieve('queue backlog');row[0]['text']='modified'
    assert rag.retrieve('queue backlog')[0]['text']!='modified'

def test_wal_preserves_full_sync():
    store.init()
    with store.connect() as (c,p):
        assert c.execute('PRAGMA journal_mode').fetchone()[0]=='wal'
        assert c.execute('PRAGMA synchronous').fetchone()[0]>=2

def test_job_status_join():
    store.init();approvals.init();queue.init()
    key,_=queue.submit(Task(mode='engineering',prompt='inspect').model_dump())
    assert queue.job_status(key)['progress']['attempts']==0
    assert process_job(key)=='completed'
    r=queue.job_status(key);assert r['status']=='completed' and r['progress']['attempts']==1 and 'payload' not in r
    assert queue.job_status('missing') is None
    old=store.create({'mode':'retail'});assert queue.job_status(old)['progress'] is None

@pytest.mark.parametrize('value,expected',[('1',1),('2',2),('8',8),('100',8),('0',1)])
def test_bounded_parallelism(monkeypatch,value,expected):
    monkeypatch.setenv('LOCAL_WORKER_THREADS',value);assert local_worker.parallelism()==expected

def test_adaptive_polling():
    idle=.025
    for _ in range(30):idle=local_worker.poll_delay(idle,False)
    assert idle==.25 and local_worker.poll_delay(idle,True)==.025
