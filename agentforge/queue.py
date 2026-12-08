"""Durable job admission, transactional outbox and fenced worker leases.
At-least-once delivery; no claim of exactly-once computation. The database is
source of truth. Unpublished and lost messages are periodically redispatched.
"""
import hashlib
import json
import time
import uuid
from agentforge.store import connect

MAX_ATTEMPTS = 3
LEASE_SECONDS = 300
REDISPATCH_SECONDS = 60
TERMINAL = {'completed', 'blocked', 'failed'}

class Conflict(Exception):
    pass

def init():
    with connect() as (c,p):
        if p == '%s': c.execute('SELECT pg_advisory_xact_lock(741209)')
        c.execute('''CREATE TABLE IF NOT EXISTS job_queue (
            id TEXT PRIMARY KEY, idem TEXT UNIQUE, fingerprint TEXT NOT NULL,
            attempts INTEGER NOT NULL, available DOUBLE PRECISION NOT NULL,
            lease_token TEXT, lease_until DOUBLE PRECISION NOT NULL,
            dispatch_after DOUBLE PRECISION NOT NULL)''')
        c.execute('CREATE INDEX IF NOT EXISTS queue_due_idx ON job_queue(available,dispatch_after,lease_until)')

def submit(payload, idem=None):
    raw=json.dumps(payload, sort_keys=True, separators=(',',':'), ensure_ascii=False)
    digest=hashlib.sha256(raw.encode()).hexdigest()
    key=str(uuid.uuid4()); now=time.time()
    with connect() as (c,p):
        # Unique idempotency key and job/outbox are written in one transaction.
        count=c.execute(f'''INSERT INTO job_queue VALUES ({','.join([p]*8)})
            ON CONFLICT(idem) DO NOTHING''',(key,idem,digest,0,now,None,0,now)).rowcount
        if not count:
            row=c.execute(f'SELECT id,fingerprint FROM job_queue WHERE idem={p}',(idem,)).fetchone()
            if row[1]!=digest: raise Conflict('Idempotency key already used for a different payload')
            return row[0],False
        c.execute(f'INSERT INTO jobs VALUES ({p},{p},{p},{p},{p})',(key,raw,'queued',None,now))
    return key,True

def due(limit=100, *, dispatch=False):
    now=time.time()
    with connect() as (c,p):
        extra=f' AND q.dispatch_after<={p}' if dispatch else ''
        args=(now,now,now,limit) if dispatch else (now,now,limit)
        rows=c.execute(f'''SELECT q.id FROM job_queue q JOIN jobs j ON j.id=q.id
            WHERE j.status='queued' AND q.available<={p} AND q.lease_until<={p}{extra}
            ORDER BY q.available,q.id LIMIT {p}''',args).fetchall()
    return [r[0] for r in rows]

def reserve_dispatch(key):
    now=time.time()
    with connect() as (c,p):
        return bool(c.execute(f'''UPDATE job_queue SET dispatch_after={p} WHERE id={p}
            AND dispatch_after<={p} AND available<={p} AND lease_until<={p}
            AND EXISTS (SELECT 1 FROM jobs WHERE jobs.id=job_queue.id AND jobs.status='queued')''',
            (now+REDISPATCH_SECONDS,key,now,now,now)).rowcount)

def dispatch_failed(key):
    with connect() as (c,p):
        c.execute(f'UPDATE job_queue SET dispatch_after={p} WHERE id={p}',(time.time()+5,key))

def claim(key):
    now=time.time(); token=str(uuid.uuid4())
    with connect() as (c,p):
        count=c.execute(f'''UPDATE job_queue SET lease_token={p},lease_until={p},attempts=attempts+1
            WHERE id={p} AND available<={p} AND lease_until<={p}
            AND EXISTS (SELECT 1 FROM jobs WHERE jobs.id=job_queue.id AND jobs.status='queued')''',
            (token,now+LEASE_SECONDS,key,now,now)).rowcount
        if not count: return None
        attempts=c.execute(f'SELECT attempts FROM job_queue WHERE id={p}',(key,)).fetchone()[0]
        payload=c.execute(f'SELECT payload FROM jobs WHERE id={p}',(key,)).fetchone()[0]
        return token,attempts,json.loads(payload)

def finish(key,token,status,result):
    if status not in TERMINAL: raise ValueError('Not a terminal status')
    with connect() as (c,p):
        # Fencing: only the current, unexpired lease owner may commit results.
        count=c.execute(f'''UPDATE job_queue SET lease_token=NULL,lease_until=0 WHERE id={p}
            AND lease_token={p} AND lease_until>{p}''',(key,token,time.time())).rowcount
        if not count: return False
        result=dict(result)
        if result.get('approval_required') and 'proposed_actions' in result:
            result['approval_id']=str(uuid.uuid4())
        count=c.execute(f"UPDATE jobs SET status={p},result={p} WHERE id={p} AND status='queued'",(status,json.dumps(result),key)).rowcount
        if count and result.get('approval_id'):
            c.execute(f'INSERT INTO approvals VALUES ({p},{p},{p},{p},{p})',(result['approval_id'],json.dumps(result['proposed_actions']),'pending',None,time.time()))
        return bool(count)

def retry(key,token,attempt):
    now=time.time(); available=now+min(30,2**attempt)
    with connect() as (c,p):
        return bool(c.execute(f'''UPDATE job_queue SET lease_token=NULL,lease_until=0,available={p},dispatch_after={p}
            WHERE id={p} AND lease_token={p} AND lease_until>{p}''',(available,available,key,token,now)).rowcount)

def progress(key):
    with connect() as (c,p):
        row=c.execute(f'SELECT attempts,lease_until,available FROM job_queue WHERE id={p}',(key,)).fetchone()
    if row: return {'attempts':row[0],'active':row[1]>time.time(),'available_at':row[2]}


def job_status(key):
    """One read transaction and no decoding of the original request payload."""
    with connect() as (c,p):
        row=c.execute(f"""SELECT j.id,j.status,j.result,j.created,q.attempts,q.lease_until,q.available
            FROM jobs j LEFT JOIN job_queue q ON q.id=j.id WHERE j.id={p}""",(key,)).fetchone()
    if row is None:return None
    return {'id':row[0],'status':row[1],'result':json.loads(row[2]) if row[2] else None,'created':row[3],
            'progress':{'attempts':row[4],'active':row[5]>time.time(),'available_at':row[6]} if row[4] is not None else None}
