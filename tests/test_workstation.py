from agentforge import gemini
import httpx
import pytest

from agentforge import llm, tool_agent


@pytest.mark.parametrize("field", ["reviewer", "reason"])
def test_review_requires_meaningful_audit_fields(client, field):
    result = client.post("/v1/run", json={"mode": "engineering", "prompt": "Inspect queue"}).json()
    path = "/v1/approvals/" + result["approval_id"]
    body = {"reviewer": " Engineer ", "reason": " Verified ", "decision": "approved"}
    assert client.post(path, json={**body, field: "   "}).status_code == 422
    assert client.get(path).json()["status"] == "pending"
    decision = client.post(path, json=body).json()
    assert decision["decision"]["reviewer"] == "Engineer"
    assert decision["decision"]["reason"] == "Verified"
    assert decision["executed"] is False


def test_gemini_narrative_excludes_thoughts(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    parts = [{"text": "private", "thought": True}, {"text": "Public"}, {"text": "summary"}]
    response = httpx.Response(200, json={"candidates": [{"content": {"parts": parts}}]},
                              request=httpx.Request("POST", "https://example.test"))
    monkeypatch.setattr(gemini.client(), "post", lambda *a, **kw: response)
    assert llm.explain({}) == ("Public summary", "gemini")


@pytest.mark.parametrize("selection", ['{"tool":"other"}', '{"tool":"get_checks","args":{}}', '[]'])
def test_local_tool_policy(monkeypatch, selection):
    monkeypatch.setenv("LOCAL_LLM_PORT", "8081")
    monkeypatch.setenv("LLM_TOOL_MODE", "1")
    monkeypatch.setattr(tool_agent.local_model, "complete", lambda *a, **kw: selection)
    result = tool_agent.advise("qa", {})
    assert (result["status"], result["tool_calls"], result["model_requests"]) == ("fallback", [], 1)


def test_invalid_local_model_stays_offline(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "unused")
    monkeypatch.setenv("LOCAL_LLM_PORT", "https://example.test")
    assert llm.explain({}) == ("", "fallback")


def test_shared_cloud_allowance_is_atomic():
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(lambda _: gemini.reserve(), range(24))) == 10
    assert not gemini.reserve()


def test_rate_limit_opens_circuit(monkeypatch):
    calls = []
    def limited(url, **kwargs):
        calls.append(url)
        return httpx.Response(429, request=httpx.Request("POST", url))
    monkeypatch.setattr(gemini.client(), "post", limited)
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic")
    assert llm.explain({}) == ("", "fallback")
    assert llm.explain({}) == ("", "fallback")
    assert len(calls) == 1


def test_retry_then_cache(monkeypatch):
    statuses = iter([503, 200])
    def post(url, **kwargs):
        return httpx.Response(next(statuses), request=httpx.Request("POST", url),
                              json={"usageMetadata": {"promptTokenCount": 2}})
    monkeypatch.setattr(gemini.client(), "post", post)
    monkeypatch.setattr(gemini.time, "sleep", lambda seconds: None)
    first = gemini.generate("test", gemini.MODEL, {})
    assert gemini.generate("test", gemini.MODEL, {}) == first
    with gemini.budget_connection() as (db, _):
        assert db.execute("SELECT used FROM gemini_budget").fetchone() == (2,)


def test_free_tier_gate(monkeypatch):
    monkeypatch.delenv("GEMINI_FREE_TIER_CONFIRMED")
    with pytest.raises(ValueError, match="disabled"):
        gemini.generate("test", gemini.MODEL, {})


def test_peer_review_projects_only_audit_fields():
    peer = {"role":"devops", "status":"completed", "tool_calls":["get_runbook"],
            "unverified_advice":"propose changes"}
    data = tool_agent.evidence_for("qa", {"devops_tool_advice":peer})
    assert data["get_peer_review"] == {k:peer[k] for k in ("role","status","tool_calls")}
