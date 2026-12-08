"""Bounded parallel local worker; durable leases and adaptive idle polling."""
import os,time,logging
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from prometheus_client import start_http_server
from agentforge import store, approvals, rag, queue
from agentforge.runner import process_job
from agentforge.telemetry import configure

def parallelism():
    return max(1,min(8,int(os.getenv('LOCAL_WORKER_THREADS','2'))))

def poll_delay(previous, busy):
    return .025 if busy else min(.25,max(.025,previous*1.6))

def main():
    store.init();approvals.init();rag.init();queue.init();configure()
    start_http_server(int(os.getenv('WORKER_METRICS_PORT','8001')),addr='127.0.0.1')
    size=parallelism(); pending={}; idle=.025
    with ThreadPoolExecutor(max_workers=size,thread_name_prefix='agentforge-job') as pool:
        while True:
            for key,future in list(pending.items()):
                if future.done():
                    del pending[key]
                    try:future.result()
                    except Exception:logging.exception('Local worker task failed; lease recovery remains active')
            free=size-len(pending)
            if free:
                try:
                    keys=[k for k in queue.due(limit=size*2) if k not in pending][:free]
                except Exception:
                    logging.exception('Local queue polling failed');time.sleep(.25);continue
                for key in keys:pending[key]=pool.submit(process_job,key)
            else:keys=[]
            idle=poll_delay(idle,bool(keys or pending))
            if pending:wait(pending.values(),timeout=idle,return_when=FIRST_COMPLETED)
            else:time.sleep(idle)

if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        logging.info('Local worker stopped; unfinished leases remain recoverable.')
