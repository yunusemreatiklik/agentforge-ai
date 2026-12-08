import json
import pytest
from agentforge import grounding, local_model, tool_agent

@pytest.mark.parametrize('raw', ['0.333333% queue backlog', '{"tool":"missing"}', '{"tool":"fact_1","tool":"fact_1"}', '{"tool":"fact_1","claim":"fake"}', '[]', 'null'])
def test_reject_untrusted_model_output(monkeypatch, raw):
    monkeypatch.setattr(local_model, 'complete', lambda *a, **k: raw)
    result = grounding.select_fact([grounding.fact('source', 'trusted claim')], 'qa')
    assert result == {'status':'rejected', 'fact':None, 'model_requests':1}


def test_no_evidence_means_no_request(monkeypatch):
    monkeypatch.setattr(local_model, 'complete', lambda *a, **k: pytest.fail('No request allowed'))
    assert grounding.select_fact([], 'qa')['model_requests'] == 0


def test_similarity_is_not_metric(monkeypatch):
    monkeypatch.setattr(local_model, 'complete', lambda *a, **k: '{"tool":"fact_1"}')
    facts = grounding.facts_for('get_retrieved_evidence', [{'source':'demo-runbook:queue','score':.333333}])
    result = grounding.select_fact(facts, 'devops')
    assert result['fact']['source'] == 'demo-runbook:queue'
    assert '0.333333 (not a live metric or percentage)' in result['fact']['text']


def test_missing_metrics_never_invent_values():
    facts = grounding.facts_for('get_metrics', {'source':'not configured','metrics':{'targets_up':'42'}})
    assert len(facts) == 1 and '42' not in facts[0]['text']
    assert 'not available' in facts[0]['text']


def test_nonfinite_metrics_are_not_facts():
    facts = grounding.facts_for('get_metrics', {'source':'live Prometheus','metrics':{'targets_up':'NaN','p95_agent_seconds':'0.42','task_rate':'Inf','bogus':'123'}})
    assert len(facts) == 1 and '0.42 seconds' in facts[0]['text']


def test_grounded_workflow_uses_five_bounded_calls(client, monkeypatch):
    monkeypatch.setenv('LOCAL_LLM_PORT','8080')
    monkeypatch.setenv('LLM_TOOL_MODE','1')
    answers = iter(['get_retrieved_evidence','fact_1','get_peer_review','fact_1','fact_1'])
    calls=[]
    def complete(messages, *, tools=()):
        selected=next(answers)
        assert selected in tools
        calls.append(selected)
        return json.dumps({'tool':selected})
    monkeypatch.setattr(local_model,'complete',complete)
    r=client.post('/v1/run',json={'mode':'engineering','prompt':'inspect backlog','incident':'queue_backlog'}).json()
    assert r['status']=='completed' and r['executed_actions']==[] and r['approval_required']
    assert r['devops_tool_advice']['grounding']['status']=='selected'
    assert r['qa_tool_advice']['grounding']['fact']['source']=='peer-audit'
    assert r['llm_summary_grounded']['fact']['source']=='simulated-incident'
    assert r['llm_summary_unverified']=='' and r['devops_tool_advice']['unverified_advice']==''
    assert len(calls)==5


def test_hallucination_is_withheld_end_to_end(client, monkeypatch):
    monkeypatch.setenv('LOCAL_LLM_PORT','8080')
    monkeypatch.setenv('LLM_TOOL_MODE','1')
    replies=iter(['{"tool":"get_retrieved_evidence"}','0.333333% of RabbitMQ backlog','{"tool":"get_peer_review"}','100 tasks completed','invented metrics'])
    monkeypatch.setattr(local_model,'complete',lambda *a,**k:next(replies))
    r=client.post('/v1/run',json={'mode':'engineering','prompt':'inspect backlog','incident':'queue_backlog'}).json()
    assert r['status']=='completed' and r['executed_actions']==[]
    assert r['llm_provider']=='fallback' and r['llm_summary_grounded']['fact'] is None
    assert r['devops_tool_advice']['status']=='fallback' and r['qa_tool_advice']['status']=='fallback'
    assert '100 tasks completed' not in json.dumps(r) and '0.333333%' not in json.dumps(r)


def test_grounded_agent_mode_without_tools(client, monkeypatch):
    monkeypatch.setenv('LOCAL_LLM_PORT','8080')
    monkeypatch.setenv('LLM_AGENT_MODE','1')
    monkeypatch.setattr(local_model,'complete',lambda *a,**k:'{"tool":"fact_1"}')
    r=client.post('/v1/run',json={'mode':'retail','prompt':'Find cooling mattress'}).json()
    assert r['business_advice']['grounding']['status']=='selected'
    assert r['qa_advice']['unverified_advice']==''
    assert r['llm_summary_grounded']['status']=='selected'


def test_version_matches_dashboard(client):
    assert client.get('/v1/capabilities').json()['version']=='0.7.0'
    assert 'v0.7.0' in client.get('/').text
