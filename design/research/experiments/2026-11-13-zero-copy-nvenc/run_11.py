import os,sys,time,subprocess as sp,signal,pathlib,csv,json,statistics
P=pathlib.Path(__file__).parent;sys.path.insert(0,str(P));import live_run
apps=[];cons=[];client=None

def stat(pid):
 try:
  s=pathlib.Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split(); clk=os.sysconf('SC_CLK_TCK'); return (int(s[11])+int(s[12]))/clk,int(s[21])*os.sysconf('SC_PAGE_SIZE')/1048576
 except:return 0,0

def gpu():
 out=sp.check_output(['nvidia-smi','--query-gpu=utilization.gpu,utilization.encoder,power.draw,memory.used','--format=csv,noheader,nounits'],text=True).strip().split(',');return [float(x) for x in out]

def launch(kind):
 global apps
 if kind=='typical':
  for i in range(3): apps.append(sp.Popen(['gst-launch-1.0','-q','videotestsrc','is-live=true',f'pattern={i}','!','video/x-raw,width=1280,height=800,framerate=60/1','!','waylandsink','sync=true'],start_new_session=True,stdout=sp.DEVNULL,stderr=sp.DEVNULL))
  for i in range(8): apps.append(sp.Popen(['alacritty','--title',f'KUEST-ZERO-{i}','-e','sh','-c','while :; do printf "\\033[H\\033[2J"; date; sleep 1; done'],start_new_session=True,stdout=sp.DEVNULL,stderr=sp.DEVNULL))
 else:
  for i in range(11): apps.append(sp.Popen(['gst-launch-1.0','-q','videotestsrc','is-live=true',f'pattern={i%4}','!','video/x-raw,width=1280,height=800,framerate=60/1','!','waylandsink','sync=true'],start_new_session=True,stdout=sp.DEVNULL,stderr=sp.DEVNULL))
 time.sleep(5);d=live_run.snapshot_js([p.pid for p in apps]);assert len(d['windows'])==11,(len(d['windows']),d);return d

def run(kind,tag):
 global client,cons
 d=launch(kind); pids=[p.pid for p in apps]
 client=live_run.Client()
 for i in range(11): client.add(i,f'ZERO-{tag}-{i}',1280,800)
 time.sleep(5);d=live_run.snapshot_js(pids); assert len([x for x in d['screens'] if x['name'].startswith('Virtual-ZERO-')])==11
 # safe exact output matching placement, one window per output
 body='let pids='+json.dumps(pids)+'; for(let w of workspace.windowList()){let i=pids.indexOf(w.pid); if(i<0) continue; if(!w||typeof w!="object"||!w.output) throw new Error("invalid window"); let out=workspace.screens.find(o=>o.name==="Virtual-ZERO-'+tag+'-"+i); if(!out||typeof out.geometry!="object") throw new Error("output missing"); workspace.sendClientToScreen(w,out); w.setMaximize(false,false); w.noBorder=true; w.frameGeometry={x:out.geometry.x,y:out.geometry.y,width:1280,height:800};}'
 d=live_run.snapshot_js(pids,body)
 for i,w in enumerate(sorted(d['windows'],key=lambda x:pids.index(x['pid']))):
  client.send(f'window {i} {w["id"]}');client.wait(f'created {i} ');node=client.nodes[i]
  o=open(P/f'logs/{tag}-stream-{i}.jsonl','w');e=open(P/f'logs/{tag}-stream-{i}.stderr','w');cons.append(sp.Popen(['python3',str(P/'consumer.py'),str(node),'dma'],stdout=o,stderr=e))
 time.sleep(10)
 kwin=int(sp.check_output("pgrep -x kwin_wayland | head -1",shell=True,text=True));plasma=int(sp.check_output("pgrep -x plasmashell | head -1",shell=True,text=True))
 f=open(P/f'{tag}.csv','w',newline='');w=csv.writer(f);w.writerow(['t','gpu_pct','encoder_pct','power_w','gpu_mem_mib','kwin_cpu_pct','kwin_rss_mib','plasma_cpu_pct','plasma_rss_mib','consumer_cpu_pct','consumer_rss_mib'])
 prev={pid:stat(pid)[0] for pid in [kwin,plasma]+[p.pid for p in cons]};last=time.monotonic();start=last
 for n in range(60):
  time.sleep(max(0,start+n+1-time.monotonic()));now=time.monotonic();dt=now-last;g=gpu();vals={}
  for pid in [kwin,plasma]+[p.pid for p in cons]: c,r=stat(pid);vals[pid]=((c-prev.get(pid,c))/dt*100,r);prev[pid]=c
  w.writerow([now]+g+list(vals[kwin])+list(vals[plasma])+[sum(vals[p.pid][j] for p in cons) for j in (0,1)]);f.flush();last=now
 f.close();print('COMPLETE',tag,flush=True)
 for c in cons:
  c.terminate()
 for c in cons:
  try:c.wait(5)
  except:c.kill()
 for i in range(11):
  try:client.send(f'del {i}');client.wait(f'deleted {i} ',5)
  except:pass
 cons.clear();client.send('quit');client.p.wait(5);client=None
 for p in apps:
  try:os.killpg(p.pid,signal.SIGTERM)
  except:pass
 for p in apps:
  try:p.wait(5)
  except:p.kill()
 apps.clear()
 # delete virtual outputs through client cleanup already

def main():
 run('typical','typical1');run('typical','typical2');run('worst','worst1');run('worst','worst2')
try:main()
finally:
 for c in cons:
  try:c.terminate()
  except:pass
 if client:
  try:client.send('quit')
  except:pass
 for p in apps:
  try:os.killpg(p.pid,signal.SIGTERM)
  except:pass
