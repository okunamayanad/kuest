"""USB bootstrap, pinned TLS LAN transport and bounded authenticated admission."""
import contextlib
import hashlib
import json
import logging
import os
from pathlib import Path
import queue
import secrets
import socket
import ssl
import stat
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass

log = logging.getLogger("kuest")
HELLO_LIMIT = 8192
LAN_PORT = 19003
RESUME_GRACE = 12


def lan_address():
    """Ask the routing table for a source address; UDP connect sends no packet."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("1.1.1.1", 53))
            return probe.getsockname()[0]
        except OSError:
            return None


def read_hello(sock):
    # Read precisely the hello record, never buffer bytes needed by Link.
    data = bytearray()
    deadline = time.monotonic() + 3
    while len(data) < HELLO_LIMIT:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("hello deadline")
        sock.settimeout(remaining)
        part = sock.recv(1)
        if not part:
            raise ValueError("incomplete hello")
        if part == b"\n":
            message = json.loads(data)
            if (not isinstance(message, dict) or message.get("type") not in ("hello", "probe")
                    or message.get("version") != 1):
                raise ValueError("invalid hello")
            return message
        data.extend(part)
    raise ValueError("hello too large")


def private_file(path, content):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(content)


class Pairing:
    """One host identity, shared with the headset only over local ADB reverse."""
    def __init__(self, address, port=LAN_PORT, directory=None):
        self.address, self.port = address, port
        state = Path(directory or Path(os.environ.get("XDG_STATE_HOME",
                                                       Path.home() / ".local/state"))
                     / "kuest" / "transport")
        state.mkdir(parents=True, mode=0o700, exist_ok=True)
        info = state.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise ValueError("Kuest pairing directory must be a private owned directory")
        state.chmod(0o700)
        key, cert, token = (state / filename for filename in ("key.pem", "cert.pem", "token"))
        for filename in (key, cert, token):
            if filename.exists() or filename.is_symlink():
                st = filename.lstat()
                if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid():
                    raise ValueError("Kuest pairing files must be owned regular files")
                filename.chmod(0o600)
        if not key.exists() or not cert.exists():
            with tempfile.TemporaryDirectory(dir=state) as tmp:
                k, c = Path(tmp) / "key.pem", Path(tmp) / "cert.pem"
                subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048",
                                "-sha256", "-days", "3650", "-nodes",
                                "-subj", "/CN=Kuest paired host",
                                "-keyout", str(k), "-out", str(c)],
                               check=True, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=20)
                for source, dest in ((k, key), (c, cert)):
                    source.chmod(0o600)
                    os.replace(source, dest)
        if not token.exists():
            private_file(token, secrets.token_urlsafe(32).encode("ascii"))
        self.token = token.read_text(encoding="ascii").strip()
        if len(self.token) < 40:
            raise ValueError("invalid persisted pairing token")
        self.fingerprint = hashlib.sha256(
            ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.load_cert_chain(cert, key)

    def permits(self, hello):
        token = hello.get("pair_token")
        return (hello.get("transport_switch") is True and isinstance(token, str)
                and len(token) == len(self.token)
                and secrets.compare_digest(token.encode("utf-8"), self.token.encode("ascii")))

    def bootstrap(self):
        return dict(host=self.address, port=self.port,
                    fingerprint=self.fingerprint, token=self.token)


@dataclass
class Peer:
    sock: socket.socket
    hello: dict
    transport: str

    def close(self):
        with contextlib.suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        self.sock.close()


class Admissions:
    """Separate listeners; LAN reads TLS and authenticates *before* session access."""
    def __init__(self, port, pairing=None):
        self.pairing = pairing
        self.pending = queue.Queue(4)
        self.closed = threading.Event()
        self.servers = []
        self.threads = []
        try:
            self._listen(("127.0.0.1", port), "usb")
            if pairing:
                self._listen((pairing.address, pairing.port), "wifi")
        except Exception:
            self.close()
            raise

    def _listen(self, address, transport):
        server = socket.create_server(address, backlog=4)
        server.settimeout(.3)
        self.servers.append(server)
        thread = threading.Thread(target=self._accept, args=(server, transport),
                                  daemon=True)
        self.threads.append(thread)
        thread.start()

    def _accept(self, server, transport):
        while not self.closed.is_set():
            try:
                client, _ = server.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            try:
                client.settimeout(3)
                client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                if transport == "wifi":
                    client = self.pairing.context.wrap_socket(client, server_side=True)
                hello = read_hello(client)
                if hello["type"] == "probe":
                    if transport == "usb":
                        client.sendall((json.dumps(dict(type="probe_ack")) + "\n").encode())
                    continue
                if transport == "wifi" and not self.pairing.permits(hello):
                    raise ValueError("unpaired LAN client")
                self.pending.put_nowait(Peer(client, hello, transport))
                client = None
            except (OSError, ValueError, TypeError, queue.Full):
                # Never log token or untrusted JSON.
                log.debug("Rejected %s connection", transport)
            finally:
                if client is not None:
                    client.close()

    def get(self, timeout=.025):
        try:
            return self.pending.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self):
        self.closed.set()
        for server in self.servers:
            server.close()
        for thread in self.threads:
            thread.join(4)
        while (peer := self.get(timeout=0)) is not None:
            peer.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
