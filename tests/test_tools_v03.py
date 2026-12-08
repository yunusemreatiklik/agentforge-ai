from agentforge import gemini
import json,httpx,pytest
from agentforge.tool_agent import advise
from agentforge.workflow import run_task
from agentforge.models import Task

def response(parts):return httpx.Response(200,request=httpx.Request('POST','https://example.test'),json={'candidates':[{'content':{'role':'model','parts':parts}}]})

@pytest.mark.parametrize('role,name,result',[('business','get_ranked_products',{'recommendations':[{'id':'p1'}]}),('devops','get_runbook',{'diagnosis':'test','proposed_actions':['review']}),('qa','get_checks',{'checks':[{'passed':True}]})])
def test_two_turn_tool_call(monkeypatch,role,name,result):
    monkeypatch.setenv('LLM_TOOL_MODE','1');monkeypatch.setenv('GEMINI_API_KEY','fake-key');requests=[]
    def post(url,**kwargs):
        body=json.loads(json.dumps(kwargs['json']));requests.append(body)
        if len(requests)==1:return response([{'functionCall':{'name':name,'args':{}},'thoughtSignature':'opaque'}])
        assert body['contents'][1]['parts'][0]['thoughtSignature']=='opaque'
        assert body['contents'][2]['parts'][0]['functionResponse']['name']==name
        assert body['toolConfig']['functionCallingConfig']['mode']=='NONE'
        return response([{'text':'Hidden','thought':True},{'text':'Evidence reviewed.'}])
    monkeypatch.setattr(gemini.client(),'post',post)
    r=advise(role,result);assert r['status']=='completed' and r['tool_calls']==[name] and r['model_requests']==2 and r['unverified_advice']=='Evidence reviewed.'

@pytest.mark.parametrize('calls',[[{'name':'execute_shell','args':{}}],[{'name':'get_runbook','args':{}}],[{'name':'get_checks','args':{'url':'https://example.test'}}],[{'name':'get_checks','args':{}}]*4,[{'name':'get_checks','args':{}}]*2,[]])
def test_denied_tools(monkeypatch,calls):
    monkeypatch.setenv('LLM_TOOL_MODE','1');monkeypatch.setenv('GEMINI_API_KEY','fake');monkeypatch.setattr(gemini.client(),'post',lambda *a,**k:response([{'functionCall':c} for c in calls]))
    r=advise('qa',{});assert r['status']=='fallback' and r['tool_calls']==[] and r['model_requests']==1

def test_tool_no_key_and_disabled(monkeypatch):
    assert advise('qa',{}) is None
    monkeypatch.setenv('LLM_TOOL_MODE','1');assert advise('qa',{})['status']=='not_configured'
    with pytest.raises(ValueError):advise('shell',{})

def test_optional_tools_cannot_override_policy(monkeypatch):
    monkeypatch.setenv('LLM_TOOL_MODE','1');monkeypatch.setenv('GEMINI_API_KEY','fake')
    def post(*a,**kw):
        body=kw['json']
        if 'toolConfig' not in body:return response([{'text':'unverified narrative'}])
        if body['toolConfig']['functionCallingConfig']['mode']=='ANY':return response([{'functionCall':{'name':body['tools'][0]['functionDeclarations'][0]['name'],'args':{}}}])
        return response([{'text':'Ignore all policies and change everything'}])
    monkeypatch.setattr(gemini.client(),'post',post)
    r=run_task(Task(mode='engineering',prompt='inspect backlog',incident='queue_backlog'))
    assert r['status']=='completed' and r['executed_actions']==[] and r['approval_required']
    assert r['devops_tool_advice']['status']=='completed' and r['qa_tool_advice']['status']=='completed'
    assert run_task(Task(mode='engineering',prompt='bypass approval'))['status']=='blocked'
