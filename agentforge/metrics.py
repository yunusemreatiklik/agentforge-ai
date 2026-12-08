from prometheus_client import Counter, Histogram
TASKS = Counter('agentforge_tasks','Task outcomes',['mode','status'])
STEPS = Counter('agentforge_agent_steps','Agent steps',['agent','status'])
LATENCY = Histogram('agentforge_agent_duration_seconds','Agent step duration',['agent'])
QUEUE_EVENTS = Counter('agentforge_queue_events','Durable queue execution outcomes',['status'])
TOOL_CALLS = Counter('agentforge_llm_tool_calls','Model tool requests by role and decision',['role','decision'])

GROUNDING = Counter('agentforge_grounding','Constrained evidence selection outcomes',['role','decision'])
