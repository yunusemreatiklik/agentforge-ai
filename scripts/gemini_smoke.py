"""Validate free-tier Gemini on synthetic evidence. Uses the shared ten-attempt ledger."""
import json
import os
from pathlib import Path
import sys

import httpx
from dotenv import dotenv_values
from prometheus_client import generate_latest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentforge import gemini, tool_agent
from agentforge.models import Task
from agentforge.workflow import run_task


def main():
    # The smoke profile uses only this project ledger. Discard inherited remote
    # services, model flags and alternate database/ledger overrides.
    for name in ('DATABASE_URL','GEMINI_BUDGET_PATH','A2A_KNOWLEDGE_URL','MCP_ENABLED','MLFLOW_TRACKING_URI','PROMETHEUS_URL','OTEL_EXPORTER_OTLP_TRACES_ENDPOINT','LLM_AGENT_MODE'):
        os.environ.pop(name, None)
    config = dotenv_values(ROOT / ".env", interpolate=False)
    for key in ("GEMINI_API_KEY", "GEMINI_MODEL", "GEMINI_FREE_TIER_CONFIRMED"):
        if config.get(key):
            os.environ.setdefault(key, config[key])
    assert os.getenv("GEMINI_FREE_TIER_CONFIRMED") == "1" and os.getenv("GEMINI_API_KEY")
    os.environ.pop("LOCAL_LLM_PORT", None)
    os.environ.update(LLM_TOOL_MODE="1", WORKFLOW_ENGINE="langgraph")
    # A resumed check spends its remaining allowance on QA and structured JSON.
    with gemini.budget_connection() as (db, _):
        exists = db.execute("SELECT name FROM sqlite_master WHERE name='gemini_budget'").fetchone() 
        previous = db.execute("SELECT used FROM gemini_budget WHERE id=1").fetchone()[0] if exists else 0
    previous = max(previous, gemini.checkpoint_used())
    if previous >= gemini.MAX_ATTEMPTS:
        print(json.dumps({"status": "not_run", "reason": "validation allowance exhausted", "attempts_used": previous}))
        return 1
    if previous > 4:
        os.environ.pop('LLM_TOOL_MODE')
        key = os.environ.pop('GEMINI_API_KEY')
        try:
            result = run_task(Task(mode="engineering", prompt="Inspect backlog", incident="queue_backlog"))
        finally:
            os.environ.update(GEMINI_API_KEY=key, LLM_TOOL_MODE='1')
        reports = [tool_agent.advise('qa', result)]
    else:
        result = run_task(Task(mode="engineering", prompt="Inspect backlog", incident="queue_backlog"))
        reports = [result[name] for name in ("devops_tool_advice", "qa_tool_advice")]
    structured = False
    try:
        data = gemini.generate(os.environ["GEMINI_API_KEY"], gemini.MODEL, {
            "contents": [{"parts": [{"text": "The workflow completed. Return its status."}]}],
            "generationConfig": {"maxOutputTokens": 256, "responseMimeType": "application/json",
                                 "responseSchema": {"type": "OBJECT", "properties": {
                                     "status": {"type": "STRING", "enum": ["completed", "failed"]}},
                                     "required": ["status"]}},
        })
        parts = data["candidates"][0]["content"]["parts"]
        structured = json.loads("".join(p.get("text", "") for p in parts if not p.get("thought"))) == {"status": "completed"}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
        structured = False
    metrics = [line for line in generate_latest().decode().splitlines()
               if line.startswith(("agentforge_gemini_attempts_total", "agentforge_model_tokens_total",
                                   "agentforge_model_request_seconds_sum", "agentforge_model_request_seconds_count",
                                   "agentforge_agent_duration_seconds_sum"))]
    with gemini.budget_connection() as (db, _):
        used, blocked = db.execute("SELECT used,blocked FROM gemini_budget WHERE id=1").fetchone()
    ok = structured and all(r["status"] == "completed" for r in reports)
    print(json.dumps({"status": "passed" if ok else "partial", "model": gemini.MODEL,
                      "attempts_before_run": previous, "attempts_used": used, "quota_blocked": bool(blocked), "structured_json": structured,
                      "workflow": result["status"], "approval_required": result["approval_required"],
                      "executed_actions": result["executed_actions"], "roles": [
                          {k: r[k] for k in ("role", "status", "tool_calls")} for r in reports],
                      "metrics": metrics}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
