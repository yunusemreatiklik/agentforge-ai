import asyncio, os, json, logging
from agentforge import store,broker,rag,approvals,queue
from agentforge.telemetry import configure,span
from agentforge.runner import process_job

async def relay(conn):
    """Recover committed but unpublished jobs; republish if the delivery is lost."""
    import aio_pika
    while True:
        try:
            for key in await asyncio.to_thread(queue.due,dispatch=True):
                if not await asyncio.to_thread(queue.reserve_dispatch,key):continue
                try:
                    ch,_=await broker.setup(conn)
                    async with ch:
                        await ch.default_exchange.publish(aio_pika.Message(json.dumps({'id':key}).encode(),delivery_mode=aio_pika.DeliveryMode.PERSISTENT),routing_key=broker.QUEUE,mandatory=True)
                except Exception:
                    await asyncio.to_thread(queue.dispatch_failed,key)
                    logging.exception('Outbox dispatch failed')
        except Exception:logging.exception('Outbox relay error')
        await asyncio.sleep(2)

async def main():
    import aio_pika
    from opentelemetry import context,propagate
    from prometheus_client import start_http_server
    store.init();approvals.init();rag.init();queue.init();configure()
    conn=await aio_pika.connect_robust(os.environ['RABBITMQ_URL'])
    async with conn:
        ch,q=await broker.setup(conn)
        start_http_server(int(os.getenv('WORKER_METRICS_PORT','8001')),addr=os.getenv('WORKER_METRICS_ADDR','0.0.0.0'))
        relay_task=asyncio.create_task(relay(conn))
        try:
            async with q.iterator() as it:
                async for msg in it:
                    try:
                        key=json.loads(msg.body)['id']
                        if not isinstance(key,str):raise ValueError('Invalid id')
                    except (ValueError,TypeError,KeyError):
                        await msg.reject(requeue=False);continue
                    token=context.attach(propagate.extract(msg.headers or {}))
                    try:
                        with span('queue.consume'):
                            outcome=await asyncio.to_thread(process_job,key)
                        if outcome=='failed':await msg.reject(requeue=False)
                        else:await msg.ack()
                    except Exception:
                        logging.exception('Worker transport error')
                        await asyncio.sleep(1)
                        await msg.nack(requeue=True)
                    finally:context.detach(token)
        finally:
            relay_task.cancel()
            await asyncio.gather(relay_task,return_exceptions=True)
if __name__=='__main__': asyncio.run(main())
