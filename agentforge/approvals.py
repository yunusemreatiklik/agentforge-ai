"""Durable human decision audit. Approval never executes an infrastructure mutation."""
import time,uuid,json,os
from contextlib import nullcontext
from threading import Lock

# SQLite serializes writes. Queue local inserts before opening competing connections.
_local_insert = Lock()
from agentforge.store import connect
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
class Decision(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    decision:Literal['approved','rejected']
    reviewer:str=Field(min_length=1,max_length=100)
    reason:str=Field(min_length=1,max_length=500)
def init():
    with connect() as (c,p):
        if p=='%s':c.execute('SELECT pg_advisory_xact_lock(741209)')
        c.execute('CREATE TABLE IF NOT EXISTS approvals (id TEXT PRIMARY KEY, actions TEXT NOT NULL, status TEXT NOT NULL, decision TEXT, created DOUBLE PRECISION NOT NULL)')
def create(actions):
    key=str(uuid.uuid4())
    with (nullcontext() if os.getenv('DATABASE_URL') else _local_insert), connect() as (c,p):
        c.execute(f'INSERT INTO approvals VALUES ({p},{p},{p},{p},{p})',(key,json.dumps(actions),'pending',None,time.time()))
    return key
def get(key):
    with connect() as (c,p):r=c.execute(f'SELECT id,actions,status,decision,created FROM approvals WHERE id={p}',(key,)).fetchone()
    if r:return dict(id=r[0],actions=json.loads(r[1]),status=r[2],decision=json.loads(r[3]) if r[3] else None,created=r[4],executed=False)
def decide(key,decision):
    with connect() as (c,p):
        count=c.execute(f'UPDATE approvals SET status={p},decision={p} WHERE id={p} AND status={p}',(decision.decision,json.dumps({**decision.model_dump(),'timestamp':time.time()}),key,'pending')).rowcount
    return get(key) if count else None
