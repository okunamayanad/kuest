import os,sys,time,subprocess as sp,signal,pathlib,json
P=pathlib.Path(__file__).parent;sys.path.insert(0,str(P));import live_run
app=sp.Popen(['gst-launch-1.0','videotestsrc','is-live=true','pattern=ball','!','video/x-raw,width=1280,height=800,framerate=60/1','!','waylandsink','sync=true'],start_new_session=True,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
cl=live_run.Client()
try:
 time.sleep(4);d=live_run.snapshot_js([app.pid]); wid=d['windows'][0]['id'];print('wid',wid)
 for idx,mode in enumerate(['dma','sys']):
  cl.send(f'window {idx} {wid}');cl.wait(f'created {idx} ');node=cl.nodes[idx];print('node',mode,node)
  o=open(P/f'logs/single2-{mode}.jsonl','w');e=open(P/f'logs/single2-{mode}.stderr','w');c=sp.Popen(['python3',str(P/'consumer.py'),str(node),mode],stdout=o,stderr=e);time.sleep(18);c.terminate();c.wait(5);o.close();e.close();cl.delete(idx)
finally:
 try:cl.send('quit');cl.p.wait(5)
 except:pass
 try:os.killpg(app.pid,signal.SIGTERM)
 except:pass
