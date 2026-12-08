"""Bound JSON body size, add defensive browser response headers (local demo)."""
import json
import math
import os
import re
from starlette.responses import JSONResponse

_LOCAL_HOST = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?", re.I)

def _constant(value):
    raise ValueError('Non-finite JSON number')

def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result: raise ValueError('Duplicate JSON key')
        result[key] = value
    return result

def _validate_json(raw):
    # Standard JSON only. Reject values that cannot safely be serialized in an
    # error response, hashed for idempotency or stored in SQLite/PostgreSQL.
    root = json.loads(raw.decode('utf-8'), parse_constant=_constant, object_pairs_hook=_pairs)
    stack = [(root, 0)]
    while stack:
        value, depth = stack.pop()
        if depth > 64: raise ValueError('JSON nesting exceeds 64 levels')
        if isinstance(value, str): value.encode('utf-8', errors='strict')
        elif isinstance(value, float) and not math.isfinite(value): raise ValueError('Non-finite number')
        elif isinstance(value, dict):
            stack.extend((k, depth+1) for k in value)
            stack.extend((v, depth+1) for v in value.values())
        elif isinstance(value, list): stack.extend((v, depth+1) for v in value)


class SecurityMiddleware:
    def __init__(self,app,max_body=32768):self.app=app;self.max_body=max_body
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        async def secured_send(message):
            if message['type']=='http.response.start':
                headers=list(message.get('headers',[]))
                headers.extend([(b'x-content-type-options',b'nosniff'),(b'x-frame-options',b'DENY'),(b'referrer-policy',b'no-referrer'),(b'cache-control',b'no-store')])
                # Swagger UI uses external assets. Restrict application UI only.
                if scope['path']=='/':headers.append((b'content-security-policy',b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"))
                message={**message,'headers':headers}
            await send(message)
        headers = dict(scope.get('headers', []))
        async def reject(message, status):
            return await JSONResponse({'detail':message}, status)(scope,receive,secured_send)
        if os.getenv('AGENTFORGE_LOCAL_ONLY') == '1':
            hosts = [v for k,v in scope.get('headers',[]) if k == b'host']
            host = hosts[0].decode('latin-1') if len(hosts) == 1 else ''
            if not _LOCAL_HOST.fullmatch(host): return await reject('Invalid local host',400)
            if scope['method'] not in ('GET','HEAD','OPTIONS'):
                origin = headers.get(b'origin')
                allowed = (scope.get('scheme','http')+'://'+host).encode('latin-1')
                if (origin is not None and origin.lower()!=allowed.lower()) or headers.get(b'sec-fetch-site')==b'cross-site':
                    return await reject('Cross-origin local mutation denied',403)
        if scope['method'] in ('POST','PUT','PATCH'):
            raw=headers.get(b'content-length')
            if raw is not None:
                try:size=int(raw)
                except ValueError:return await JSONResponse({'detail':'Invalid content length'},400)(scope,receive,secured_send)
                if size<0:return await JSONResponse({'detail':'Invalid content length'},400)(scope,receive,secured_send)
                if size>self.max_body:return await JSONResponse({'detail':'Request too large'},413)(scope,receive,secured_send)
            parts=[];total=0
            while True:
                message=await receive()
                if message['type']=='http.disconnect':return
                data=message.get('body',b'');total+=len(data)
                if total>self.max_body:return await JSONResponse({'detail':'Request too large'},413)(scope,receive,secured_send)
                parts.append(data)
                if not message.get('more_body'):break
            raw_body = b''.join(parts)
            content_type = headers.get(b'content-type',b'').split(b';',1)[0].strip().lower()
            if raw_body and (not content_type or content_type == b'application/json' or content_type.endswith(b'+json')):
                try: _validate_json(raw_body)
                except (ValueError, UnicodeError, RecursionError, OverflowError):
                    return await reject('Invalid or excessively nested JSON',400)
            used=False
            async def replay():
                nonlocal used
                if used:return await receive()
                used=True;return {'type':'http.request','body':raw_body,'more_body':False}
            return await self.app(scope,replay,secured_send)
        return await self.app(scope,receive,secured_send)
