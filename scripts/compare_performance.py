"""Compare two unpacked AgentForge revisions on the same host, alternating order.
Runs real loopback HTTP benchmark and a CPU-only retrieval microbenchmark.
Use: python scripts/compare_performance.py ../agentforge-ai-v0.3 --rounds 5
"""
import argparse,json,os,statistics,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('baseline',type=Path);parser.add_argument('--rounds',type=int,default=5)
a=parser.parse_args();base=a.baseline.resolve();assert a.rounds>0
micro="""import time,json
from agentforge.rag import retrieve
queries=['cooling mattress','queue backlog','high latency','firm hybrid','catalog unavailable','warm side sleeper','!','support pressure relief']
for i in range(100):retrieve(queries[i%len(queries)])
t=time.perf_counter()
for i in range(10000):retrieve(queries[i%len(queries)])
print(json.dumps({'retrieval_us':(time.perf_counter()-t)*1000000/10000}))
"""
def run(root,command):
    env=os.environ.copy();env.pop('DATABASE_URL',None);env['PYTHONPATH']=str(root)
    return json.loads(subprocess.check_output([sys.executable,*command],cwd=root,env=env,text=True,timeout=60))
rows={'baseline':[],'optimized':[]}
for i in range(a.rounds):
    order=[('baseline',base),('optimized',ROOT)]
    if i%2:order.reverse()
    for name,root in order:
        h=run(root,['scripts/benchmark_local.py']);m=run(root,['-c',micro]);rows[name].append({**h,**m})
metrics=['p50_ms','p95_ms','p99_ms','requests_per_second','retrieval_us']
medians={name:{k:round(statistics.median(r[k] for r in results),3) for k in metrics} for name,results in rows.items()}
print(json.dumps({'scope':'Same host, alternating runs; deterministic synthetic data, not LLM or Windows hardware. Retrieval is a seven-document microbenchmark.','rounds':a.rounds,'medians':medians,'runs':rows},indent=2))
