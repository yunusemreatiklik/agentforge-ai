"""Optional llama.cpp chat completion over numeric IPv4 loopback."""
import os

import httpx
from functools import lru_cache
from agentforge.gemini import TOKENS, DURATION


@lru_cache(maxsize=1)
def _client():
    return httpx.Client(trust_env=False, timeout=20, follow_redirects=False)


def complete(messages, *, tools=()):
    port = int(os.environ["LOCAL_LLM_PORT"])
    if not 1024 <= port <= 65535:
        raise ValueError("Invalid local model port")
    body = {"messages": messages, "temperature": 0, "max_tokens": 96}
    if tools:
        body["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "evidence_selection", "schema": {
                "type": "object", "properties": {"tool": {"type": "string", "enum": list(tools)}},
                "required": ["tool"], "additionalProperties": False,
            },
        }}
    with DURATION.labels('llama.cpp').time():
        response = _client().post(f"http://127.0.0.1:{port}/v1/chat/completions", json=body)
        response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("Invalid model response envelope")
    usage = data.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    for field in ("prompt_tokens", "completion_tokens"):
        value = usage.get(field)
        if type(value) is int and value >= 0:
            TOKENS.labels("llama.cpp", field).inc(value)
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ValueError("Invalid model choices")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise ValueError("Invalid model message")
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Invalid model output")
    content.encode("utf-8", errors="strict")
    return content.strip()[:2000]
