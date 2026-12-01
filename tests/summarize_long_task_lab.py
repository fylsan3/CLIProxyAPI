"""Summarize retained samples; CPU 100% means one fully occupied logical core."""
import argparse,json,sqlite3
from pathlib import Path

def kv(text):return {k:int(v) for k,v in (x.split() for x in text.splitlines())}
def summary(folder):
 manifest=json.loads((folder/'manifest.json').read_text())
 rows=[json.loads(line) for line in (folder/'resources.jsonl').read_text().splitlines()]
 output={'manifest':manifest,'samples':len(rows),'resources':{},'cases':{},'claude_receipts':[]}
 def phase(row):return (row.get('central',{}).get('phase') or {}).get('phase','baseline')
 for role in ('claude','central'):
  observed=[r[role] for r in rows if role in r and 'cgroup' in r[role]]
  if not observed:continue
  result={};output['resources'][role]=result
  for stage in ('baseline','tasks','cooldown'):
   selected=[r[role] for r in rows if role in r and phase(r)==stage and 'cgroup' in r[role]]
   if not selected:continue
   data={'sample_count':len(selected),'memory_current_peak_MiB':max(int(x['cgroup']['memory.current']) for x in selected)/2**20,
         'memory_current_first_MiB':int(selected[0]['cgroup']['memory.current'])/2**20,
         'memory_current_last_MiB':int(selected[-1]['cgroup']['memory.current'])/2**20,
         'processes':{}}
   data['kernel_memory_peak_MiB']=max(int(x['cgroup'].get('memory.peak','0')) for x in selected)/2**20
   rates=[]
   for before,after in zip(selected,selected[1:]):
    delta=after['time']-before['time']
    if delta>0:rates.append((kv(after['cgroup']['cpu.stat'])['usage_usec']-kv(before['cgroup']['cpu.stat'])['usage_usec'])/1e6/delta*100)
   elapsed=selected[-1]['time']-selected[0]['time']
   data['cpu_mean_percent_one_core']=(kv(selected[-1]['cgroup']['cpu.stat'])['usage_usec']-kv(selected[0]['cgroup']['cpu.stat'])['usage_usec'])/1e6/elapsed*100 if elapsed>0 else None
   data['cpu_peak_interval_percent_one_core']=max(rates) if rates else None
   for name in sorted({k for x in selected for k in x['processes']}):
    values=[(x['time'],x['processes'][name]) for x in selected if name in x['processes'] and 'VmRSS' in x['processes'][name]]
    if not values:continue
    vals=[v for _,v in values];duration=values[-1][0]-values[0][0]
    data['processes'][name]={'rss_first_MiB':vals[0]['VmRSS']/1024,'rss_peak_sampled_MiB':max(v['VmRSS'] for v in vals)/1024,'rss_last_MiB':vals[-1]['VmRSS']/1024,
       'rss_high_water_MiB':max(v['VmHWM'] for v in vals)/1024,
       'cpu_mean_percent_one_core':(vals[-1]['cpu_seconds']-vals[0]['cpu_seconds'])/duration*100 if duration>0 else None}
   result[stage]=data
  result['last_memory_events']=kv(observed[-1]['cgroup']['memory.events'])
 if (folder/'central/results.json').exists():output['cases']=json.loads((folder/'central/results.json').read_text())
 if (folder/'central/broker.sqlite').exists():
  db=sqlite3.connect('file:'+str(folder/'central/broker.sqlite')+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
  output['claude_receipts']=[dict(r) for r in db.execute('SELECT owner,state,status,response,input_sha256,ingress_sha256,started,finished,stop_reason FROM attempts')];db.close()
 for role in ('claude','central'):
  path=folder/role/'upstream.json'
  if path.exists():output.setdefault('upstream_events',{})[role]=json.loads(path.read_text())
 return output

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('directory',type=Path);a=p.parse_args()
 result=summary(a.directory);target=a.directory/'summary.json';target.write_text(json.dumps(result,indent=2)+'\n');print(target)
