"""Regression tests for the Windows handoff: no live provider calls."""
import json
from concurrent.futures import ThreadPoolExecutor
import httpx
import pytest
from agentforge import gemini, local_model, llm, tool_agent


def test_exported_budget_cannot_be_spent_again(monkeypatch):
    gemini.CHECKPOINT.write_text(json.dumps({'attempts_used': 10}))
    calls=[]
    monkeypatch.setattr(gemini.client(), 'post', lambda *a, **k: calls.append(a))
    monkeypatch.setenv('GEMINI_API_KEY', 'synthetic-only')
    assert llm.explain({}) == ('', 'fallback')
    assert calls == []
    with gemini.budget_connection() as (db, _):
        assert db.execute('SELECT used FROM gemini_budget').fetchone() == (10,)


def test_checkpoint_floor_concurrent():
    gemini.CHECKPOINT.write_text('{"attempts_used":8}')
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(lambda _: gemini.reserve(), range(16))) == 2


def test_existing_budget_is_never_lowered():
    for _ in range(7):
        assert gemini.reserve()
    gemini.CHECKPOINT.write_text('{"attempts_used":2}')
    assert gemini.reserve()
    with gemini.budget_connection() as (db, _):
        assert db.execute('SELECT used FROM gemini_budget').fetchone() == (8,)


@pytest.mark.parametrize('bad', ['broken', '[]', '{}', '{"attempts_used":true}', '{"attempts_used":-1}', '{"attempts_used":11}'])
def test_bad_checkpoint_fails_closed(monkeypatch, bad):
    gemini.CHECKPOINT.write_text(bad)
    calls=[]
    monkeypatch.setattr(gemini.client(), 'post', lambda *a, **k: calls.append(a))
    with pytest.raises(ValueError, match='Budget store unavailable'):
        gemini.generate('synthetic', gemini.MODEL, {})
    assert calls == []


def test_cache_returns_independent_copy(monkeypatch):
    monkeypatch.setattr(gemini.client(), 'post', lambda *a, **k: httpx.Response(200, json={'value': [1]}, request=httpx.Request('POST','https://example.test')))
    first = gemini.generate('synthetic', gemini.MODEL, {})
    first['value'].append(2)
    second = gemini.generate('synthetic', gemini.MODEL, {})
    assert second == {'value':[1]}
    second['value'].clear()
    assert gemini.generate('synthetic', gemini.MODEL, {}) == {'value':[1]}


def fake_local(monkeypatch, payload):
    monkeypatch.setenv('LOCAL_LLM_PORT','8081')
    monkeypatch.setattr(local_model._client(), 'post', lambda *a, **k: httpx.Response(200, json=payload, request=httpx.Request('POST','http://127.0.0.1:8081')))


@pytest.mark.parametrize('payload', [[], None, 'wrong', {'choices':None}, {'choices':[]}, {'choices':[None]}, {'choices':[{'message':None}]}, {'choices':[{'message':{'content':[]}}]}])
def test_malformed_local_model_falls_back(monkeypatch, payload):
    fake_local(monkeypatch, payload)
    assert llm.explain({}) == ('', 'fallback')
    monkeypatch.setenv('LLM_TOOL_MODE','1')
    result=tool_agent.advise('qa', {})
    assert result['status']=='fallback' and result['tool_calls']==[]


@pytest.mark.parametrize('usage', [None, [], 'invalid', 3])
def test_invalid_usage_metadata_does_not_break_valid_answer(monkeypatch, usage):
    fake_local(monkeypatch, {'usage':usage,'choices':[{'message':{'content':'Valid answer'}}]})
    assert llm.explain({}) == ('Valid answer','llama.cpp')


def test_malformed_model_api_is_not_500(client, monkeypatch):
    fake_local(monkeypatch, [])
    monkeypatch.setenv('LLM_TOOL_MODE','1')
    response=client.post('/v1/run',json={'mode':'engineering','prompt':'Inspect queue','incident':'queue_backlog'})
    assert response.status_code == 200
    result=response.json()
    assert result['status']=='completed' and result['llm_provider']=='fallback'
    assert result['qa_tool_advice']['status']=='fallback'
    assert result['executed_actions']==[]
