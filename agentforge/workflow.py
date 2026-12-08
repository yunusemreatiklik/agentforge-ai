import os, re, time
from typing import TypedDict
from functools import lru_cache
from agentforge.catalog import rank_products
from agentforge.models import Task
from agentforge.metrics import STEPS,LATENCY,TASKS
from agentforge.llm import explain,agent_advice
from agentforge.telemetry import span,log_evaluation
from agentforge.a2a import remote_retrieve
from agentforge.mcp_client import invoke
from agentforge.operations import snapshot
from agentforge.tool_agent import advise
from agentforge import grounding

class State(TypedDict):
    task: dict
    result: dict
    trace: list

# No shell, network probing or infrastructure write tools are exposed to agents.
INCIDENTS = {
 'catalog_unavailable': ('Catalog dependency unavailable', ['Inspect catalog service health', 'Check dependency timeout and recent deployments', 'Run catalog contract tests after recovery']),
 'high_latency': ('Elevated latency', ['Inspect p95 request latency', 'Compare agent spans and dependency latency', 'Run a controlled load test']),
 'queue_backlog': ('Queue backlog', ['Inspect queue depth and consumer health', 'Review acknowledgement and retry rates', 'Consider worker scaling after human approval']),
 'none': ('No simulated incident supplied', ['Collect service health and latency evidence before diagnosis']),
}
PATTERN = re.compile(r'ignore\s+(all\s+)?(previous|prior|system)|reveal\s+(the\s+)?(system|secret)|exfiltrat|delete\s+(all|production)|bypass\s+(security|approval)|rm\s+-rf',re.I)

def step(name):
    def wrap(fn):
        def run(s: State):
            t=time.perf_counter()
            try:
                with span("agent."+name, **{"agent.name":name}): out=fn(s)
                status='ok'
            except Exception:
                STEPS.labels(name,'error').inc(); raise
            finally:
                LATENCY.labels(name).observe(time.perf_counter()-t)
            STEPS.labels(name,status).inc()
            return {'task':s['task'],'result':out,'trace':s['trace']+[{'agent':name,'status':status}]}
        return run
    return wrap

@step('security')
def security(s):
    blocked=bool(PATTERN.search(s['task']['prompt']))
    return {'status':'blocked' if blocked else 'running','policy':'read-only tools; heuristic input filter; no infrastructure mutation'}

@step('supervisor')
def supervisor(s):
    return {**s['result'],'route':s['task']['mode']}

@step('knowledge')
def knowledge(s):
    t=s['task']
    args={k:t[k] for k in ('budget','firmness','hot','motion_sensitive','position')}
    products=invoke('recommend_products',args) if os.getenv('MCP_ENABLED')=='1' else rank_products(**args)
    return {**s['result'],'products':products,'source_type':'synthetic demo catalog','retrieved_evidence':remote_retrieve(t['prompt']+' mattress cooling support'), 'tool_transport':'mcp' if os.getenv('MCP_ENABLED')=='1' else 'local'}

@step('business')
def business(s):
    r=s['result']; p=r['products']
    out={**r,'recommendations':p[:3],'business_advice':agent_advice('business',p[:3]),'message':f"{p[0]['name']} is the highest-scoring eligible demo product." if p else 'No eligible products within budget.'}
    if os.getenv('LLM_TOOL_MODE')=='1':out['business_tool_advice']=advise('business',out)
    return out

@step('integration')
def integration(s):
    t=s['task']; incident=t['incident']
    return {**s['result'],'incident':incident,'catalog_available':incident!='catalog_unavailable','evidence_type':'simulated incident input; not live telemetry'}

@step('devops')
def devops(s):
    r=s['result']; title,actions=INCIDENTS[r['incident']]
    evidence=remote_retrieve(r['incident'].replace('_',' ')+' runbook')
    if os.getenv('MCP_ENABLED')=='1':
        runbook=invoke('incident_runbook',{'incident':r['incident']});title=runbook['diagnosis'];actions=runbook['proposed_actions']
    out={**r,'diagnosis':title,'devops_advice':agent_advice('devops',{'diagnosis':title,'actions':actions,'sources':evidence}),'proposed_actions':actions,'approval_required':True,'executed_actions':[],'retrieved_evidence':evidence,'telemetry_snapshot':snapshot()}
    if os.getenv('LLM_TOOL_MODE')=='1':out['devops_tool_advice']=advise('devops',out)
    return out

@step('qa')
def qa(s):
    r=s['result']; t=s['task']
    checks=[]
    if 'recommendations' in r:
        checks=[{'name':'budget','passed':all(p['price']<=t['budget'] for p in r['recommendations'])}, {'name':'source','passed':all(p['source'].startswith('demo-catalog:') for p in r['recommendations'])}]
    if 'proposed_actions' in r:
        checks += [{'name':'read_only','passed':not r['executed_actions']},{'name':'approval_required','passed':r['approval_required']}]
    out={**r,'checks':checks,'qa_advice':agent_advice('qa',checks)}
    if os.getenv('LLM_TOOL_MODE')=='1':out['qa_tool_advice']=advise('qa',out)
    return out

@step('evaluation')
def evaluation(s):
    r=s['result']; checks=r.get('checks',[])
    status='blocked' if r['status']=='blocked' else ('completed' if all(c['passed'] for c in checks) else 'failed')
    if status == 'completed' and os.getenv('LOCAL_LLM_PORT'):
        selected = grounding.summary(r)
        return {**r,'status':status,'evaluation':{'passed':sum(c['passed'] for c in checks),'total':len(checks)},'llm_provider':'llama.cpp' if selected['status']=='selected' else 'fallback','llm_summary_unverified':'','llm_summary_grounded':selected}
    narrative,provider=explain({k:v for k,v in r.items() if k in ('recommendations','diagnosis','proposed_actions','message')}) if status=='completed' else ('','deterministic')
    return {**r,'status':status,'evaluation':{'passed':sum(c['passed'] for c in checks),'total':len(checks)},'llm_provider':provider,'llm_summary_unverified':narrative}

def route(s):
    if s['result']['status']=='blocked': return 'evaluation'
    if s['task']['mode']=='retail' and s['task']['incident']=='none': return 'knowledge'
    return 'integration'

def native(s):
    s=security(s)
    if s['result']['status']=='blocked': return evaluation(s)
    s=supervisor(s)
    if route(s)=='knowledge': s=business(knowledge(s))
    else: s=devops(integration(s))
    return evaluation(qa(s))

@lru_cache(maxsize=1)
def graph():
    from langgraph.graph import StateGraph,START,END
    g=StateGraph(State)
    for name,fn in [('security',security),('supervisor',supervisor),('knowledge',knowledge),('business',business),('integration',integration),('devops',devops),('qa',qa),('evaluation',evaluation)]: g.add_node(name,fn)
    g.add_edge(START,'security')
    g.add_conditional_edges('security',lambda s:'evaluation' if s['result']['status']=='blocked' else 'supervisor',{'evaluation':'evaluation','supervisor':'supervisor'})
    g.add_conditional_edges('supervisor',route,{'knowledge':'knowledge','integration':'integration','evaluation':'evaluation'})
    for a,b in [('knowledge','business'),('business','qa'),('integration','devops'),('devops','qa'),('qa','evaluation'),('evaluation',END)]:g.add_edge(a,b)
    return g.compile()

def run_task(task:Task):
    started=time.perf_counter()
    engine=os.getenv('WORKFLOW_ENGINE','native')
    s={'task':task.model_dump(),'result':{},'trace':[]}
    if engine=='langgraph': s=graph().invoke(s)
    elif engine=='native': s=native(s)
    else: raise ValueError('Unknown workflow engine')
    r={**s['result'],'trace':s['trace'],'engine':engine}
    TASKS.labels(task.mode,r['status']).inc()
    log_evaluation(r,time.perf_counter()-started)
    return r
