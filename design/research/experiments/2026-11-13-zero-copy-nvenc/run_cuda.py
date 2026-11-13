import os,sys,time,subprocess as sp,signal,pathlib
P=pathlib.Path(__file__).parent;sys.path.insert(0,str(P));import live_run
app=sp.Popen(['gst-launch-1.0','videotestsrc','is-live=true','pattern=ball','!','video/x-raw,width=1280,height=800,framerate=60/1','!','waylandsink','sync=true'],start_new_session=True,stdout=sp.DEVNULL,stderr=sp.DEVNULL);c=live_run.Client()
try:
 time.sleep(4);wid=live_run.snapshot_js([app.pid])['windows'][0]['id'];c.send(f'window 1 {wid}');c.wait('created 1 ');node=c.nodes[1]
 with open(P/'logs/single-cuda2.jsonl','w') as o,open(P/'logs/single-cuda2.stderr','w') as e:
  p=sp.Popen(['python3',str(P/'cuda_cons.py'),str(node)],stdout=o,stderr=e);time.sleep(18);p.terminate();p.wait(5)
finally:
 try:c.send('quit');c.p.wait(5)
 except:pass
 try:os.killpg(app.pid,signal.SIGTERM)
 except:pass
