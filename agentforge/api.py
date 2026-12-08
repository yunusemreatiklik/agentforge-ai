import os, secrets, asyncio
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.responses import FileResponse, Response, JSONResponse
from fastapi.exceptions import RequestValidationError
from prometheus_client import generate_latest,CONTENT_TYPE_LATEST
from agentforge import store, broker, queue
from agentforge.models import Task
from agentforge.workflow import run_task
from agentforge import rag, limits, approvals
from agentforge.telemetry import configure,span
from agentforge.operations import snapshot
from agentforge.http_security import SecurityMiddleware
from agentforge.errors import DependencyError

@asynccontextmanager
async def lifespan(app):
    store.init()
    approvals.init()
    rag.init()
    queue.init()
    configure()
    yield
app=FastAPI(title='AgentForge AI',version='0.7.0',lifespan=lifespan)
app.add_middleware(SecurityMiddleware)

@app.exception_handler(DependencyError)
async def dependency_error(request, exc):
    return JSONResponse({'detail':str(exc)},status_code=503,headers={'Retry-After':'5'})

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Avoid echoing raw input (potential credentials, non-finite numbers,
    # invalid UTF-8 or deeply nested values) into JSON error responses.
    return JSONResponse({'detail':[{'loc': [str(x) for x in e['loc']], 'type':e['type']} for e in exc.errors()]}, status_code=422)


async def auth(x_api_key:str|None=Header(default=None)):
    expected=os.getenv('AGENTFORGE_API_KEY')
    if expected and not secrets.compare_digest((x_api_key or '').encode(),expected.encode()): raise HTTPException(401,'Invalid API key')

async def reviewer_auth(x_review_key:str|None=Header(default=None)):
    expected=os.getenv('AGENTFORGE_REVIEW_KEY')
    if expected and not secrets.compare_digest((x_review_key or '').encode(),expected.encode()):raise HTTPException(403,'Reviewer key required')

async def admission():
    # Only the Redis implementation performs blocking network I/O.
    if os.getenv('REDIS_URL') and int(os.getenv('REQUESTS_PER_MINUTE','0'))>0:
        await asyncio.to_thread(limits.enforce)
    else:limits.enforce()

@app.get("/v1/knowledge",dependencies=[Depends(auth),Depends(admission)])
def search(q:str,k:int=3):
    if not 1<=len(q)<=2000 or not 1<=k<=10:raise HTTPException(422,"Invalid search")
    return rag.retrieve(q,k)

@app.get('/')
def dashboard(): return FileResponse(Path(__file__).parent/'static'/'index.html')
@app.get('/dashboard.js',include_in_schema=False)
def dashboard_script(): return FileResponse(Path(__file__).parent/'static'/'dashboard.js',media_type='application/javascript')
@app.get('/v1/capabilities',dependencies=[Depends(auth)])
def capabilities():
    return {'version':app.version,'engine':os.getenv('WORKFLOW_ENGINE','native'),'queue_backend':'local' if os.getenv('QUEUE_BACKEND')=='local' else ('rabbitmq' if os.getenv('QUEUE_BACKEND')!='disabled' and os.getenv('RABBITMQ_URL') else 'disabled'),'review_key_required':bool(os.getenv('AGENTFORGE_REVIEW_KEY')),'llm_configured':bool(os.getenv('LOCAL_LLM_PORT') or os.getenv('GEMINI_API_KEY')),'llm_tools_enabled':os.getenv('LLM_TOOL_MODE')=='1','knowledge_transport':'a2a' if os.getenv('A2A_KNOWLEDGE_URL') else 'local','catalog':'synthetic demo','infrastructure_mutations':False}
@app.get('/health')
def health(): return {'status':'ok'}
@app.get('/ready')
def ready():
    try:
        with store.connect() as (c,p): c.execute('SELECT 1').fetchone()
    except Exception: raise HTTPException(503,'Storage unavailable')
    return {'status':'ready'}
@app.get('/metrics',include_in_schema=False)
def metrics(): return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)
@app.post('/v1/run',dependencies=[Depends(auth),Depends(admission)])
def run(task:Task):
    with span("workflow",mode=task.mode):
        result=run_task(task)
        if result.get("approval_required"):result["approval_id"]=approvals.create(result["proposed_actions"])
        return result
@app.post('/v1/jobs',status_code=202,dependencies=[Depends(auth),Depends(admission)])
async def submit(task:Task,idempotency_key:str|None=Header(default=None,max_length=128)):
    local=os.getenv('QUEUE_BACKEND')=='local'
    if not local and (os.getenv('QUEUE_BACKEND')=='disabled' or not os.getenv('RABBITMQ_URL')): raise HTTPException(503,'Broker not configured; use /v1/run or local queue mode')
    if idempotency_key is not None and not idempotency_key.strip():raise HTTPException(422,'Empty idempotency key')
    try:key,created=await asyncio.to_thread(queue.submit,task.model_dump(),idempotency_key)
    except queue.Conflict as exc:raise HTTPException(409,str(exc))
    if not local and await asyncio.to_thread(queue.reserve_dispatch,key):
        try:
            with span("queue.publish"):await broker.publish(key)
        except Exception:
            # Admission is already committed; relay recovers when broker returns.
            await asyncio.to_thread(queue.dispatch_failed,key)
    return {'id':key,'status':(await asyncio.to_thread(queue.job_status,key))['status'],'reused':not created}
@app.get('/v1/jobs/{key}',dependencies=[Depends(auth)])
def job(key:str):
    result=queue.job_status(key)
    if not result: raise HTTPException(404,'Unknown job')
    return result

@app.get('/v1/approvals/{key}',dependencies=[Depends(auth)])
def approval(key:str):
    r=approvals.get(key)
    if not r:raise HTTPException(404,'Unknown approval')
    return r
@app.post('/v1/approvals/{key}',dependencies=[Depends(auth),Depends(reviewer_auth),Depends(admission)])
def decide(key:str,decision:approvals.Decision):
    if not approvals.get(key):raise HTTPException(404,'Unknown approval')
    r=approvals.decide(key,decision)
    if not r:raise HTTPException(409,'Decision already recorded')
    return r

@app.get('/v1/operations',dependencies=[Depends(auth),Depends(admission)])
def operations():return snapshot()
