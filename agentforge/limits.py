import os,time,threading
from collections import deque
from fastapi import HTTPException
_lock=threading.Lock(); _hits=deque()
def enforce():
    limit=int(os.getenv('REQUESTS_PER_MINUTE','0'))
    if limit<=0:return
    url=os.getenv('REDIS_URL')
    if url:
        import redis
        client=redis.Redis.from_url(url,socket_timeout=2)
        key='agentforge:rate:'+str(int(time.time())//60)
        try:
            with client.pipeline(transaction=True) as p:
                n,_=p.incr(key).expire(key,120).execute()
        except redis.RedisError:raise HTTPException(503,'Rate limiter unavailable')
        if n>limit:raise HTTPException(429,'Rate limit exceeded',headers={'Retry-After':'60'})
    else:
        with _lock:
            now=time.monotonic()
            while _hits and _hits[0]<=now-60:_hits.popleft()
            if len(_hits)>=limit:raise HTTPException(429,'Rate limit exceeded',headers={'Retry-After':'60'})
            _hits.append(now)
