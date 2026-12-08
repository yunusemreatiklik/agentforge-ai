"""Supervise the dependency-light local profile without Docker or model downloads."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
# Ignore inherited HTTP_PROXY when polling loopback readiness.
OPENER = build_opener(ProxyHandler({}))
DISTRIBUTED = ('DATABASE_URL', 'RABBITMQ_URL', 'REDIS_URL', 'A2A_KNOWLEDGE_URL',
               'PROMETHEUS_URL', 'MLFLOW_TRACKING_URI', 'OTEL_EXPORTER_OTLP_TRACES_ENDPOINT', 'MCP_ENABLED')
MODEL = ('LOCAL_LLM_PORT', 'GEMINI_API_KEY', 'LLM_AGENT_MODE', 'LLM_TOOL_MODE')


def valid_port(value):
    n = int(value)
    if not 1024 <= n <= 65535:
        raise argparse.ArgumentTypeError('Port must be 1024–65535')
    return n


def free_port(port):
    with socket.socket() as sock:
        if sys.platform == 'win32':
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(('127.0.0.1', port))
        except OSError as exc:
            raise RuntimeError(f'Port {port} is already in use or unavailable; close the previous instance or select another port.') from exc


def environment(source, *, direct=False, enable_llm=False, threads=2, worker_port=8001, database=None):
    env = dict(source)
    for key in DISTRIBUTED + (() if enable_llm else MODEL):
        env.pop(key, None)
    env.update(QUEUE_BACKEND='disabled' if direct else 'local', WORKFLOW_ENGINE='native',
               SQLITE_PATH=str(database or ROOT / 'agentforge.db'), LOCAL_WORKER_THREADS=str(threads),
               WORKER_METRICS_PORT=str(worker_port), PYTHONUNBUFFERED='1', AGENTFORGE_LOCAL_ONLY='1')
    return env


def wait_ready(process, url, timeout=30):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        if process.poll() is not None:
            raise RuntimeError(f'Service exited with code {process.returncode}: {url}')
        try:
            with OPENER.open(url, timeout=.5) as response:
                if response.status == 200 and process.poll() is None:
                    return
        except OSError:
            pass
        time.sleep(.05)
    raise RuntimeError(f'Service did not become ready: {url}')


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--direct-only', action='store_true')
    parser.add_argument('--enable-llm', action='store_true')
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--worker-threads', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--port', type=valid_port, default=8000)
    parser.add_argument('--worker-port', type=valid_port, default=8001)
    parser.add_argument('--database', type=Path, default=ROOT / 'agentforge.db')
    args = parser.parse_args(argv)
    if not args.direct_only and args.port == args.worker_port:
        parser.error('API and worker ports must differ')
    procs = []
    try:
        free_port(args.port)
        if not args.direct_only:
            free_port(args.worker_port)
        source = dict(os.environ)
        if args.enable_llm:
            from dotenv import dotenv_values
            config = dotenv_values(ROOT / '.env', interpolate=False)
            for key in (*MODEL, 'GEMINI_MODEL', 'GEMINI_FREE_TIER_CONFIRMED'):
                if config.get(key):
                    source.setdefault(key, config[key])
        env = environment(source, direct=args.direct_only, enable_llm=args.enable_llm,
                          threads=args.worker_threads, worker_port=args.worker_port,
                          database=args.database.resolve())
        if args.enable_llm and not (env.get('LOCAL_LLM_PORT') or env.get('GEMINI_API_KEY')):
            raise RuntimeError('Set LOCAL_LLM_PORT or GEMINI_API_KEY before enabling model calls.')
        # The API initializes schema first; the worker starts only after readiness.
        start = time.monotonic()
        api = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'agentforge.api:app', '--host', '127.0.0.1',
                                '--port', str(args.port), '--no-access-log'], cwd=ROOT, env=env)
        procs.append(api)
        url = f'http://127.0.0.1:{args.port}'
        wait_ready(api, url + '/ready')
        if not args.direct_only:
            worker = subprocess.Popen([sys.executable, '-m', 'agentforge.local_worker'], cwd=ROOT, env=env)
            procs.append(worker)
            wait_ready(worker, f'http://127.0.0.1:{args.worker_port}/metrics')
        print(f'READY {url} ({time.monotonic()-start:.2f}s). Ctrl+C stops all services.', flush=True)
        if not args.no_browser:
            try:
                webbrowser.open(url)
            except Exception:
                print(f'Open {url} manually.', flush=True)
        while True:
            for process in procs:
                if process.poll() is not None:
                    raise RuntimeError(f'A service stopped unexpectedly (exit {process.returncode}). Restart to recover durable pending jobs.')
            time.sleep(.25)
    except KeyboardInterrupt:
        print('\nStopping local services.', flush=True)
        return 0
    except (RuntimeError, OSError) as exc:
        print(f'AgentForge: {exc}', file=sys.stderr, flush=True)
        return 1
    finally:
        for process in reversed(procs):
            stop(process)


if __name__ == '__main__':
    raise SystemExit(main())
