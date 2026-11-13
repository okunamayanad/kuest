#!/usr/bin/env python3
import os,sys,time,json,subprocess as sp,threading,queue,pathlib,csv,signal,re,statistics,shutil
P=pathlib.Path(__file__).resolve().parent;os.chdir(P)
if os.environ.get('WAYLAND_DISPLAY') == 'wayland-1': raise RuntimeError('refusing live WAYLAND_DISPLAY')
if '/run/user/1000/bus' in os.environ.get('DBUS_SESSION_BUS_ADDRESS',''): raise RuntimeError('refusing live D-Bus bus')
if not os.environ.get('DBUS_SESSION_BUS_ADDRESS'): raise RuntimeError('missing nested D-Bus address')
(P/'logs').mkdir(exist_ok=True)
apps=[];cons=[];scripts=[];client=None;events=[];seq=0
log=open(P/'progress.log','a',buffering=1)
def note(s):print(s,flush=True);log.write(time.strftime('%FT%T')+' '+s+'\n')
def cmd(a,check=True):
 r=sp.run(a,text=True,capture_output=True)
 if check and r.returncode:raise RuntimeError(str(a)+r.stdout+r.stderr)
 return r.stdout

def js(body):
 global seq
 seq+=1;name=f'kuest-exp-{seq}';marker=f'KUESTEXP{seq}RESULT '
 f=P/'scripts'/f'{name}.js';f.parent.mkdir(exist_ok=True)
 f.write_text(body+'\nthrow new Error('+json.dumps(marker)+'+JSON.stringify({screens:workspace.screens.map(o=>({name:o.name,x:o.geometry.x,y:o.geometry.y,w:o.geometry.width,h:o.geometry.height})),cursor:workspace.cursorPos,windows:workspace.windowList().filter(w=>'+json.dumps([p.pid for p in apps])+'.indexOf(w.pid)>=0).map(w=>({pid:w.pid,title:w.caption,id:String(w.internalId),output:w.output.name,x:w.frameGeometry.x,y:w.frameGeometry.y,w:w.frameGeometry.width,h:w.frameGeometry.height}))}));')
 i=cmd(['qdbus6','org.kde.KWin','/Scripting','org.kde.kwin.Scripting.loadScript',str(f),name]).strip();scripts.append(name)
 rr=cmd(['qdbus6','org.kde.KWin','/Scripting/Script'+i,'org.kde.kwin.Script.run'],check=False)
 out=(rr or '')
 logpath=P/'kwin.stderr'
 for _ in range(100):
  try: out += '\n'+logpath.read_text(errors='replace')
  except FileNotFoundError: pass
  if marker in out: break
  time.sleep(.1)
 if marker not in out: raise RuntimeError('No KWin script result '+out[-4000:])
 result=json.loads(out.split(marker)[-1].splitlines()[0])
 cmd(['qdbus6','org.kde.KWin','/Scripting','org.kde.kwin.Scripting.unloadScript',name]);scripts.remove(name)
 with open(P/'script-results.jsonl','a') as f:f.write(json.dumps({'seq':seq,'t':time.monotonic(),'data':result})+'\n')
 return result

class Client:
 def __init__(self):
  self.p=sp.Popen([str(P/'client')],stdin=sp.PIPE,stdout=sp.PIPE,stderr=open(P/'logs/client.stderr','w'),text=True,bufsize=1);self.q=queue.Queue();self.nodes={};self.f=open(P/'logs/client.log','w',buffering=1)
  def read():
   for line in self.p.stdout:self.f.write(line);self.q.put(line.strip())
  threading.Thread(target=read,daemon=True).start();self.wait('ready')
 def send(self,s):self.p.stdin.write(s+'\n');self.p.stdin.flush()
 def wait(self,prefix,timeout=15):
  end=time.monotonic()+timeout
  while time.monotonic()<end:
   try:l=self.q.get(timeout=max(.01,end-time.monotonic()))
   except queue.Empty:break
   if l.startswith('created '):a=l.split();self.nodes[int(a[1])]=int(a[2])
   if l.startswith(prefix):return l
   if l.startswith('failed'):raise RuntimeError(l)
  raise RuntimeError('client timeout '+prefix)
 def add(self,i,name,w,h):
  t=time.monotonic();self.send(f'add {i} {name} {w} {h}');self.wait(f'created {i} ');return (time.monotonic()-t)*1000
 def delete(self,i):
  t=time.monotonic();self.send(f'del {i}');self.wait(f'deleted {i} ');return (time.monotonic()-t)*1000
 def window(self,i,uuid):self.send(f'window {i} {uuid}');self.wait(f'created {i} ')
 def move(self,kind,x,y):self.send(f'{kind} {x} {y}');self.wait('moved');time.sleep(.1)

def stop(procs):
 for p in procs:
  if p.poll() is None:p.terminate()
 for p in procs:
  try:p.wait(timeout=8)
  except sp.TimeoutExpired:p.kill();p.wait()
 procs.clear()

def launchload():
 for i in range(3):
  f=open(P/f'logs/app-{i}.log','w');apps.append(sp.Popen(['gst-launch-1.0','-q','videotestsrc','is-live=true',f'pattern={i}','!','video/x-raw,width=1280,height=800,framerate=60/1','!','waylandsink','sync=true'],stdout=f,stderr=f,start_new_session=True))
 for i in range(8):
  f=open(P/f'logs/app-{i+3}.log','w');apps.append(sp.Popen(['alacritty','--title',f'KUEST-EXPERIMENT-{i}','-e','sh','-c','while :; do printf "\\033[H\\033[2J"; date; printf "Kuest static test\\n"; sleep 1; done'],stdout=f,stderr=f,start_new_session=True))
 time.sleep(5)
 d=js('');note('Test window count '+str(len(d['windows'])))
 if len(d['windows'])!=11:raise RuntimeError('Expected 11 test windows')
 return d

def place(mode):
 ids=[p.pid for p in apps]
 if mode=='A':body='let out=workspace.screens.find(o=>o.name=="Virtual-KUEST-A");'
 elif mode=='B':body=''
 else:body='let out=workspace.screens[0];'
 body+='let pids='+json.dumps(ids)+'; for(let w of workspace.windowList()){let i=pids.indexOf(w.pid);if(i<0)continue;'
 if mode=='B':body+='let out=workspace.screens.find(o=>o.name=="Virtual-KUEST-B"+i);'
 body+='if(!out)throw new Error("Test destination output missing; refusing move");workspace.sendClientToScreen(w,out);w.setMaximize(false,false);w.noBorder=true;'
 if mode=='A':body+='w.frameGeometry={x:out.geometry.x+(i%4)*1280,y:out.geometry.y+Math.floor(i/4)*800,width:1280,height:800};'
 elif mode=='B':body+='w.frameGeometry={x:out.geometry.x,y:out.geometry.y,width:1280,height:800};'
 else:body+='w.frameGeometry={x:(i%4)*140,y:Math.floor(i/4)*70,width:1280,height:800};'
 return js(body+'}')

def capture(d,tag,mode='sys'):
 for i,w in enumerate(sorted(d['windows'],key=lambda w:[p.pid for p in apps].index(w['pid']))):
  client.window(30+i,w['id'])
  f=open(P/f'logs/{tag}-window-{i}.jsonl','w');cons.append(sp.Popen(['python3',str(P/'consumer.py'),str(client.nodes[30+i]),mode],stdout=f,stderr=open(P/f'logs/{tag}-window-{i}.stderr','w')))
 time.sleep(4)
 if any(p.poll() is not None for p in cons):raise RuntimeError('consumer failed '+tag)

def closecapture():
 stop(cons)
 for i in range(11):client.delete(30+i)

CLK=os.sysconf('SC_CLK_TCK'); kwin=int(os.environ.get('NESTED_KWIN_PID','0')); plasma=int(os.environ.get('NESTED_PLASMA_PID','0'));
if not kwin: raise RuntimeError('NESTED_KWIN_PID missing')
def proc(pid):
 try:
  s=pathlib.Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split();return (int(s[11])+int(s[12]))/CLK,int(s[21])*os.sysconf('SC_PAGE_SIZE')/1048576
 except:return 0,0

def measure(scenario,run):
 note(f'{scenario} run {run}: 10 s warmup, then 60 s samples');time.sleep(10)
 f=open(P/f'{scenario}-run{run}.csv','w');w=csv.writer(f);w.writerow(['t','gpu_pct','encoder_pct','power_w','gpu_mem_mib','kwin_cpu_pct','kwin_rss_mib','plasma_cpu_pct','plasma_rss_mib','consumer_cpu_pct','consumer_rss_mib'])
 prev={pid:proc(pid)[0] for pid in [kwin]+(([plasma] if plasma else []))+[p.pid for p in cons]};last=time.monotonic();start=last
 for n in range(60):
  time.sleep(max(0,start+n+1-time.monotonic()));t=time.monotonic();dt=t-last
  gpu=cmd(['nvidia-smi','--query-gpu=utilization.gpu,utilization.encoder,power.draw,memory.used','--format=csv,noheader,nounits']).strip().split(',')
  values={}
  for pid in [kwin]+(([plasma] if plasma else []))+[p.pid for p in cons]:
   c,r=proc(pid);values[pid]=((c-prev.get(pid,c))/dt*100,r);prev[pid]=c
  w.writerow([t]+[float(x) for x in gpu]+list(values[kwin])+(list(values[plasma]) if plasma else [0,0])+[sum(values[p.pid][j] for p in cons) for j in [0,1]]);f.flush();last=t
 f.close();note(f'{scenario} run {run} complete')

def tworuns(s):
 for i in [1,2]:measure(s,i)

def main():
 global client
 cmd(['qdbus6','org.kde.KWin','/Scripting','org.kde.kwin.Scripting.unloadScript','kuest-probe'],False)
 (P/'support.txt').write_text(cmd(['qdbus6','org.kde.KWin','/KWin','org.kde.KWin.supportInformation']))
 (P/'nvidia.txt').write_text(cmd(['nvidia-smi']))
 tworuns('S0');launchload();place('DP');tworuns('S1')
 client=Client();client.add(0,'KUEST-A',5120,2400);time.sleep(3);d=place('A')
 # One-stream explicit DMA-BUF trial before timed runs.
 client.window(30,d['windows'][0]['id'])
 f=open(P/'logs/dma-trial.jsonl','w');p=sp.Popen(['python3',str(P/'consumer.py'),str(client.nodes[30]),'dma'],stdout=f,stderr=open(P/'logs/dma-trial.stderr','w'));time.sleep(8);stop([p]);client.delete(30)
 capture(d,'S2');tworuns('S2');closecapture();client.delete(0)
 for i in range(11):client.add(i,'KUEST-B'+str(i),1280,800)
 time.sleep(4);d=place('B');capture(d,'S3');tworuns('S3a')
 basecons=len(cons)
 for i in range(11):
  f=open(P/f'logs/S3b-output-{i}.jsonl','w');cons.append(sp.Popen(['python3',str(P/'consumer.py'),str(client.nodes[i]),'raw'],stdout=f,stderr=open(P/f'logs/S3b-output-{i}.stderr','w')))
 tworuns('S3b');extra=cons[basecons:];stop(extra);del cons[basecons:]
 hotplug();lostwindow()
 note('All measurements complete')

def hotplug():
 note('S4 hotplug and destroy/recreate resize measurements');time.sleep(3)
 for i in range(10):
  t=time.monotonic();ms=client.add(20,'KUEST-HOT',1280,800);events.append({'kind':'add','index':i,'start':t,'end':time.monotonic(),'ms':ms});time.sleep(.5)
  t=time.monotonic();ms=client.delete(20);events.append({'kind':'remove','index':i,'start':t,'end':time.monotonic(),'ms':ms});time.sleep(.5)
 # use output 10 and its own test window, capturing its window throughout
 for i in range(20):
  t=time.monotonic();client.delete(10);client.add(10,'KUEST-B10',1280+(i%2)*64,800+(i%2)*32);events.append({'kind':'resize_recreate','index':i,'start':t,'end':time.monotonic(),'ms':(time.monotonic()-t)*1000});time.sleep(.5)
 (P/'hotplug-events.json').write_text(json.dumps(events,indent=2))

def lostwindow():
 note('S5 output placement, cursor crossing, and removed-output window placement')
 result={'before':js(''),'kscreen_before':cmd(['kscreen-doctor','-o'])}
 out=result['before'];original=out['cursor']
 # Place one virtual output adjacent to DP-1, retain remaining layout
 result['adjacent_command']=cmd(['kscreen-doctor','output.Virtual-KUEST-B0.position.1920,0'],False);time.sleep(1);result['adjacent']=js('')
 result['cursor_adjacent']={}
 for name,xy,delta in [('right',(1900,540),(100,0)),('left',(20,540),(-100,0)),('top',(960,20),(0,-100)),('bottom',(960,1060),(0,100))]:
  client.move('abs',*xy)
  for _ in range(15):client.move('rel',*delta)
  result['cursor_adjacent'][name]=js('')['cursor']
 result['gap_command']=cmd(['kscreen-doctor','output.Virtual-KUEST-B0.position.10000,0'],False);time.sleep(1);result['gap']=js('');result['cursor_gap']={}
 for name,xy,delta in [('right',(1900,540),(100,0)),('left',(20,540),(-100,0)),('top',(960,20),(0,-100)),('bottom',(960,1060),(0,100))]:
  client.move('abs',*xy)
  for _ in range(15):client.move('rel',*delta)
  result['cursor_gap'][name]=js('')['cursor']
 d=place('B');result['before_remove']=d;client.delete(0);time.sleep(1);result['after_remove']=js('');result['kscreen_after']=cmd(['kscreen-doctor','-o'])
 client.move('abs',original['x'],original['y']);(P/'lost-window.json').write_text(json.dumps(result,indent=2))

def cleanup():
 note('Cleanup started');stop(cons)
 for p in apps:
  try:os.killpg(p.pid,signal.SIGTERM)
  except ProcessLookupError:pass
 stop(apps)
 if client:
  try:client.send('quit');client.p.wait(timeout=10)
  except:client.p.terminate();client.p.wait()
 for name in scripts+['kuest-probe']:cmd(['qdbus6','org.kde.KWin','/Scripting','org.kde.kwin.Scripting.unloadScript',name],False)
 time.sleep(3)
 restore={}; manifest_path=P/'backups/manifest.json'
 if not manifest_path.exists():
  (P/'restore.json').write_text(json.dumps({'nested_only':True,'live_files_untouched':True},indent=2)); (P/'kscreen-after.txt').write_text('nested run: live kscreen not queried from nested bus\n'); note('Cleanup complete (nested-only; no live restore)'); return
 manifest=json.loads(manifest_path.read_text())
 plasmafiles=['.config/plasma-org.kde.plasma.desktop-appletsrc','.config/plasmashellrc'];needs=[]
 for rel,existed in manifest.items():
  s=pathlib.Path.home()/rel;b=P/'backups'/rel
  if not existed:restore[rel]={'existed_before':False,'exists_after':s.exists()};continue
  if s.is_dir():restore[rel]={'directory_diff':cmd(['diff','-qr',str(b),str(s)],False)};continue
  diff=cmd(['diff','-u',str(b),str(s)],False);(P/('diff-'+s.name+'.txt')).write_text(diff);restore[rel]={'changed':bool(diff),'restored':False}
  if rel=='.config/kwinoutputconfig.json' and diff:shutil.copy2(b,s);restore[rel]['restored']=True
  if rel in plasmafiles and diff:
   # Restore backed-up Plasma files if virtual outputs left persistent changes.
   if 'KUEST' in diff or 'lastScreen' in diff or 'screen=' in diff:needs.append(rel)
 if needs:
  cmd(['systemctl','--user','stop','plasma-plasmashell'])
  for rel in needs:shutil.copy2(P/'backups'/rel,pathlib.Path.home()/rel);restore[rel]['restored']=True
  cmd(['systemctl','--user','start','plasma-plasmashell']);time.sleep(3)
 (P/'restore.json').write_text(json.dumps(restore,indent=2));(P/'kscreen-after.txt').write_text(cmd(['kscreen-doctor','-o']))
 start=(P/'start.txt').read_text().strip();(P/'journal.log').write_text(cmd(['journalctl','--user','-b','--since',start,'--no-pager','-o','short-iso','--grep','kwin|plasmashell|screencast|pipewire'],False))
 note('Cleanup complete')

if __name__=='__main__':
 try:main()
 except Exception as e:
  import traceback;(P/'failure.txt').write_text(traceback.format_exc());note('FAILED '+str(e))
 finally:cleanup()
