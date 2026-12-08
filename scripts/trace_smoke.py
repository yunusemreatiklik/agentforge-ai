"""Real OTLP HTTP export to a temporary in-process receiver, no external service."""
import os,sys,threading,json
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry import trace
spans=[]
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        req=ExportTraceServiceRequest.FromString(self.rfile.read(int(self.headers['Content-Length'])))
        for resource in req.resource_spans:
            for scope in resource.scope_spans:
                spans.extend({'name':s.name,'trace_id':s.trace_id.hex()} for s in scope.spans)
        self.send_response(200);self.end_headers()
    def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
os.environ['OTEL_EXPORTER_OTLP_TRACES_ENDPOINT']=f'http://127.0.0.1:{server.server_port}/v1/traces'
from agentforge.telemetry import span
from agentforge.models import Task
from agentforge.workflow import run_task
try:
    with span('workflow',mode='retail'):run_task(Task(mode='retail',prompt='recommend'))
    assert trace.get_tracer_provider().force_flush(5000)
    assert {'workflow','agent.security','agent.supervisor','agent.knowledge','agent.business','agent.qa','agent.evaluation'}<={s['name'] for s in spans}
    assert len({s['trace_id'] for s in spans})==1
    print(json.dumps({'status':'passed','transport':'real OTLP HTTP protobuf','spans':spans},indent=2))
finally:
    server.shutdown();server.server_close()
