"""Generate a single-node portfolio/demo Kubernetes stack from Compose config.
Not HA; ephemeral state by default. Run from repository root.
"""
from pathlib import Path
import yaml
root=Path(__file__).resolve().parents[1]; cfg=yaml.safe_load((root/'compose.yaml').read_text());ns='agentforge';docs=[]
ports={'db':5432,'rabbit':5672,'redis':6379,'knowledge':8002,'jaeger':4318,'mlflow':5000,'api':8000,'worker':8001,'prometheus':9090,'grafana':3000}
for name,s in cfg['services'].items():
    labels={'app':name}; env=[]
    for k,v in s.get('environment',{}).items():
        v=str(v)
        if '${' in v:
            v=v.split(':-',1)[1].rstrip('}')
        if k in ('GEMINI_FREE_TIER_CONFIRMED','GEMINI_API_KEY','AGENTFORGE_API_KEY','LLM_AGENT_MODE','LLM_TOOL_MODE','AGENTFORGE_REVIEW_KEY'):
            env.append({'name':k,'valueFrom':{'secretKeyRef':{'name':'agentforge-config','key':k,'optional':True}}})
        else:env.append({'name':k,'value':v})
    port=ports[name]; extras={'rabbit':15672,'jaeger':16686}; pp=[{'name':'main','containerPort':port}]+([{'name':'ui','containerPort':extras[name]}] if name in extras else [])
    c={'name':name,'image':s.get('image','agentforge:local'),'imagePullPolicy':'IfNotPresent','env':env,'ports':pp,'resources':{'requests':{'cpu':'100m','memory':'128Mi'},'limits':{'cpu':'2','memory':'1500Mi'}},'securityContext':{'allowPrivilegeEscalation':False}}
    if 'command' in s:c['args']=list(map(str,s['command'])) if name=='mlflow' else list(map(str,s['command']));
    if name in ('worker','knowledge'):c['command']=c.pop('args')
    if name=='mlflow':c['command']=c.pop('args')
    if name in ('api','worker','knowledge'):c['securityContext'].update({'runAsNonRoot':True,'runAsUser':10001,'capabilities':{'drop':['ALL']}})
    volumes=[];mounts=[]
    for mount in s.get('volumes',[]):
        source,dest,*_=mount.split(':');vname=source.replace('./infra/','').replace('/','-').replace('.','-')[:50]
        if source in ('./infra/prometheus.yaml','./infra/alerts.yaml'):
            volumes.append({'name':vname,'configMap':{'name':'prometheus-config'}});mounts.append({'name':vname,'mountPath':dest,'subPath':('prometheus.yml' if source.endswith('prometheus.yaml') else 'alerts.yml'),'readOnly':True})
        elif source.startswith('./infra/grafana/'):
            # Separate config maps to preserve nested provisioning paths.
            continue
        else:volumes.append({'name':vname,'emptyDir':{}});mounts.append({'name':vname,'mountPath':dest})
    if name=='grafana':
        for vn,cm,mp in [('datasources','grafana-datasources','/etc/grafana/provisioning/datasources'),('providers','grafana-providers','/etc/grafana/provisioning/dashboards'),('dashboards','grafana-dashboards','/var/lib/grafana/dashboards')]:
            volumes.append({'name':vn,'configMap':{'name':cm}});mounts.append({'name':vn,'mountPath':mp,'readOnly':True})
    if mounts:c['volumeMounts']=mounts
    if name=='api':c['readinessProbe']={'httpGet':{'path':'/ready','port':port},'periodSeconds':5};c['livenessProbe']={'httpGet':{'path':'/health','port':port},'initialDelaySeconds':15}
    elif name=='knowledge':c['readinessProbe']={'httpGet':{'path':'/.well-known/agent-card.json','port':port},'periodSeconds':5}
    else:c['readinessProbe']={'tcpSocket':{'port':port},'periodSeconds':5}
    spec={'automountServiceAccountToken':False,'containers':[c]}
    if volumes:spec['volumes']=volumes
    if name in ('api','worker','knowledge'):
        deps=['db'] if name=='knowledge' else ['db','rabbit','redis','knowledge','mlflow']
        code="import socket,time\nfor host,port in "+repr([(d,ports[d]) for d in deps])+":\n for i in range(90):\n  try:\n   with socket.create_connection((host,port),2): break\n  except OSError: time.sleep(2)\n else: raise RuntimeError(host+' unavailable')"
        spec['initContainers']=[{'name':'wait-dependencies','image':'python:3.12-slim','command':['python','-c',code],'securityContext':{'allowPrivilegeEscalation':False,'runAsUser':10001,'runAsNonRoot':True}}]
    docs.append({'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':name,'namespace':ns},'spec':{'replicas':1,'strategy':{'type':'Recreate'},'selector':{'matchLabels':labels},'template':{'metadata':{'labels':labels},'spec':spec}}})
    docs.append({'apiVersion':'v1','kind':'Service','metadata':{'name':name,'namespace':ns},'spec':{'selector':labels,'ports':[{'name':p['name'],'port':p['containerPort'],'targetPort':p['name']} for p in pp]}})
for name,folder in [('prometheus-config',None),('grafana-datasources','infra/grafana/provisioning/datasources'),('grafana-providers','infra/grafana/provisioning/dashboards'),('grafana-dashboards','infra/grafana/dashboards')]:
    data={'prometheus.yml':(root/'infra/prometheus.yaml').read_text(),'alerts.yml':(root/'infra/alerts.yaml').read_text()} if folder is None else {p.name:p.read_text() for p in (root/folder).glob('*') if p.is_file()}
    docs.append({'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':name,'namespace':ns},'data':data})
(root/'infra/k8s/demo-stack.yaml').write_text('# Generated by scripts/generate_k8s.py; local demo only.\n'+yaml.safe_dump_all(docs,sort_keys=False))
