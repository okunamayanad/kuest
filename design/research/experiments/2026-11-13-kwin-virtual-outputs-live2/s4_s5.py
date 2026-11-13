import time,json,subprocess as sp,pathlib,sys
P=pathlib.Path(__file__).resolve().parent
def cmd(a): return sp.run(a,text=True,capture_output=True).stdout
class C:
 def __init__(self):
  self.p=sp.Popen([str(P/'client')],stdin=sp.PIPE,stdout=sp.PIPE,text=True,bufsize=1); self.lines=[]; self.wait('ready')
 def send(self,s): self.p.stdin.write(s+'\n'); self.p.stdin.flush()
 def wait(self,p):
  end=time.monotonic()+20
  while time.monotonic()<end:
   l=self.p.stdout.readline().strip()
   if l.startswith(p): return l
  raise RuntimeError(p)
 def add(self,i,n,w,h):
  t=time.monotonic(); self.send(f'add {i} {n} {w} {h}'); l=self.wait(f'created {i} '); return (time.monotonic()-t)*1000,l
 def delete(self,i):
  t=time.monotonic(); self.send(f'del {i}'); self.wait(f'deleted {i} '); return (time.monotonic()-t)*1000
 def mov(self,s): self.send(s); self.wait('moved')
 def close(self): self.send('quit'); self.p.wait(10)
c=C(); ev=[]
for i in range(10):
 a,l=c.add(20,'KUEST-HOT',1280,800); time.sleep(.3); d=c.delete(20); ev.append({'i':i,'add_ms':a,'remove_ms':d})
(P/'s4-hotplug.json').write_text(json.dumps(ev,indent=2))
a,l=c.add(30,'KUEST-S5',1280,800); time.sleep(1)
(P/'s5-adjacent.txt').write_text(cmd(['kscreen-doctor','-o']))
cmd(['kscreen-doctor','output.Virtual-KUEST-S5.position.1920,0']); time.sleep(1)
c.mov('abs 1900 540'); [c.mov('rel 100 0') for _ in range(15)]
(P/'s5-cursor-adjacent.txt').write_text(cmd(['qdbus6','org.kde.KWin','/Scripting','org.kde.kwin.Scripting.loadScript',str(P/'scripts/kuest-live-1.js'),'tmp'],))
cmd(['kscreen-doctor','output.Virtual-KUEST-S5.position.10000,0']); time.sleep(1)
c.mov('abs 1900 540'); [c.mov('rel 100 0') for _ in range(15)]
(P/'s5-gap.txt').write_text(cmd(['kscreen-doctor','-o']))
c.close()
