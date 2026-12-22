"""One KWin screencast per worker. The caller owns any supplied PipeWire node."""
import logging
from pathlib import Path
import os
import selectors
import struct
import sys
import subprocess
import threading
import time

_HEADER = struct.Struct("!IQII")
_LOG = logging.getLogger(__name__)
_HELPER = Path(__file__).resolve().with_name("kuest-capture")


class _StreamError(RuntimeError):
    pass


def _pipeline(source, bitrate, gpu):
    from gi.repository import Gst

    # KWin reports variable rate and no pixel aspect ratio. Specify square
    # pixels before fixing the size, and never wait for a second frame.
    if gpu:
        upload = ("video/x-raw(memory:DMABuf) ! glupload ! glcolorconvert ! "
                  "video/x-raw(memory:GLMemory),format=RGBA")
        scale = "glcolorscale ! video/x-raw(memory:GLMemory),format=RGBA"
        encoder = ("nvh264enc preset=p1 tune=ultra-low-latency zerolatency=true "
                   "bframes=0 gop-size=60")
    else:
        upload = "video/x-raw"
        scale = "videoconvertscale ! video/x-raw,format=NV12"
        encoder = ("x264enc speed-preset=ultrafast tune=zerolatency threads=2 "
                   "bframes=0 key-int-max=60")

    # Stepped caps let the scaler choose even dimensions at the source
    # aspect ratio, including when Quest AVC decoding requires at least 96x96.
    # Drop only raw frames under pressure, never encoded reference frames.
    return Gst.parse_launch(
        f"{source} ! {upload} ! "
        "capssetter caps=video/x-raw,pixel-aspect-ratio=1/1,framerate=60/1 ! "
        "videorate drop-only=true max-rate=60 ! "
        "queue max-size-buffers=1 leaky=downstream ! "
        f"{scale},width=(int)[96,4096,2],height=(int)[96,4096,2],pixel-aspect-ratio=1/1 ! "
        f"{encoder} bitrate={bitrate} ! h264parse config-interval=-1 ! "
        "video/x-h264,stream-format=byte-stream,alignment=au ! "
        "appsink name=out sync=false max-buffers=2 enable-last-sample=false"
    )



def _encode(node, bitrate, gpu):
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    Gst.init(None)
    source = (f"pipewiresrc path={node} do-timestamp=true keepalive-time=250 "
              "on-disconnect=error")
    pipeline = _pipeline(source, bitrate, gpu)
    try:
        sink = pipeline.get_by_name("out")
        bus = pipeline.get_bus()
        state = pipeline.set_state(Gst.State.PLAYING)
        while True:
            msg = bus.pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if msg:
                if msg.type == Gst.MessageType.EOS:
                    return
                raise _StreamError(msg.parse_error()[0].message)
            if state == Gst.StateChangeReturn.FAILURE:
                raise _StreamError("Could not start pipeline")
            sample = sink.emit("try-pull-sample", 100 * Gst.MSECOND)
            if sample is None:
                continue
            buf = sample.get_buffer()
            caps = sample.get_caps().get_structure(0)
            sys.stdout.buffer.write(_HEADER.pack(
                buf.get_size(), time.monotonic_ns() // 1000,
                caps.get_value("width"), caps.get_value("height")))
            sys.stdout.buffer.write(buf.extract_dup(0, buf.get_size()))
            sys.stdout.buffer.flush()
    finally:
        pipeline.set_state(Gst.State.NULL)


def _reap(process):
    process.terminate()
    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    process.stdout.close()


class Capture:
    """A single-use capture. The frame callback runs on the capture thread."""

    def __init__(self, uuid, on_frame, bitrate=6000, *, node=None):
        if (uuid is None) == (node is None):
            raise ValueError("Supply either a window UUID or a PipeWire node")
        self.uuid = uuid
        self.node = int(node) if node is not None else None
        self.bitrate = int(bitrate)
        self.on_frame = on_frame
        self.failed = False
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name=f"capture-{uuid or node}")

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join()

    def _run(self):
        helper = None
        try:
            with selectors.DefaultSelector() as events:
                node = self.node
                if node is None:
                    helper = subprocess.Popen([_HELPER, str(self.uuid)], stdout=subprocess.PIPE)
                    events.register(helper.stdout, selectors.EVENT_READ)
                    deadline = time.monotonic() + 5
                    while not self._stop.is_set():
                        if events.select(0.05):
                            line = helper.stdout.readline()
                            if not line.startswith(b"created "):
                                raise RuntimeError(line.strip() or "KWin capture exited")
                            node = int(line.split()[1])
                            break
                        if time.monotonic() >= deadline:
                            raise TimeoutError("No PipeWire node from KWin")

                if self._stop.is_set():
                    return
                try:
                    self._stream(node, events, "nvenc")
                except _StreamError as exc:
                    if not self._stop.is_set():
                        _LOG.warning("Node %s switching to x264: %s", node, exc)
                        self._stream(node, events, "x264")
        except Exception:
            if not self._stop.is_set():
                self.failed = True
                _LOG.exception("Capture failed for %s", self.uuid or self.node)
        finally:
            if helper is not None:
                _reap(helper)

    def _stream(self, node, events, encoder):
        # pipewiresrc can block even in set_state(NULL) after losing its
        # target. Isolate native teardown so stop and fallback stay bounded.
        process = subprocess.Popen(
            [sys.executable, __file__, str(node), str(self.bitrate), encoder],
            stdout=subprocess.PIPE)
        try:
            events.register(process.stdout, selectors.EVENT_READ)
            pending = bytearray()
            deadline = time.monotonic() + 5
            while not self._stop.is_set():
                for key, _ in events.select(0.05):
                    if key.fileobj is not process.stdout:
                        raise RuntimeError(key.fileobj.readline().strip() or "KWin exited")
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        raise _StreamError(f"{encoder} exited")
                    pending.extend(chunk)
                    while len(pending) >= _HEADER.size and not self._stop.is_set():
                        size, pts, width, height = _HEADER.unpack_from(pending)
                        end = _HEADER.size + size
                        if len(pending) < end:
                            break
                        self.on_frame(bytes(pending[_HEADER.size:end]), pts, width, height)
                        del pending[:end]
                        deadline = time.monotonic() + 5
                if time.monotonic() >= deadline:
                    raise _StreamError("No encoded frame for five seconds")
        finally:
            events.unregister(process.stdout)
            _reap(process)


if __name__ == "__main__":
    try:
        _encode(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3] == "nvenc")
    except Exception as error:
        sys.exit(f"Capture node {sys.argv[1]} ({sys.argv[3]}): {error}")
