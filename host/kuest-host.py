#!/usr/bin/env python3
"""Start a logical headset session over USB or authenticated pinned TLS."""
import argparse
import contextlib
import json
import ipaddress
import logging
from pathlib import Path
import queue
import secrets
import select
import signal
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time

from audio import AudioServer, DeviceLease, LAN_AUDIO_PORT
from cleanup import OutputCleanup
from inhibit import IdleInhibitor
from kuest_host import Session
from media import Capture
from outputs import Outputs
from transport import Admissions, Pairing, LAN_PORT, RESUME_GRACE, lan_address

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
        self.sock.close()



class TlsLink(Link):
    """Single owner of the SSL object: OpenSSL read/write may require each other.

    Video producers enqueue complete records. A bounded queue backpressures
    producers; congestion disconnects rather than silently discarding an AVC
    reference frame. USB keeps its existing direct writer.
    """
    def __init__(self, sock):
        super().__init__(sock)
        self.outbox = queue.Queue(24)
        self.reader = threading.Thread(target=self.io, daemon=True)

    def send(self, packet):
        if self.closed.is_set():
            return
        try:
            # Respect per-stream record order. Don't hold this across socket I/O.
            with self.writer:
                if not self.closed.is_set():
                    self.outbox.put(packet, timeout=1)
        except queue.Full:
            log.warning("Quest TLS transport congested; reconnecting")
            self.closed.set()

    def control(self, kind, **data):
        super().control(kind, **data)
        if kind == "off":
            # Graceful shutdown should reach the headset, unlike a link loss.
            deadline = time.monotonic() + 1
            while (self.outbox.unfinished_tasks and not self.closed.is_set()
                   and time.monotonic() < deadline):
                self.closed.wait(.01)

    def io(self):
        pending = None
        inbound = bytearray()
        last_input = time.monotonic()
        write_needs_read = read_needs_write = False
        try:
            self.sock.setblocking(False)
            while not self.closed.is_set():
                if time.monotonic() - last_input > 5:
                    break
                if pending is None:
                    try:
                        pending = memoryview(self.outbox.get_nowait())
                    except queue.Empty:
                        pass
                # SSL read may have decrypted bytes even without OS readiness.
                buffered = bool(self.sock.pending())
                readable, writable, _ = select.select(
                    [self.sock], [self.sock] if pending is not None or read_needs_write else [],
                    [], 0 if buffered else .01)

                # Retry an operation needing the opposite readiness first.
                if pending is not None and not read_needs_write and (
                        (write_needs_read and (readable or buffered))
                        or (not write_needs_read and writable)):
                    try:
                        sent = self.sock.send(pending)
                        if sent <= 0:
                            break
                        pending = pending[sent:] if sent < len(pending) else None
                        if pending is None:
                            self.outbox.task_done()
                        write_needs_read = False
                    except ssl.SSLWantReadError:
                        write_needs_read = True
                    except ssl.SSLWantWriteError:
                        write_needs_read = False
                if not write_needs_read and (readable or buffered or (read_needs_write and writable)):
                    try:
                        data = self.sock.recv(16384)
                        if not data:
                            break
                        last_input = time.monotonic()
                        read_needs_write = False
                        inbound.extend(data)
                        while (end := inbound.find(b"\n")) >= 0:
                            if end >= 8192:
                                raise ValueError("control record too long")
                            cmd = json.loads(inbound[:end])
                            del inbound[:end + 1]
                            if not isinstance(cmd, dict) or not isinstance(cmd.get("type"), str):
                                raise ValueError("invalid control record")
                            self.inbox.put(cmd, timeout=1)
                        if len(inbound) >= 8192:
                            raise ValueError("control record too long")
                    except ssl.SSLWantReadError:
                        read_needs_write = False
                    except ssl.SSLWantWriteError:
                        read_needs_write = True
        except (OSError, ValueError, queue.Full):
            log.info("Quest TLS channel interrupted")
        finally:
            self.closed.set()


def serve(peer, args, stopping, admissions):
    """A logical desktop session survives a brief transport change."""
    session_id = secrets.token_urlsafe(24)
    resumable = peer.hello.get("transport_switch") is True
    transport = peer.transport
    audio = None
    audio_devices = DeviceLease()
    def close_audio():
        nonlocal audio
        if audio is not None:
            audio.close()
            audio = None

    def attach(new_peer, resumed, slots):
        nonlocal audio
        close_audio()
        new_link = (TlsLink if isinstance(new_peer.sock, ssl.SSLSocket) else Link)(new_peer.sock)
        welcome = dict(version=1, session=session_id, resumed=resumed,
                       transport=new_peer.transport, slots=slots)
        if (new_peer.transport == "usb" and admissions.pairing
                and new_peer.hello.get("transport_switch") is True):
            welcome["pairing"] = admissions.pairing.bootstrap()
        # USB v1 remains compatible. Wi-Fi requires v2 and the same
        # certificate-pinned, paired TLS control connection.
        if new_peer.transport == "usb" and new_peer.hello.get("audio_v1") is True:
            audio = AudioServer.start(getattr(args, "audio_port", None), devices=audio_devices)
        elif (new_peer.transport == "wifi" and new_peer.hello.get("audio_v2") is True
                and admissions.pairing and isinstance(new_peer.sock, ssl.SSLSocket)):
            audio = AudioServer.start(getattr(args, "lan_audio_port", LAN_AUDIO_PORT),
                                      devices=audio_devices, address=admissions.pairing.address,
                                      tls=admissions.pairing.context)
        if audio:
            welcome.update(audio.offer())
        new_link.control("welcome", **welcome)
        new_link.reader.start()
        log.info("Quest %s via %s", "resumed" if resumed else "connected",
                 new_peer.transport.upper())
        return new_link

    with contextlib.ExitStack() as stack:
        # Complete the network handshake before potentially slow KWin startup.
        stack.callback(audio_devices.close)
        link = attach(peer, False, [])
        stack.callback(link.close)
        stack.callback(close_audio)
        cleanup = OutputCleanup()
        desktop = Desktop()
        stack.callback(cleanup.finish)
        desktop.start()
        stack.callback(desktop.close)
        inhibitor = IdleInhibitor()
        stack.callback(inhibitor.close)
        inhibitor.start()
        native_input = peer.hello.get("native_input") is True and desktop.start_input_observer()
        log.info("Native input observer active=%s",native_input)
        outputs = Outputs(desktop, cleanup)
        stack.callback(outputs.close)
        session = Session(desktop, outputs, link, Capture, limit=args.limit,
                          pids=args.pid, bitrate=args.bitrate,
                          dock_regions=peer.hello.get("dock_regions") is True,
                          focus_sync=peer.hello.get("focus_sync") is True, native_input=native_input, minimize_initial=not args.pid)
        stack.callback(session.close)
        disconnected_at = None
        next_scan = next_ping = 0
        try:
            while session.running and not stopping.is_set():
                now = time.monotonic()
                if link.closed.is_set() and disconnected_at is None:
                    link.close()
                    close_audio()
                    if not resumable:
                        break
                    session.transport_suspend()
                    disconnected_at = time.monotonic()
                    log.info("Quest transport interrupted; preserving session for %ds",
                             RESUME_GRACE)
                if disconnected_at is not None and now - disconnected_at >= RESUME_GRACE:
                    log.info("Quest resume grace expired")
                    break
                candidate = admissions.get(timeout=0)
                if candidate:
                    matching = (resumable and candidate.hello.get("transport_switch") is True
                                and candidate.hello.get("session") == session_id)
                    allowed = matching and (disconnected_at is not None
                               or (transport == "wifi" and candidate.transport == "usb"))
                    if allowed:
                        if disconnected_at is None:
                            link.close()
                            session.transport_suspend()
                        link = attach(candidate, True, session.transport_manifest())
                        session.transport_resume(link)
                        transport = candidate.transport
                        disconnected_at = None
                        next_scan = next_ping = 0
                    else:
                        candidate.close()
                if disconnected_at is not None:
                    stopping.wait(.025)
                    continue
                session.process_native_input()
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
            if not link.closed.is_set():
                link.control("off")
        finally:
            close_audio()
            link.close()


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
    parser.add_argument("--lan-host", help="TLS LAN bind/advertise address or auto (default: disabled)")
    parser.add_argument("--lan-port", type=int, default=LAN_PORT)
    parser.add_argument("--lan-audio-port", type=int, default=LAN_AUDIO_PORT)
    parser.add_argument("--once", action="store_true", help="exit after first disconnect")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    stopping = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stopping.set())
    port = args.port or (9001 if args.window else 19001)
    if args.window:
        # Legacy capture remains loopback-only and does not understand pairing.
        with socket.create_server(("127.0.0.1", port), backlog=1) as server:
            server.settimeout(.3)
            while not stopping.is_set():
                try:
                    client, _ = server.accept()
                except TimeoutError:
                    continue
                with client:
                    client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    legacy(client, args, stopping)
                if args.once:
                    break
        return
    pairing = None
    if args.lan_host:
        address = lan_address() if args.lan_host == "auto" else args.lan_host
        try:
            ip = ipaddress.IPv4Address(address)
            usable = not (ip.is_unspecified or ip.is_loopback or ip.is_multicast
                          or ip == ipaddress.IPv4Address("255.255.255.255"))
            # Default local LAN only. Permit explicitly named Tailscale
            # CGNAT addresses later without ever publishing a public listener.
            usable = usable and (ip.is_private or
                (args.lan_host != "auto" and ip in ipaddress.IPv4Network("100.64.0.0/10")))
        except (ipaddress.AddressValueError, TypeError):
            usable = False
        if usable:
            try:
                pairing = Pairing(address, args.lan_port)
            except (OSError, ValueError, subprocess.SubprocessError):
                log.exception("Could not initialize LAN pairing; continuing USB-only")
        else:
            log.warning("No usable LAN route; continuing USB-only")
    try:
        admissions = Admissions(port, pairing)
    except OSError:
        if pairing is None:
            raise
        log.warning("Could not bind paired LAN endpoint; continuing USB-only")
        admissions = Admissions(port)
        pairing = None
    with admissions:
        if pairing:
            log.info("Paired TLS LAN endpoint %s:%d", pairing.address, pairing.port)
        log.info("Waiting for Quest on localhost:%d", port)
        while not stopping.is_set():
            peer = admissions.get(timeout=.3)
            if peer is None:
                continue
            try:
                serve(peer, args, stopping, admissions)
            finally:
                peer.close()
            log.info("Session closed, desktop restored")
            if args.once:
                break



if __name__ == "__main__":
    main()
