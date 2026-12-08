import pytest
from fastapi.testclient import TestClient
from agentforge.api import app

@pytest.fixture(autouse=True)
def env(monkeypatch,tmp_path):
    for key in ('AGENTFORGE_LOCAL_ONLY','AGENTFORGE_REVIEW_KEY','LLM_TOOL_MODE','QUEUE_BACKEND','DATABASE_URL','RABBITMQ_URL','LOCAL_LLM_PORT','GEMINI_API_KEY','AGENTFORGE_API_KEY','REDIS_URL','REQUESTS_PER_MINUTE','A2A_KNOWLEDGE_URL','MCP_ENABLED','MLFLOW_TRACKING_URI','OTEL_EXPORTER_OTLP_TRACES_ENDPOINT','LLM_AGENT_MODE','PROMETHEUS_URL'):monkeypatch.delenv(key,raising=False)
    from agentforge import gemini
    gemini._cache.clear()
    monkeypatch.setattr(gemini, 'CHECKPOINT', tmp_path/'checkpoint.json')
    monkeypatch.setenv('GEMINI_BUDGET_PATH',str(tmp_path/'budget.db'))
    monkeypatch.setenv('GEMINI_FREE_TIER_CONFIRMED','1')
    monkeypatch.delenv('GEMINI_MODEL', raising=False)
    monkeypatch.setenv('SQLITE_PATH',str(tmp_path/'db.sqlite'))
    monkeypatch.setenv('WORKFLOW_ENGINE','native')

@pytest.fixture
def client():
    with TestClient(app) as c: yield c
