#!/usr/bin/env python3
import sys,time,json,signal,threading
import gi
gi.require_version('Gst','1.0');from gi.repository import Gst,GLib
Gst.init(None)
node,mode=sys.argv[1:3]
source=f'pipewiresrc name=src path={node} do-timestamp=true ! '
if mode=='dma': pipeline=source+'video/x-raw(memory:DMABuf) ! glupload ! glcolorconvert ! video/x-raw(memory:GLMemory),format=RGBA ! nvh264enc preset=p1 tune=ultra-low-latency bitrate=6000 ! fakesink name=sink sync=false signal-handoffs=true'
elif mode=='raw':pipeline=source+'fakesink name=sink sync=false signal-handoffs=true'
else:pipeline=source+'videoconvert ! video/x-raw,format=NV12 ! nvh264enc preset=p1 tune=ultra-low-latency bitrate=6000 ! fakesink name=sink sync=false signal-handoffs=true'
print(json.dumps({'pipeline':pipeline}),flush=True)
p=Gst.parse_launch(pipeline);state={'frames':0,'srcframes':0,'last':None,'gap':0};lock=threading.Lock();start=time.monotonic()
def buf(pad,info):
 t=time.monotonic()
 with lock:
  state['srcframes']+=1
  if state['last']:state['gap']=max(state['gap'],t-state['last'])
  state['last']=t
 return Gst.PadProbeReturn.OK
p.get_by_name('src').get_static_pad('src').add_probe(Gst.PadProbeType.BUFFER,buf)
def handoff(*a):
 with lock:state['frames']+=1
p.get_by_name('sink').connect('handoff',handoff)
loop=GLib.MainLoop();last=time.monotonic();lastn=lasts=0;capsprinted=False
def tick():
 global last,lastn,lasts,capsprinted
 t=time.monotonic()
 with lock:
  n=state['frames'];s=state['srcframes'];g=state['gap'];state['gap']=0
 print(json.dumps({'t':t,'elapsed':t-start,'frames':n,'fps':(n-lastn)/(t-last),'source_fps':(s-lasts)/(t-last),'max_gap_ms':g*1000}),flush=True)
 if not capsprinted:
  c=p.get_by_name('src').get_static_pad('src').get_current_caps()
  if c:print(json.dumps({'source_caps':c.to_string()}),flush=True);capsprinted=True
 last=t;lastn=n;lasts=s
 return True
def bus(bus,msg):
 if msg.type==Gst.MessageType.ERROR:
  e,d=msg.parse_error();print(json.dumps({'error':str(e),'debug':d}),flush=True);loop.quit()
b=p.get_bus();b.add_signal_watch();b.connect('message',bus)
signal.signal(signal.SIGTERM,lambda *a:loop.quit());GLib.timeout_add(1000,tick)
p.set_state(Gst.State.PLAYING)
try:loop.run()
finally:p.set_state(Gst.State.NULL)
