import os,sys,time,subprocess as sp,json,signal,pathlib
P=pathlib.Path(__file__).parent
sys.path.insert(0,str(P)); import live_run
app=sp.Popen(['gst-launch-1.0','videotestsrc','is-live=true','pattern=ball','!','video/x-raw,width=1280,height=800,framerate=60/1','!','waylandsink','sync=true'],start_new_session=True,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
client=sp.Popen([str(P/'client')],stdin=sp.PIPE,stdout=sp.PIPE,stderr=open(P/'logs/single-client.stderr','w'),text=True,bufsize=1)
try:
 time.sleep(4)
 d=live_run.snapshot_js([app.pid]); print(json.dumps(d),flush=True)
 wins=d['windows']; assert wins, d
 wid=wins[0]['id']; print('WINDOW',wid,flush=True)
 def run(mode,dur=25):
  client.stdin.write(f'window 1 {wid}\n'); client.stdin.flush(); time.sleep(2)
  out=open(P/f'logs/single-{mode}.jsonl','w'); err=open(P/f'logs/single-{mode}.stderr','w')
  c=sp.Popen(['python3',str(P/'consumer.py'),'1',mode],stdout=out,stderr=err)
  time.sleep(dur); c.terminate(); c.wait(5); out.close(); err.close()
  client.stdin.write('del 1\n'); client.stdin.flush(); time.sleep(1)
  print('DONE',mode,flush=True)
 for mode in ['dma','sys']:
  run(mode,30)
 # custom cuda pipeline via direct consumer variant
 client.stdin.write(f'window 2 {wid}\n');client.stdin.flush();time.sleep(2)
 out=open(P/'logs/single-cuda.jsonl','w');err=open(P/'logs/single-cuda.stderr','w')
 code="""import sys,time,json,signal,gi\ngi.require_version('Gst','1.0');from gi.repository import Gst,GLib\nGst.init(None); node=sys.argv[1]\np=Gst.parse_launch(f'pipewiresrc name=src path={node} do-timestamp=true ! video/x-raw(memory:DMABuf) ! cudaupload ! nvh264enc preset=p1 tune=ultra-low-latency bitrate=6000 ! fakesink name=sink sync=false signal-handoffs=true')\ns={'n':0,'t':time.monotonic()}; p.get_by_name('sink').connect('handoff',lambda *a:s.__setitem__('n',s['n']+1)); loop=GLib.MainLoop(); last=[0,time.monotonic()]\ndef tick():\n t=time.monotonic(); print(json.dumps({'t':t,'fps':(s['n']-last[0])/(t-last[1]),'frames':s['n']}),flush=True);last[:]=[s['n'],t];return True\ndef bus(_,m):\n if m.type==Gst.MessageType.ERROR:\n  e,d=m.parse_error();print(json.dumps({'error':str(e),'debug':d}),flush=True);loop.quit()\np.get_bus().add_signal_watch();p.get_bus().connect('message',bus);GLib.timeout_add(1000,tick);p.set_state(Gst.State.PLAYING);loop.run();p.set_state(Gst.State.NULL)\n"""
 (P/'cuda_cons.py').write_text(code)
 c=sp.Popen(['python3',str(P/'cuda_cons.py'),'2'],stdout=out,stderr=err);time.sleep(30);c.terminate();c.wait(5);out.close();err.close()
finally:
 try: client.stdin.write('quit\n');client.stdin.flush();client.wait(5)
 except: client.kill()
 try: os.killpg(app.pid,signal.SIGTERM)
 except: pass
 try: app.wait(5)
 except: app.kill()
