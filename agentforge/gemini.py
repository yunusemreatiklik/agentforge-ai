"""Pooled, bounded Gemini transport. Persist attempts before sending any bytes."""
import copy
import hashlib
import json
import os
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
import threading
import time
from collections import OrderedDict
from functools import lru_cache

import httpx
from prometheus_client import Counter, Histogram
from agentforge.store import connect

MODEL = 'gemini-3.1-flash-lite'
MAX_ATTEMPTS = 10
CHECKPOINT = Path(__file__).with_name('gemini_budget_checkpoint.json')
CALLS = Counter('agentforge_gemini_attempts', 'Provider attempts by outcome', ['outcome'])
TOKENS = Counter('agentforge_model_tokens', 'Provider-reported tokens', ['provider', 'kind'])
DURATION = Histogram('agentforge_model_request_seconds', 'Provider request duration', ['provider'])
_cache = OrderedDict()
_lock = threading.Lock()


@lru_cache(maxsize=1)
def client():
    return httpx.Client(trust_env=False, follow_redirects=False,
                        limits=httpx.Limits(max_connections=4, max_keepalive_connections=2))


@contextmanager
def budget_connection():
    if os.getenv('DATABASE_URL'):
        with connect() as connection:
            yield connection
    else:
        path = os.getenv('GEMINI_BUDGET_PATH') or Path(__file__).resolve().parents[1] / 'gemini-budget.db'
        with closing(sqlite3.connect(path, timeout=5)) as db, db:
            yield db, '?'


def checkpoint_used():
    """Restore the authorized allowance when a source-only export omits the DB."""
    if not CHECKPOINT.exists():
        return 0
    data = json.loads(CHECKPOINT.read_text(encoding='utf-8'))
    used = data.get('attempts_used') if isinstance(data, dict) else None
    if type(used) is not int or not 0 <= used <= MAX_ATTEMPTS:
        raise ValueError('Invalid budget checkpoint')
    return used


def reserve():
    floor = checkpoint_used()
    with budget_connection() as (db, param):
        if param == '%s':
            db.execute('SELECT pg_advisory_xact_lock(741209)')
        db.execute('CREATE TABLE IF NOT EXISTS gemini_budget (id INTEGER PRIMARY KEY, used INTEGER NOT NULL, blocked INTEGER NOT NULL)')
        db.execute(f'INSERT INTO gemini_budget VALUES (1,{param},0) ON CONFLICT(id) DO NOTHING', (floor,))
        db.execute(f'UPDATE gemini_budget SET used={param} WHERE id=1 AND used<{param}', (floor, floor))
        return bool(db.execute(f'UPDATE gemini_budget SET used=used+1 WHERE id=1 AND used<{param} AND blocked=0', (MAX_ATTEMPTS,)).rowcount)


def generate(key, model, body):
    if os.getenv('GEMINI_FREE_TIER_CONFIRMED') != '1' or model != MODEL:
        raise ValueError('Free-tier validation disabled')
    digest = hashlib.sha256((key + model + json.dumps(body, sort_keys=True)).encode()).digest()
    with _lock:
        cached = _cache.get(digest)
        if cached and time.monotonic() < cached[0]:
            CALLS.labels('cache_hit').inc()
            return copy.deepcopy(cached[1])
    for attempt in range(3):
        try:
            permitted = reserve()
        except Exception:
            raise ValueError('Budget store unavailable') from None
        if not permitted:
            raise ValueError('Local validation allowance exhausted')
        try:
            with DURATION.labels('gemini').time():
                response = client().post(
                    f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                    headers={'x-goog-api-key': key}, json=body, timeout=httpx.Timeout(40, connect=5, pool=3, write=10))
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            CALLS.labels(str(status)).inc()
            if status == 429:
                try:
                    with budget_connection() as (db, _):
                        db.execute('UPDATE gemini_budget SET blocked=1 WHERE id=1')
                except Exception:
                    pass
            if status not in (502, 503, 504) or attempt == 2:
                raise
        except httpx.TimeoutException:
            CALLS.labels('timeout').inc()
            raise
        except httpx.ConnectError:
            CALLS.labels('connection_error').inc()
            if attempt == 2:
                raise
        else:
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError('Invalid model response')
            usage = data.get('usageMetadata', {})
            if isinstance(usage, dict):
                for field in ('promptTokenCount', 'candidatesTokenCount', 'thoughtsTokenCount'):
                    n = usage.get(field)
                    if type(n) is int and n >= 0:
                        TOKENS.labels('gemini', field).inc(n)
            CALLS.labels('ok').inc()
            with _lock:
                _cache[digest] = (time.monotonic() + 120, copy.deepcopy(data))
                _cache.move_to_end(digest)
                while len(_cache) > 32:
                    _cache.popitem(last=False)
            return data
        time.sleep(0.25 * 2 ** attempt)
