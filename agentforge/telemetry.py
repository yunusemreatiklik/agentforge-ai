"""Optional OpenTelemetry exporter; no prompt or secret attributes."""
import os, logging, threading
from contextlib import nullcontext
from functools import lru_cache
_mlflow_lock=threading.Lock()
@lru_cache(maxsize=1)
def configure():
    endpoint=os.getenv('OTEL_EXPORTER_OTLP_TRACES_ENDPOINT')
    if not endpoint: return False
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    provider=TracerProvider(resource=Resource.create({'service.name':os.getenv('OTEL_SERVICE_NAME','agentforge')}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)
    return True
def span(name,**attrs):
    if not configure(): return nullcontext()
    from opentelemetry import trace
    return trace.get_tracer('agentforge').start_as_current_span(name,attributes=attrs)
def log_evaluation(result,duration):
    uri=os.getenv('MLFLOW_TRACKING_URI')
    if not uri: return
    try:
        import mlflow
        with _mlflow_lock:
            mlflow.set_tracking_uri(uri)
            mlflow.set_experiment('agentforge-evaluations')
            with mlflow.start_run():
                mlflow.log_params({'engine':result['engine'],'status':result['status'],'provider':result['llm_provider']})
                mlflow.log_metrics({'duration_seconds':duration,'checks_passed':result['evaluation']['passed'],'checks_total':result['evaluation']['total']})
    except Exception: logging.exception('Optional MLflow tracking failed')
