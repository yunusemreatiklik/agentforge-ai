import os, sqlite3, json, time, uuid
from contextlib import contextmanager, closing

@contextmanager
def connect():
    url=os.getenv('DATABASE_URL','')
    if url:
        import psycopg
        with psycopg.connect(url) as c: yield c, '%s'
    else:
        with closing(sqlite3.connect(os.getenv('SQLITE_PATH','agentforge.db'),timeout=15)) as c:
            c.execute('PRAGMA synchronous=FULL')
            with c:
                yield c, '?'

def init():
    with connect() as (c,p):
        if p=="%s":c.execute("SELECT pg_advisory_xact_lock(741209)")
        if p=='?':
            # Local disk only: WAL permits concurrent readers during writes.
            # Retain FULL synchronous durability; do not trade safety for benchmark speed.
            if c.execute('PRAGMA journal_mode').fetchone()[0]!='wal':
                for attempt in range(20):
                    try:c.execute('PRAGMA journal_mode=WAL').fetchone();break
                    except sqlite3.OperationalError as exc:
                        if 'locked' not in str(exc).lower() or attempt==19:raise
                        time.sleep(.05)
        c.execute('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, payload TEXT NOT NULL, status TEXT NOT NULL, result TEXT, created DOUBLE PRECISION NOT NULL)')

def create(payload):
    key=str(uuid.uuid4())
    with connect() as (c,p): c.execute(f'INSERT INTO jobs VALUES ({p},{p},{p},{p},{p})',(key,json.dumps(payload),'queued',None,time.time()))
    return key

def get(key):
    with connect() as (c,p): row=c.execute(f'SELECT id,payload,status,result,created FROM jobs WHERE id={p}',(key,)).fetchone()
    if row: return dict(id=row[0],payload=json.loads(row[1]),status=row[2],result=json.loads(row[3]) if row[3] else None,created=row[4])

def finish(key,status,result):
    with connect() as (c,p):
        # Atomic terminal transition: the winning delivery alone creates an approval.
        if result.get('approval_required') and 'proposed_actions' in result:
            result={**result,'approval_id':str(uuid.uuid4())}
        count=c.execute(f'UPDATE jobs SET status={p},result={p} WHERE id={p} AND status={p}',(status,json.dumps(result),key,'queued')).rowcount
        if count and result.get('approval_id'):
            c.execute(f'INSERT INTO approvals VALUES ({p},{p},{p},{p},{p})',(result['approval_id'],json.dumps(result['proposed_actions']),'pending',None,time.time()))
        return bool(count)
