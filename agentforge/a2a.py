"""Narrow A2A v0.3 JSON-RPC message/send subset, no task persistence/streaming."""
import os,uuid,httpx,json,math
from agentforge.errors import DependencyError
from fastapi import APIRouter,Request
from agentforge.rag import retrieve
from agentforge.http_security import SecurityMiddleware
router=APIRouter()
@router.get('/.well-known/agent-card.json')
def card(request:Request):
    return {'protocolVersion':'0.3.0','name':'AgentForge Knowledge Agent','description':'Read-only curated demo retrieval','url':os.getenv('A2A_PUBLIC_URL',str(request.base_url).rstrip('/')+'/a2a'),'preferredTransport':'JSONRPC','version':'0.3.0','capabilities':{'streaming':False,'pushNotifications':False,'stateTransitionHistory':False},'defaultInputModes':['text/plain'],'defaultOutputModes':['application/json'],'skills':[{'id':'retrieve','name':'Retrieve knowledge','description':'Search synthetic catalog and runbooks','tags':['retrieval'],'examples':['queue backlog']}]}
@router.post('/a2a')
def rpc(body:dict):
    rid=body.get('id')
    def err(code,msg):return {'jsonrpc':'2.0','id':rid,'error':{'code':code,'message':msg}}
    if body.get('jsonrpc')!='2.0' or isinstance(rid,bool) or not isinstance(rid,(str,int)): return err(-32600,'Invalid request')
    if body.get('method')!='message/send': return err(-32601,'Method not found')
    try:
        m=body['params']['message']; parts=m['parts']
        if m['role']!='user' or m['kind']!='message' or not isinstance(m['messageId'],str) or not m['messageId'] or not isinstance(parts,list): raise ValueError()
        q=' '.join(p['text'] for p in parts if p['kind']=='text')
        if not 1<=len(q)<=2000:raise ValueError()
    except (KeyError,TypeError,ValueError):return err(-32602,'Invalid params')
    return {'jsonrpc':'2.0','id':rid,'result':{'kind':'message','messageId':str(uuid.uuid4()),'role':'agent','parts':[{'kind':'data','data':{'documents':retrieve(q)}}]}}
def remote_retrieve(query):
    query=query[:2000]
    url=os.getenv('A2A_KNOWLEDGE_URL')
    if not url: return retrieve(query)
    rid=str(uuid.uuid4())
    from opentelemetry.propagate import inject
    headers={};inject(headers)
    try:
        r=httpx.post(url,headers=headers,json={'jsonrpc':'2.0','id':rid,'method':'message/send','params':{'message':{'kind':'message','messageId':rid,'role':'user','parts':[{'kind':'text','text':query}]}}},timeout=10,follow_redirects=False)
        r.raise_for_status(); data=r.json()
        if data.get('id')!=rid or 'error' in data: raise ValueError('A2A response invalid')
        docs=data['result']['parts'][0]['data']['documents']
        if not isinstance(docs,list) or len(docs)>10:raise ValueError('A2A evidence invalid')
        validated=[]
        for d in docs:
            if not isinstance(d,dict):raise ValueError('Invalid document')
            doc={k:d[k] for k in ('id','source','text','score')}
            if any(not isinstance(doc[k],str) or not doc[k] or len(doc[k])>limit for k,limit in [('id',128),('source',256),('text',8000)]):raise ValueError('Invalid document fields')
            if not doc['source'].startswith(('demo-catalog:','demo-runbook:')):raise ValueError('Invalid source')
            for k in ('id','source','text'):doc[k].encode('utf-8',errors='strict')
            score=doc['score']
            if isinstance(score,bool) or not isinstance(score,(float,int)) or not math.isfinite(score) or not 0<=score<=1:raise ValueError('Invalid score')
            validated.append(doc)
        return validated
    except (httpx.HTTPError,ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError,RecursionError) as exc:
        raise DependencyError('Knowledge agent unavailable or invalid response') from exc
if __name__=='__main__':
    import uvicorn
    from fastapi import FastAPI
    app=FastAPI();app.add_middleware(SecurityMiddleware);app.include_router(router)
    from agentforge.rag import init
    init();uvicorn.run(app,host='0.0.0.0',port=8002)
