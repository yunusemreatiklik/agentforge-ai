"""Fixed, read-only Prometheus queries against a trusted configured service."""
import os,httpx
QUERIES={'targets_up':'sum(up)','targets_total':'count(up)','task_rate':'sum(rate(agentforge_tasks_total[5m]))','p95_agent_seconds':'histogram_quantile(0.95, sum by (le) (rate(agentforge_agent_duration_seconds_bucket[5m])))'}
def snapshot():
    base=os.getenv('PROMETHEUS_URL')
    if not base:return {'source':'not configured','metrics':{}}
    values={}
    try:
        with httpx.Client(base_url=base,timeout=3,follow_redirects=False) as c:
            for name,expr in QUERIES.items():
                r=c.get('/api/v1/query',params={'query':expr});r.raise_for_status();d=r.json()
                if d.get('status')!='success':raise ValueError('query failed')
                rows=d['data']['result']; value=rows[0]['value'][1] if rows else None
                if value is not None and not isinstance(value,str):raise ValueError('Invalid Prometheus sample')
                if value is not None:value.encode('utf-8',errors='strict')
                values[name]=value
        return {'source':'live Prometheus','metrics':values}
    except (httpx.HTTPError,KeyError,IndexError,TypeError,ValueError,AttributeError):return {'source':'Prometheus unavailable','metrics':{}}
