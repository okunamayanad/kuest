#!/usr/bin/env python3
import os,sys,time,json,subprocess as sp,threading,queue,pathlib,signal,csv,shutil
P=pathlib.Path(__file__).resolve().parent; os.chdir(P)
if os.environ.get('WAYLAND_DISPLAY')!='wayland-1' or '/run/user/1000/bus' not in os.environ.get('DBUS_SESSION_BUS_ADDRESS',''):
    raise RuntimeError('unexpected live environment')
LOG=open(P/'progress.log','a',buffering=1); apps=[]; cons=[]; scripts=[]; events=[]; client=None; seq=0
def note(s): print(s,flush=True); LOG.write(time.strftime('%FT%T%z')+' '+s+'\n')
def cmd(a,check=True):
    r=sp.run(a,text=True,capture_output=True)
    if check and r.returncode: raise RuntimeError(str(a)+'\n'+r.stdout+'\n'+r.stderr)
    return r.stdout
def snapshot_js(pids=None, body=''):
    global seq
    seq+=1; name=f'kuest-live-{seq}'; marker=f'KUESTLIVE{seq}RESULT '
    pids=[] if pids is None else pids
    payload="{screens:workspace.screens.map(o=>({name:o.name,x:o.geometry.x,y:o.geometry.y,w:o.geometry.width,h:o.geometry.height})),cursor:workspace.cursorPos,windows:workspace.windowList().filter(w=>"+json.dumps(pids)+".indexOf(w.pid)>=0).map(w=>({pid:w.pid,title:w.caption,id:String(w.internalId),output:w.output?{name:w.output.name,x:w.output.geometry.x,y:w.output.geometry.y,w:w.output.geometry.width,h:w.output.geometry.height}:null,x:w.frameGeometry.x,y:w.frameGeometry.y,w:w.frameGeometry.width,h:w.frameGeometry.height}))}"
    f=P/'scripts'/f'{name}.js'; f.parent.mkdir(exist_ok=True)
    code='try { '+body+'; throw new Error('+json.dumps(marker)+'+JSON.stringify('+payload+')); } catch(e) { if(String(e).indexOf('+json.dumps(marker)+')>=0) throw e; throw new Error('+json.dumps(marker)+'+JSON.stringify({error:String(e)})); }'
    f.write_text(code+'\n')
    i=cmd(['qdbus6','org.kde.KWin','/Scripting','org.kde.kwin.Scripting.loadScript',str(f),name]).strip(); scripts.append(name)
    cmd(['qdbus6','org.kde.KWin','/Scripting/Script'+i,'org.kde.kwin.Script.run'],False)
    out=''
    for _ in range(150):
        out += '\n'+cmd(['journalctl','--user','-b','--no-pager','-o','cat'],False)
        if marker in out: break
        time.sleep(.1)
    cmd(['qdbus6','org.kde.KWin','/Scripting','org.kde.kwin.Scripting.unloadScript',name],False)
    if marker not in out: raise RuntimeError('no script result '+out[-4000:])
    raw=out.split(marker)[-1].splitlines()[0]
    d=json.loads(raw)
    with open(P/'script-results.jsonl','a') as f: f.write(json.dumps({'name':name,'data':d})+'\n')
    if 'error' in d: raise RuntimeError('KWin JS refused: '+d['error'])
    return d
def probe(pids):
    d=snapshot_js(pids)
    (P/'probe-screens.json').write_text(json.dumps(d,indent=2))
    names=[x['name'] for x in d['screens']]
    if 'DP-1' not in names: raise RuntimeError('DP-1 missing from read-only probe')
    note('probe screens='+json.dumps(d['screens']))
    return d
def move(pids, mode):
    if mode=='A': body='let out=workspace.screens.find(o=>o.name==="Virtual-KUEST-A"); if(!out||typeof out.geometry!="object") throw new Error("Virtual-KUEST-A missing");'
    elif mode=='B': body=''
    else: body='let out=workspace.screens.find(o=>o.name==="DP-1"); if(!out||typeof out.geometry!="object") throw new Error("DP-1 missing");'
    body+='let pids='+json.dumps(pids)+'; for(let w of workspace.windowList()){let i=pids.indexOf(w.pid); if(i<0) continue; if(!w||typeof w!="object"||!w.output) throw new Error("invalid window");'
    if mode=='B': body+='let out=workspace.screens.find(o=>o.name==="Virtual-KUEST-B"+i); if(!out||typeof out.geometry!="object") throw new Error("B output missing");'
    body+='workspace.sendClientToScreen(w,out); w.setMaximize(false,false); w.noBorder=true;'
    if mode=='A': body+='w.frameGeometry={x:out.geometry.x+(i%4)*1280,y:out.geometry.y+Math.floor(i/4)*800,width:1280,height:800};'
    elif mode=='B': body+='w.frameGeometry={x:out.geometry.x,y:out.geometry.y,width:1280,height:800};'
    else: body+='w.frameGeometry={x:(i%4)*140,y:Math.floor(i/4)*70,width:1280,height:800};'
    body+='}'
    return snapshot_js(pids,body)
class Client:
    def __init__(self):
        self.p=sp.Popen([str(P/'client')],stdin=sp.PIPE,stdout=sp.PIPE,stderr=open(P/'logs/client.stderr','w'),text=True,bufsize=1); self.q=queue.Queue(); self.nodes={}; self.f=open(P/'logs/client.log','w',buffering=1)
        def rd():
            for line in self.p.stdout: self.f.write(line); self.q.put(line.strip())
        threading.Thread(target=rd,daemon=True).start(); self.wait('ready')
    def send(self,s): self.p.stdin.write(s+'\n'); self.p.stdin.flush()
    def wait(self,prefix,timeout=20):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            try:l=self.q.get(timeout=.2)
            except queue.Empty: continue
            if l.startswith('created '): self.nodes[int(l.split()[1])]=int(l.split()[2])
            if l.startswith(prefix): return l
            if l.startswith('failed'): raise RuntimeError(l)
        raise RuntimeError('client timeout '+prefix)
    def add(self,i,n,w,h): self.send(f'add {i} {n} {w} {h}'); self.wait(f'created {i} ')
    def delete(self,i): self.send(f'del {i}'); self.wait(f'deleted {i} ')
def launch():
    for i in range(3): apps.append(sp.Popen(['gst-launch-1.0','-q','videotestsrc','is-live=true',f'pattern={i}','!','video/x-raw,width=1280,height=800,framerate=60/1','!','waylandsink','sync=true'],stdout=sp.DEVNULL,stderr=sp.DEVNULL,start_new_session=True))
    for i in range(8): apps.append(sp.Popen(['alacritty','--title',f'KUEST-LIVE-{i}','-e','sh','-c','while :; do printf "\\033[H\\033[2J"; date; sleep 1; done'],stdout=sp.DEVNULL,stderr=sp.DEVNULL,start_new_session=True))
    time.sleep(5); d=probe([p.pid for p in apps]);
    if len(d['windows'])!=11: raise RuntimeError(f'expected 11 windows got {len(d["windows"])}')
    return d
CLK=os.sysconf('SC_CLK_TCK'); kwin=1936; plasma=23532
def stat(pid):
    try:
        s=pathlib.Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split(); return (int(s[11])+int(s[12]))/CLK, int(s[21])*os.sysconf('SC_PAGE_SIZE')/1048576
    except:return 0,0
def measure(tag,secs=60):
    time.sleep(10); f=open(P/f'{tag}.csv','w'); w=csv.writer(f); w.writerow(['t','gpu_pct','encoder_pct','power_w','gpu_mem_mib','kwin_cpu_pct','kwin_rss_mib','plasma_cpu_pct','plasma_rss_mib','consumer_cpu_pct','consumer_rss_mib'])
    prev={pid:stat(pid)[0] for pid in [kwin,plasma]+[p.pid for p in cons]}; last=time.monotonic(); start=last
    for n in range(secs):
        time.sleep(max(0,start+n+1-time.monotonic())); now=time.monotonic(); dt=now-last
        g=cmd(['nvidia-smi','--query-gpu=utilization.gpu,utilization.encoder,power.draw,memory.used','--format=csv,noheader,nounits']).strip().split(',')
        vals={}
        for pid in [kwin,plasma]+[p.pid for p in cons]:
            c,r=stat(pid); vals[pid]=((c-prev.get(pid,c))/dt*100,r); prev[pid]=c
        w.writerow([now]+[float(x) for x in g]+list(vals[kwin])+list(vals[plasma])+[sum(vals[p.pid][j] for p in cons) for j in [0,1]]); f.flush(); last=now
    f.close(); note(tag+' complete')
def capture(d,tag,mode='sys'):
    for i,w in enumerate(sorted(d['windows'],key=lambda x:[p.pid for p in apps].index(x['pid']))):
        client.window if False else None
        client.send(f'window {30+i} {w["id"]}'); client.wait(f'created {30+i} ')
        f=open(P/f'logs/{tag}-window-{i}.jsonl','w'); cons.append(sp.Popen(['python3',str(P/'consumer.py'),str(client.nodes[30+i]),mode],stdout=f,stderr=open(P/f'logs/{tag}-window-{i}.stderr','w')))
    time.sleep(5)
def cleanup():
    note('cleanup started')
    for p in cons:
        if p.poll() is None: p.terminate()
    for p in cons:
        try:p.wait(5)
        except: p.kill()
    for p in apps:
        try: os.killpg(p.pid,signal.SIGTERM)
        except: pass
    for p in apps:
        try:p.wait(5)
        except: p.kill()
    if client:
        try: client.send('quit'); client.p.wait(10)
        except: pass
    for s in scripts: cmd(['qdbus6','org.kde.KWin','/Scripting','org.kde.kwin.Scripting.unloadScript',s],False)
    note('cleanup done')
def main():
    global client
    d=probe([]); measure('S0-run1'); measure('S0-run2')
    d=launch(); pids=[p.pid for p in apps]; move(pids,'DP'); measure('S1-run1'); measure('S1-run2')
    client=Client(); client.add(0,'KUEST-A',5120,2400); time.sleep(4); d=probe(pids)
    expected=[x for x in d['screens'] if x['name']=='Virtual-KUEST-A']
    if len(expected)!=1: raise RuntimeError('stage gate failed: expected Virtual-KUEST-A')
    d=move(pids,'A'); capture(d,'S2'); measure('S2-run1'); measure('S2-run2')
    for i in range(11): client.add(i,'KUEST-B'+str(i),1280,800)
    time.sleep(5); d=probe(pids)
    if len([x for x in d['screens'] if x['name'].startswith('Virtual-KUEST-B')])!=11: raise RuntimeError('stage gate failed B outputs')
    d=move(pids,'B'); capture(d,'S3a'); measure('S3a-run1'); measure('S3a-run2')
    for i in range(11):
        f=open(P/f'logs/S3b-output-{i}.jsonl','w'); cons.append(sp.Popen(['python3',str(P/'consumer.py'),str(client.nodes[i]),'raw'],stdout=f,stderr=open(P/f'logs/S3b-output-{i}.stderr','w')))
    measure('S3b-run1'); measure('S3b-run2')
if __name__=='__main__':
    try: main()
    except Exception as e: (P/'failure.txt').write_text(__import__('traceback').format_exc()); note('FAILED '+str(e))
    finally: cleanup()
