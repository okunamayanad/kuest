import csv,json,pathlib,statistics as st
P=pathlib.Path(__file__).resolve().parent
summary={};fps={}
for path in sorted(P.glob('S*-run*.csv')):
 rows=list(csv.DictReader(path.open()))
 if not rows:continue
 key=path.stem
 summary[key]={'samples':len(rows),'start':float(rows[0]['t'])-1,'end':float(rows[-1]['t'])}
 for k in rows[0]:
  if k!='t':
   vals=[float(r[k]) for r in rows];summary[key][k]={'mean':st.mean(vals),'min':min(vals),'max':max(vals),'stdev':st.stdev(vals) if len(vals)>1 else 0}
 scenario=key.split('-')[0];tag={'S2':'S2','S3a':'S3','S3b':'S3'}.get(scenario)
 if tag:
  streams=[]
  for i in range(11):
   path=P/f'logs/{tag}-window-{i}.jsonl'
   if not path.exists():continue
   records=[json.loads(x) for x in path.read_text().splitlines() if x.startswith('{')]
   rec=[x for x in records if 't' in x and summary[key]['start']<=x['t']<=summary[key]['end']]
   if rec:streams.append({'stream':i,'samples':len(rec),'mean_fps':st.mean(x['fps'] for x in rec),'min_fps':min(x['fps'] for x in rec),'max_gap_ms':max(x['max_gap_ms'] for x in rec)})
  fps[key]=streams
(P/'summary.json').write_text(json.dumps({'metrics':summary,'fps':fps},indent=2))
print('| Scenario/run | GPU % | ENC % | W | KWin CPU % | Plasma CPU % | Consumers CPU % | FPS mean/min |')
print('|---|---:|---:|---:|---:|---:|---:|---|')
for key,m in summary.items():
 vals=[m[k]['mean'] for k in ['gpu_pct','encoder_pct','power_w','kwin_cpu_pct','plasma_cpu_pct','consumer_cpu_pct']]
 f=fps.get(key,[]);fs=f'{st.mean(x["mean_fps"] for x in f):.2f}/{min(x["min_fps"] for x in f):.2f}' if f else '—'
 print('| '+key+' | '+' | '.join(f'{v:.2f}' for v in vals)+' | '+fs+' |')
if (P/'hotplug-events.json').exists():
 events=json.loads((P/'hotplug-events.json').read_text());cpu=list(csv.DictReader((P/'kwin-100ms.csv').open()));frames=[]
 for path in P.glob('logs/S3-window-*.jsonl'):
  if int(path.stem.split('-')[-1])>2:continue
  frames.extend(dict(json.loads(x),stream=path.stem) for x in path.read_text().splitlines() if '"max_gap_ms"' in x)
 eventsummary={}
 for kind in sorted({e['kind'] for e in events}):
  es=[e for e in events if e['kind']==kind];dur=[e['ms'] for e in es]
  intervals=[(e['start'],e['end']+1) for e in es]
  cs=[float(x['kwin_cpu_pct']) for x in cpu if any(a<=float(x['t'])<=b for a,b in intervals)]
  fs=[x['max_gap_ms'] for x in frames if any(a<=x['t']<=b+1 for a,b in intervals)]
  eventsummary[kind]={'n':len(es),'mean_ms':st.mean(dur),'median_ms':st.median(dur),'min_ms':min(dur),'max_ms':max(dur),'kwin_peak_cpu_pct':max(cs,default=0),'max_capture_gap_ms':max(fs,default=0)}
 (P/'hotplug-summary.json').write_text(json.dumps(eventsummary,indent=2));print(json.dumps(eventsummary,indent=2))
