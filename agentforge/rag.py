"""Reproducible lexical feature-hash retrieval; optional pgvector backend.
No neural embedding claims. Corpus is curated, synthetic and read-only.
"""
import hashlib, math, re, json, os
from collections import Counter
from agentforge.catalog import PRODUCTS
from agentforge.store import connect
DIM=256
DOCS=[{'id':p['id'],'source':'demo-catalog:'+p['id'],'text':f"{p['name']} mattress price GBP {p['price']} firmness {p['firmness']} cooling {p['cooling']} motion isolation {p['motion']} support {p['support']} pressure relief {p['pressure']}"} for p in PRODUCTS]+[
 {'id':'runbook-catalog','source':'demo-runbook:catalog','text':'Catalog unavailable dependency health timeout check recent deployment contract tests recovery.'},
 {'id':'runbook-latency','source':'demo-runbook:latency','text':'High latency inspect p95 request duration distributed traces dependency latency controlled load test.'},
 {'id':'runbook-queue','source':'demo-runbook:queue','text':'Queue backlog inspect RabbitMQ depth consumer acknowledgement retries worker scaling human approval.'}]
def token_index(token):
    return int.from_bytes(hashlib.sha256(token.encode()).digest()[:4],'big')%DIM

def sparse_embed(text):
    counts=Counter(token_index(token) for token in re.findall(r'\w+',text.lower()))
    norm=math.sqrt(sum(x*x for x in counts.values())) or 1
    return {i:counts[i]/norm for i in sorted(counts)}

def embed(text):
    sparse=sparse_embed(text)
    return [sparse.get(i,0.0) for i in range(DIM)]

# Immutable local corpus, computed once. Never cache user prompts or responses.
_INDEX=tuple((d,tuple(sparse_embed(d['text']).items())) for d in DOCS)
def init():
    if not os.getenv('DATABASE_URL'): return
    with connect() as (c,p):
        if p=="%s":c.execute("SELECT pg_advisory_xact_lock(741209)")
        c.execute('CREATE EXTENSION IF NOT EXISTS vector')
        c.execute(f'CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, source TEXT NOT NULL, body TEXT NOT NULL, embedding vector({DIM}) NOT NULL)')
        for d in DOCS:
            c.execute('INSERT INTO documents VALUES (%s,%s,%s,%s::vector) ON CONFLICT (id) DO UPDATE SET source=EXCLUDED.source, body=EXCLUDED.body, embedding=EXCLUDED.embedding',(d['id'],d['source'],d['text'],json.dumps(embed(d['text']))))
def retrieve(query,k=3):
    if not 1<=k<=10: raise ValueError('k must be 1..10')
    q=sparse_embed(query)
    if not q: return []
    if os.getenv('DATABASE_URL'):
        v=[q.get(i,0.0) for i in range(DIM)]
        with connect() as (c,p):
            rows=c.execute('SELECT id,source,body,1-(embedding <=> %s::vector) AS score FROM documents ORDER BY embedding <=> %s::vector,id LIMIT %s',(json.dumps(v),json.dumps(v),k)).fetchall()
        return [dict(id=i,source=s,text=t,score=round(float(score),6)) for i,s,t,score in rows if score>0]
    rows=[{**d,'score':round(sum(q.get(i,0.0)*w for i,w in entries),6)} for d,entries in _INDEX]
    return sorted((r for r in rows if r['score']>0),key=lambda r:(-r['score'],r['id']))[:k]
