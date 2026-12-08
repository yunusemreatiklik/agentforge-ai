import os, json
QUEUE='agentforge.tasks'
DLQ='agentforge.dead'
async def setup(connection):
    ch=await connection.channel(publisher_confirms=True,on_return_raises=True)
    await ch.set_qos(prefetch_count=1)
    await ch.declare_queue(DLQ,durable=True)
    q=await ch.declare_queue(QUEUE,durable=True,arguments={'x-dead-letter-exchange':'','x-dead-letter-routing-key':DLQ})
    return ch,q
async def publish(job_id):
    import aio_pika
    from opentelemetry.propagate import inject
    headers={};inject(headers)
    conn=await aio_pika.connect_robust(os.environ['RABBITMQ_URL'],timeout=5)
    async with conn:
        ch,_=await setup(conn)
        await ch.default_exchange.publish(aio_pika.Message(json.dumps({'id':job_id}).encode(),headers=headers,delivery_mode=aio_pika.DeliveryMode.PERSISTENT),routing_key=QUEUE,mandatory=True)
