"""Shared job executor for RabbitMQ and dependency-light local worker."""
import logging
from agentforge import queue
from agentforge.models import Task
from agentforge.workflow import run_task
from agentforge.metrics import QUEUE_EVENTS

def process_job(key):
    claim=queue.claim(key)
    if not claim: return 'ignored'
    token,attempt,payload=claim
    if attempt>queue.MAX_ATTEMPTS:
        result={'error':'Worker lease expired after maximum attempts','status':'failed'}
    else:
        try:
            result=run_task(Task.model_validate(payload))
        except Exception:
            logging.exception('Job execution failed')
            if attempt<queue.MAX_ATTEMPTS:
                state='retry' if queue.retry(key,token,attempt) else 'stale'
                QUEUE_EVENTS.labels(state).inc(); return state
            result={'error':'Worker exhausted retries','status':'failed'}
    status=result['status']
    state=status if queue.finish(key,token,status,result) else 'stale'
    QUEUE_EVENTS.labels(state).inc()
    return state
