"""Count per-window H.264 buffers through a loopback RTP receiver on the same GPU."""
import argparse
import csv
import json
import signal
import time

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst

parser = argparse.ArgumentParser()
parser.add_argument("node", type=int)
parser.add_argument("--sample", help="save six seconds of received H.264 access units and their arrival times")
args = parser.parse_args()
Gst.init(None)
loop = GLib.MainLoop()
receiver = Gst.parse_launch(
    'udpsrc name=udp address=127.0.0.1 port=0 buffer-size=2097152 '
    'caps="application/x-rtp,media=video,clock-rate=90000,encoding-name=H264,payload=96" '
    '! rtpjitterbuffer latency=20 ! rtph264depay ! h264parse name=parser '
    '! video/x-h264,stream-format=byte-stream,alignment=au ! nvh264dec '
    '! video/x-raw(memory:CUDAMemory) ! fakesink name=decoded sync=false enable-last-sample=false'
)
receiver.set_state(Gst.State.PLAYING)
receiver.get_state(100 * Gst.MSECOND)
port = receiver.get_by_name("udp").get_property("port")
sender = Gst.parse_launch(
    f'pipewiresrc name=src path={args.node} do-timestamp=true ! video/x-raw(memory:DMABuf) '
    '! glupload ! glcolorconvert ! video/x-raw(memory:GLMemory),format=RGBA '
    '! nvh264enc name=enc preset=p1 tune=ultra-low-latency bitrate=6000 gop-size=60 '
    f'! rtph264pay config-interval=-1 pt=96 ! udpsink host=127.0.0.1 port={port} sync=false async=false'
)
totals = {"captured": 0, "encoded": 0}
failed = False


def count(pad, info, stage):
    totals[stage] += 1
    return Gst.PadProbeReturn.OK


def on_error(bus, message):
    global failed
    failed = True
    print(json.dumps({"error": str(message.parse_error())}), flush=True)
    loop.quit()


def sample():
    caps = sender.get_by_name("src").get_static_pad("src").get_current_caps()
    decoded = receiver.get_by_name("decoded").get_property("stats").get_value("rendered")
    print(json.dumps(dict(t=time.monotonic(), **totals, decoded=decoded,
                          caps=caps.to_string() if caps else None)), flush=True)
    return True


for element, stage in (("src", "captured"), ("enc", "encoded")):
    sender.get_by_name(element).get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, count, stage)

if args.sample:
    video = open(args.sample + ".h264", "wb")
    clock = open(args.sample + ".csv", "w", newline="")
    writer = csv.writer(clock)
    writer.writerow(("monotonic_s", "bytes"))
    first = None

    def save(pad, info):
        global first
        now = time.monotonic()
        buffer = info.get_buffer()
        if first is None:
            if now < ready or buffer.has_flags(Gst.BufferFlags.DELTA_UNIT):
                return Gst.PadProbeReturn.OK
            first = now
        if now - first > 6:
            return Gst.PadProbeReturn.REMOVE
        video.write(buffer.extract_dup(0, buffer.get_size()))
        writer.writerow((now, buffer.get_size()))
        return Gst.PadProbeReturn.OK

    ready = time.monotonic() + 9
    receiver.get_by_name("parser").get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, save)

for pipeline in (sender, receiver):
    bus = pipeline.get_bus()
    bus.add_signal_watch()
    bus.connect("message::error", on_error)
signal.signal(signal.SIGTERM, lambda *_: loop.quit())
GLib.timeout_add(1000, sample)
try:
    sender.set_state(Gst.State.PLAYING)
    loop.run()
finally:
    sender.set_state(Gst.State.NULL)
    receiver.set_state(Gst.State.NULL)
    if args.sample:
        video.close()
        clock.close()
raise SystemExit(int(failed))
