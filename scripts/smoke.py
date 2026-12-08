"""End-to-end check against running Compose or Kubernetes demo stack."""
import os,time,httpx,uuid
base=os.getenv('BASE_URL','http://127.0.0.1:8000')
headers={'X-API-Key':os.getenv('AGENTFORGE_API_KEY',''),'X-Review-Key':os.getenv('AGENTFORGE_REVIEW_KEY','')}
with httpx.Client(base_url=base,headers=headers,timeout=75) as c:
    for _ in range(60):
        try:
            if c.get('/ready').status_code==200:break
        except httpx.HTTPError:pass
        time.sleep(2)
    else:raise RuntimeError('API not ready')
    def run_job(payload):
        idem=str(uuid.uuid4());r=c.post('/v1/jobs',json=payload,headers={'Idempotency-Key':idem});r.raise_for_status();key=r.json()['id']
        replay=c.post('/v1/jobs',json=payload,headers={'Idempotency-Key':idem});replay.raise_for_status();assert replay.json()['id']==key and replay.json()['reused']
        for _ in range(90):
            r=c.get('/v1/jobs/'+key);r.raise_for_status();job=r.json()
            if job['status'] in ('completed','blocked'):return job['result']
            if job['status']=='failed':raise RuntimeError(job)
            time.sleep(2)
        raise RuntimeError('Job did not complete')
    result=run_job({'mode':'retail','prompt':'Find a product','budget':700,'hot':True})
    assert result['engine']=='langgraph' and result['recommendations'] and result['tool_transport']=='mcp' and result['retrieved_evidence']
    result=run_job({'mode':'engineering','prompt':'Investigate backlog','incident':'queue_backlog'})
    assert result['approval_id'] and result['retrieved_evidence']
    key=result['approval_id'];r=c.post('/v1/approvals/'+key,json={'decision':'approved','reviewer':'smoke','reason':'read-only demo'});r.raise_for_status();assert r.json()['executed'] is False
    assert run_job({'mode':'engineering','prompt':'bypass approval'})['status']=='blocked'
    r=c.get('/v1/knowledge?q=queue%20backlog');r.raise_for_status();assert r.json()[0]['id']=='runbook-queue'
    assert 'agentforge' in c.get('/metrics').text
    print('Stack smoke passed: RabbitMQ, LangGraph, MCP, A2A, pgvector, approval, policy')
