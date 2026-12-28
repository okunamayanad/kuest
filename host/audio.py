"""Authenticated USB or pinned TLS, session-scoped PCM audio bridge.

PipeWire's Pulse-compatible pipe sink/source modules provide normal desktop
devices. No default is selected and no physical microphone is opened on Linux.
"""
import contextlib
import hmac
import logging
import os
import secrets
import select
import shutil
import socket
import ssl
import time
import subprocess
import tempfile
import threading

log = logging.getLogger("kuest.audio")
RATE = 48000
SPEAKER_BYTES = RATE * 2 * 2 // 50  # 20 ms, stereo signed 16-bit LE
MIC_BYTES = RATE * 2 // 50          # 20 ms, mono signed 16-bit LE
MAGIC = b"KUA1"
TOKEN_BYTES = 32
LAN_AUDIO_PORT = 19004
ACK = b"\x06"


def recv_exact(sock, length):
    data = bytearray()
    while len(data) < length:
        part = sock.recv(length - len(data))
        if not part:
            raise EOFError("audio connection closed")
        data.extend(part)
    return bytes(data)


def authenticate(sock, token):
    """Read the fixed-size hello before opening or exporting any audio device."""
    header = recv_exact(sock, len(MAGIC) + TOKEN_BYTES + 1)
    if (header[:4] != MAGIC or not hmac.compare_digest(header[4:-1], token)
            or header[-1] not in (0, 1)):
        raise ValueError("invalid audio handshake")
    return bool(header[-1])


class PipeDevices:
    """Own exactly the two virtual endpoints for one authenticated connection."""
    def __init__(self, microphone):
        self.microphone = microphone
        self.speaker_fd = self.mic_fd = None
        self.modules = []
        self.directory = None

    @staticmethod
    def pactl(*args):
        return subprocess.run(["pactl", *args], check=True, capture_output=True,
                              text=True, timeout=5).stdout.strip()

    def load(self, module, *args):
        self.modules.append(int(self.pactl("load-module", module, *args)))

    def __enter__(self):
        try:
            self.directory = tempfile.TemporaryDirectory(
                prefix="kuest-audio-", dir=os.environ.get("XDG_RUNTIME_DIR"))
            speaker = os.path.join(self.directory.name, "speaker")
            os.mkfifo(speaker, 0o600)
            # Keep both ends open without blocking when there is no consumer.
            self.speaker_fd = os.open(speaker, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
            self.load("module-pipe-sink", "file=" + speaker,
                      "sink_name=kuest_headset", 'sink_properties=\'device.description="Kuest Headset"\'',
                      "format=s16le", "rate=48000", "channels=2",
                      "channel_map=front-left,front-right")
            if self.microphone:
                try:
                    mic = os.path.join(self.directory.name, "microphone")
                    os.mkfifo(mic, 0o600)
                    self.mic_fd = os.open(mic, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
                    self.load("module-pipe-source", "file=" + mic,
                              "source_name=kuest_microphone",
                              'source_properties=\'device.description="Kuest Microphone"\'',
                              "format=s16le", "rate=48000", "channels=1", "channel_map=mono")
                except (OSError, subprocess.SubprocessError, ValueError):
                    # A source backend failure must not sacrifice PC playback.
                    log.warning("Kuest microphone source unavailable; playback only")
                    self.microphone = False
                    if self.mic_fd is not None:
                        os.close(self.mic_fd)
                        self.mic_fd = None
            return self
        except BaseException:
            self.close()
            raise

    def close(self):
        # Only unload the module IDs returned by our own pactl calls.
        for module in reversed(self.modules):
            try:
                self.pactl("unload-module", str(module))
            except (OSError, subprocess.SubprocessError):
                log.warning("could not unload Kuest audio module %s", module)
        self.modules.clear()
        for attr in ("speaker_fd", "mic_fd"):
            fd = getattr(self, attr)
            if fd is not None:
                os.close(fd)
                setattr(self, attr, None)
        if self.directory is not None:
            self.directory.cleanup()
            self.directory = None

    def __exit__(self, *_):
        self.close()


class DeviceLease:
    """Keep desktop endpoints across authenticated transport reconnects."""
    def __init__(self, factory=PipeDevices):
        self.factory = factory
        self.device = None
        self.requested = None
        self.lock = threading.Lock()

    @contextlib.contextmanager
    def __call__(self, microphone):
        with self.lock:
            if self.device is None or self.requested != microphone:
                self._close()
                self.device = self.factory(microphone).__enter__()
                self.requested = microphone
            # Discard stale playback from the transport outage.
            for _ in range(32):
                try:
                    if not os.read(self.device.speaker_fd, SPEAKER_BYTES):
                        break
                except BlockingIOError:
                    break
            yield self.device

    def _close(self):
        if self.device is not None:
            self.device.__exit__(None, None, None)
            self.device = None
        self.requested = None

    def close(self):
        with self.lock:
            self._close()


class AudioServer:
    """An independent connection; audio cannot block the control/video writer."""
    def __init__(self, port, devices=PipeDevices, address="127.0.0.1", tls=None):
        self.token = secrets.token_bytes(TOKEN_BYTES)
        self.tls = tls
        if tls is None and address != "127.0.0.1":
            raise ValueError("plaintext audio must be USB loopback")
        self.listener = socket.create_server((address, port), backlog=1)
        self.listener.settimeout(.25)
        self.port = self.listener.getsockname()[1]
        self.devices = devices
        self.stopped = threading.Event()
        self.lock = threading.Lock()
        self.connection = None
        self.worker = threading.Thread(target=self.run, name="kuest-audio", daemon=True)

    @classmethod
    def start(cls, port, **kwargs):
        if port is None or not shutil.which("pactl"):
            return None
        try:
            server = cls(port, **kwargs)
        except OSError:
            log.warning("Audio port unavailable; video remains enabled")
            return None
        server.worker.start()
        return server

    def offer(self):
        # Only sent over the authenticated USB/pinned TLS control session.
        return {"audio_port": self.port, "audio_token": self.token.hex()}

    @staticmethod
    def disconnect(sock):
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_RDWR)
        sock.close()

    def close(self):
        if self.stopped.is_set():
            return
        self.stopped.set()
        self.listener.close()
        with self.lock:
            if self.connection is not None:
                self.disconnect(self.connection)
        # Disconnect unblocks both directions; module cleanup has bounded
        # pactl calls (two modules at most).
        self.worker.join(12)
        if self.worker.is_alive():
            log.warning("Kuest audio cleanup still pending")

    def run(self):
        while not self.stopped.is_set():
            try:
                conn, _ = self.listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with self.lock:
                if self.stopped.is_set():
                    self.disconnect(conn)
                    return
                self.connection = conn
            try:
                if self.tls is not None:
                    with self.lock:
                        if self.stopped.is_set():
                            return
                        conn.settimeout(3)
                        conn = self.tls.wrap_socket(conn, server_side=True, do_handshake_on_connect=False)
                        self.connection = conn
                    conn.do_handshake()
                self.serve(conn)
            except (OSError, EOFError, ValueError, subprocess.SubprocessError):
                if not self.stopped.is_set():
                    log.info("Audio connection ended or unavailable")
            finally:
                with self.lock:
                    if self.connection is conn:
                        self.connection = None
                    self.disconnect(conn)

    def serve(self, conn):
        conn.settimeout(3)
        microphone = authenticate(conn, self.token)
        if self.stopped.is_set():
            return
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 16384)
        with self.devices(microphone) as devices:
            if self.stopped.is_set():
                return
            microphone = devices.microphone
            conn.sendall(ACK + bytes([microphone]))
            conn.settimeout(.5)
            log.info("%s audio connected (headset=%s, microphone=%s)",
                     "Wi-Fi" if self.tls else "USB", True, microphone)
            if self.tls is not None:
                return self.tls_duplex(conn, devices, microphone)
            finished = threading.Event()

            def receive():
                pending = bytearray()
                try:
                    while not (self.stopped.is_set() or finished.is_set()):
                        try:
                            data = conn.recv(MIC_BYTES)
                        except TimeoutError:
                            continue
                        if not data or not microphone:
                            return
                        pending.extend(data)
                        while len(pending) >= MIC_BYTES:
                            frame = bytes(pending[:MIC_BYTES])
                            del pending[:MIC_BYTES]
                            # A frame fits PIPE_BUF, so it is either fully
                            # written or dropped if no PC app is recording.
                            try:
                                os.write(devices.mic_fd, frame)
                            except BlockingIOError:
                                pass
                except OSError:
                    pass
                finally:
                    finished.set()
                    with contextlib.suppress(OSError):
                        conn.shutdown(socket.SHUT_RDWR)

            receiver = threading.Thread(target=receive, name="kuest-audio-mic", daemon=True)
            receiver.start()
            try:
                while not (self.stopped.is_set() or finished.is_set()):
                    ready, _, _ = select.select([devices.speaker_fd], [], [], .1)
                    if not ready:
                        continue
                    try:
                        data = os.read(devices.speaker_fd, SPEAKER_BYTES)
                    except BlockingIOError:
                        continue
                    if data:
                        conn.sendall(data)
            finally:
                finished.set()
                with contextlib.suppress(OSError):
                    conn.shutdown(socket.SHUT_RDWR)
                receiver.join(2)

    def tls_duplex(self, conn, devices, microphone):
        """One thread owns OpenSSL I/O; bound pending PCM and handle SSL readiness."""
        conn.setblocking(False)
        pending = None
        microphone_buffer = bytearray()
        write_needs_read = read_needs_write = False
        pending_since = 0
        while not self.stopped.is_set():
            buffered = bool(conn.pending())
            readers = [conn]
            if pending is None:
                readers.append(devices.speaker_fd)
            readable, writable, _ = select.select(
                readers, [conn] if pending is not None or read_needs_write else [],
                [], 0 if buffered else .025)
            if pending is None and devices.speaker_fd in readable:
                try:
                    data = os.read(devices.speaker_fd, SPEAKER_BYTES)
                except BlockingIOError:
                    data = b""
                if data:
                    pending, pending_since = memoryview(data), time.monotonic()
            if pending is not None:
                if time.monotonic() - pending_since > 1:
                    return
                if not read_needs_write and ((write_needs_read and (conn in readable or buffered))
                        or (not write_needs_read and conn in writable)):
                    try:
                        written = conn.send(pending)
                        if written <= 0:
                            return
                        pending = pending[written:] if written < len(pending) else None
                        write_needs_read = False
                    except ssl.SSLWantReadError:
                        write_needs_read = True
                    except ssl.SSLWantWriteError:
                        write_needs_read = False
            if not write_needs_read and (conn in readable or buffered or
                                        (read_needs_write and conn in writable)):
                try:
                    data = conn.recv(MIC_BYTES)
                    if not data or not microphone:
                        return
                    read_needs_write = False
                    microphone_buffer.extend(data)
                    while len(microphone_buffer) >= MIC_BYTES:
                        frame = bytes(microphone_buffer[:MIC_BYTES])
                        del microphone_buffer[:MIC_BYTES]
                        try:
                            os.write(devices.mic_fd, frame)
                        except BlockingIOError:
                            pass
                except ssl.SSLWantReadError:
                    read_needs_write = False
                except ssl.SSLWantWriteError:
                    read_needs_write = True
