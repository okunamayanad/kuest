#!/usr/bin/env python3
"""Start a real headset session only after a local ADB-forwarded handshake."""
import argparse
import contextlib
import json
import logging
from pathlib import Path
import queue
import signal
import socket
import struct
import sys
import threading
import time

from audio import AudioServer
from cleanup import OutputCleanup
from kuest_host import Session
from media import Capture
from outputs import Outputs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kwin"))
from desktop import Desktop

log = logging.getLogger("kuest")


class Link:
    """Single writer lock per headset, bounded control queue, no UI/network coupling."""
    def __init__(self, sock):
        self.sock = sock
        self.sock.settimeout(5)
        self.writer = threading.Lock()
        self.inbox = queue.Queue(1024)
        self.closed = threading.Event()
        self.reader = threading.Thread(target=self.read, daemon=True)

    def read(self):
        try:
            with self.sock.makefile("rb") as source:
                while not self.closed.is_set():
                    raw = source.readline(8192)
                    if not raw or not raw.endswith(b"\n"):
                        break
                    cmd = json.loads(raw)
                    if not isinstance(cmd, dict) or not isinstance(cmd.get("type"), str):
                        break
                    self.inbox.put(cmd, timeout=1)
        except (ValueError, OSError, queue.Full):
            log.info("Quest control channel interrupted")
        finally:
            self.closed.set()

    def send(self, packet):
        if not self.closed.is_set():
            try:
                with self.writer:
                    self.sock.sendall(packet)
            except OSError:
                self.closed.set()

    def control(self, kind, **data):
        self.send((json.dumps(dict(type=kind, **data)) + "\n").encode())

    def frame(self, packet):
        self.send(packet)

    def close(self):
        self.closed.set()
        with contextlib.suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        self.reader.join(2)


def serve(sock, args, stopping):
    link = Link(sock)
    link.reader.start()
    with contextlib.ExitStack() as stack:
        stack.callback(link.close)
        try:
            hello = link.inbox.get(timeout=5)
        except queue.Empty:
            return
        if hello.get("type") != "hello" or hello.get("version") != 1:
            return
        audio = None
        if hello.get("audio_v1") is True:
            audio = AudioServer.start(args.audio_port)
            if audio is not None:
                stack.callback(audio.close)
        link.control("welcome", version=1, **(audio.offer() if audio else {}))
        cleanup = OutputCleanup()
        desktop = Desktop()
        stack.callback(cleanup.finish)
        desktop.start()
        stack.callback(desktop.close)
        outputs = Outputs(desktop, cleanup)
        stack.callback(outputs.close)
        session = Session(desktop, outputs, link, Capture, limit=args.limit,
                          pids=args.pid, bitrate=args.bitrate,
                          dock_regions=hello.get("dock_regions") is True,
                          focus_sync=hello.get("focus_sync") is True)
        stack.callback(session.close)
        if audio:
            stack.callback(audio.close)  # stop audio before desktop restoration
        stack.callback(link.control, "off")
        log.info("Quest connected, entering headset mode")
        next_scan = next_ping = 0
        while session.running and not stopping.is_set() and not link.closed.is_set():
            now = time.monotonic()
            if now >= next_ping:
                link.control("ping")
                next_ping = now + 1
            if now >= next_scan:
                session.reconcile()
                next_scan = time.monotonic() + (.08 if session.dock_regions else .20)
            try:
                cmd = link.inbox.get(timeout=.025)
            except queue.Empty:
                continue
            session.command(cmd)
        if not session.running:
            stopping.set()


def legacy(sock, args, stopping):
    """The original single-window, length-prefixed AVC path for older APKs."""
    def frame(data, *_):
        sock.sendall(struct.pack("!I", len(data)) + data)
    cap = Capture(args.window, frame, bitrate=args.bitrate)
    cap.start()
    try:
        while not stopping.wait(.2) and not cap.failed:
            pass
    finally:
        cap.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window", help="legacy single-window capture for older APKs")
    parser.add_argument("--port", type=int)
    parser.add_argument("--audio-port", type=int,
                        help="separate loopback USB audio port, mapped by launcher")
    parser.add_argument("--bitrate", type=int, default=6000, help="kbit/s per window")
    parser.add_argument("--pid", type=int, action="append", help="limit a live test to these app PIDs")
    parser.add_argument("--limit", type=int, default=11, choices=range(1, 12))
    parser.add_argument("--once", action="store_true", help="exit after first disconnect")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    stopping = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stopping.set())
    port = args.port or (9001 if args.window else 19001)
    with socket.create_server(("127.0.0.1", port), backlog=1) as server:
        server.settimeout(.3)
        log.info("Waiting for Quest on localhost:%d", port)
        while not stopping.is_set():
            try:
                client, _ = server.accept()
            except TimeoutError:
                continue
            with client:
                client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                (legacy if args.window else serve)(client, args, stopping)
            log.info("Session closed, desktop restored")
            if args.once:
                break


if __name__ == "__main__":
    main()
