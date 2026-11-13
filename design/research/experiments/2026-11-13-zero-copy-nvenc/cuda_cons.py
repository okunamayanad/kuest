import sys,time,json,gi
from gi.repository import Gst,GLib
gi.require_version('Gst','1.0');Gst.init(None); node=sys.argv[1]
p=Gst.parse_launch(f'pipewiresrc name=src path={node} do-timestamp=true ! video/x-raw(memory:DMABuf) ! cudaupload ! nvh264enc preset=p1 tune=ultra-low-latency bitrate=6000 ! fakesink name=sink sync=false signal-handoffs=true')
s={'n':0};p.get_by_name('sink').connect('handoff',lambda *a:s.__setitem__('n',s['n']+1));loop=GLib.MainLoop(); last=[0,time.monotonic()]
def tick():
 t=time.monotonic();print(json.dumps({'t':t,'frames':s['n'],'fps':(s['n']-last[0])/(t-last[1])}),flush=True);last[:]=[s['n'],t];return True
def bus(_,m):
 if m.type==Gst.MessageType.ERROR:
  e,d=m.parse_error();print(json.dumps({'error':str(e),'debug':d}),flush=True);loop.quit()
p.get_bus().add_signal_watch();p.get_bus().connect('message',bus);GLib.timeout_add(1000,tick);p.set_state(Gst.State.PLAYING);loop.run();p.set_state(Gst.State.NULL)
