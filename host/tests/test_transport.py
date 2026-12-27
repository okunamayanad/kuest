"""Local-only transport tests: no real headset, KWin or live ports touched."""
import importlib.util
import json
from pathlib import Path
import socket
import ssl
import struct
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from transport import Admissions, Pairing

spec = importlib.util.spec_from_file_location("kuest_transport_server", ROOT / "kuest-host.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


def send(sock, kind="hello", **fields):
    sock.sendall((json.dumps(dict(type=kind, version=1, **fields)) + "\n").encode())


def receive(source):
    raw = source.readline(8192)
    if not raw:
        raise EOFError("connection closed")
    return json.loads(raw)


class PairedFixture(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        self.pairing = Pairing("127.0.0.1", 0, self.directory)
        self.admissions = self.enterContext(Admissions(0, self.pairing))
        self.usb_port = self.admissions.servers[0].getsockname()[1]
        self.wifi_port = self.admissions.servers[1].getsockname()[1]
        self.pairing.port = self.wifi_port

    def usb(self):
        return socket.create_connection(("127.0.0.1", self.usb_port), timeout=3)

    def wifi(self):
        ctx = ssl.create_default_context(cafile=str(Path(self.directory) / "cert.pem"))
        ctx.check_hostname = False  # Direct pin is verified separately by Android.
        return ctx.wrap_socket(socket.create_connection(("127.0.0.1", self.wifi_port),
                                                         timeout=3),
                               server_hostname="Kuest paired host")


class AdmissionTests(PairedFixture):
    def test_pairing_identity_persists_and_private_files(self):
        second = Pairing("127.0.0.1", self.wifi_port, self.directory)
        self.assertEqual(self.pairing.bootstrap(), second.bootstrap())
        self.assertEqual(len(second.fingerprint), 64)
        for name in ("key.pem", "cert.pem", "token"):
            self.assertEqual((Path(self.directory) / name).stat().st_mode & 0o777, 0o600)

    def test_probe_has_no_session_admission(self):
        with self.usb() as sock:
            send(sock, "probe")
            self.assertEqual(receive(sock.makefile("rb")), {"type": "probe_ack"})
        self.assertIsNone(self.admissions.get(timeout=.1))

    def test_plaintext_and_wrong_token_are_rejected(self):
        with socket.create_connection(("127.0.0.1", self.wifi_port), timeout=3) as sock:
            send(sock, transport_switch=True, pair_token=self.pairing.token)
            with self.assertRaises((OSError, EOFError)):
                receive(sock.makefile("rb"))
        with self.wifi() as sock:
            send(sock, transport_switch=True, pair_token="x" * len(self.pairing.token))
            with self.assertRaises((OSError, EOFError)):
                receive(sock.makefile("rb"))
        self.assertIsNone(self.admissions.get(timeout=.1))
        with self.wifi() as sock:
            send(sock, transport_switch=True, pair_token=self.pairing.token)
            peer = self.admissions.get(timeout=2)
            self.assertIsNotNone(peer)
            self.assertEqual(peer.transport, "wifi")
            peer.close()

    def test_tls_link_full_duplex_preserves_eight_streams(self):
        # One SSL I/O owner on the host; eight concurrent capture producers
        # cannot corrupt TLS or reorder a stream while control records arrive.
        with self.wifi() as sock:
            send(sock, transport_switch=True, pair_token=self.pairing.token)
            peer = self.admissions.get(timeout=2)
            self.assertIsNotNone(peer)
            link = server.TlsLink(peer.sock)
            link.reader.start()
            def produce(i):
                for n in range(80):
                    link.frame(struct.pack("!II", i, n) + bytes([i]) * 16384)
            workers = [threading.Thread(target=produce, args=(i,)) for i in range(8)]
            for worker in workers:
                worker.start()
            try:
                source = sock.makefile("rb")
                counters = [0] * 8
                for count in range(640):
                    if count % 20 == 0:
                        send(sock, "pong")
                    i, n = struct.unpack("!II", source.read(8))
                    self.assertEqual(n, counters[i])
                    self.assertEqual(source.read(16384), bytes([i]) * 16384)
                    counters[i] += 1
                self.assertEqual(counters, [80] * 8)
                self.assertGreater(link.inbox.qsize(), 0)
                self.assertFalse(link.closed.is_set())
                source.close()
            finally:
                link.close()
                for worker in workers:
                    worker.join(timeout=2)

    def test_untrusted_certificate_fails_tls(self):
        ctx = ssl.create_default_context()
        # The generated private certificate is not in the platform trust store.
        with self.assertRaises(ssl.SSLCertVerificationError):
            with socket.create_connection(("127.0.0.1", self.wifi_port), timeout=3) as raw:
                ctx.wrap_socket(raw, server_hostname="Kuest paired host")
        self.assertIsNone(self.admissions.get(timeout=.1))


class HandoverTests(PairedFixture):
    def test_bidirectional_handover_retains_native_slot_identity(self):
        panel = dict(id="dock", title="KDE", dock=True, minimized=False,
                     active=False, output="physical", x=0, y=0, width=1280, height=64)
        app = dict(id="app", title="App", dock=False, minimized=False,
                   active=True, output="physical", x=0, y=0, width=960, height=600)
        windows = [panel, app]
        screens = {"physical": dict(name="physical", x=0, y=0, width=1920, height=1080)}
        desktop, outputs, cleanup = Mock(), Mock(), Mock()
        desktop.snapshot.side_effect = lambda: dict(windows=[w.copy() for w in windows],
                                                    outputs=list(screens.values()), popups=[])
        def create(number, size):
            name = "virtual-" + str(number)
            screens[name] = dict(name=name, x=number * 3000 + 10000, y=0,
                                 width=size[0], height=size[1])
            return name, number + 100
        def assign(uuid, output):
            w = next(w for w in windows if w["id"] == uuid)
            w.update(output=output, x=screens[output]["x"], y=0,
                     width=screens[output]["width"])
        outputs.create.side_effect = create
        desktop.assign.side_effect = assign
        stopping = threading.Event()
        args = SimpleNamespace(limit=2, bitrate=6000, pid=None)
        failure = []
        usb = self.usb()
        self.addCleanup(usb.close)
        send(usb, transport_switch=True, dock_regions=True)
        first = self.admissions.get(timeout=2)
        self.assertIsNotNone(first)
        def run():
            try:
                server.serve(first, args, stopping, self.admissions)
            except BaseException as e:
                failure.append(e)
        with patch.object(server, "Desktop", return_value=desktop), \
             patch.object(server, "Outputs", return_value=outputs), \
             patch.object(server, "OutputCleanup", return_value=cleanup), \
             patch.object(server, "Capture", side_effect=lambda *_a, **_k: Mock(failed=False)):
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            try:
                source = usb.makefile("rb")
                welcome = receive(source)
                self.assertEqual(welcome["transport"], "usb")
                self.assertFalse(welcome["resumed"])
                self.assertEqual(welcome["pairing"]["token"], self.pairing.token)
                session_id = welcome["session"]
                announced = {}
                while len(announced) < 2:
                    record = receive(source)
                    if record["type"] == "slot_open":
                        announced[record["slot"]] = record["generation"]
                        send(usb, "ready", slot=record["slot"], generation=record["generation"])
                    elif record["type"] == "ping":
                        send(usb, "pong")
                # A paired Wi-Fi client cannot replace working USB.
                with self.wifi() as unwanted:
                    send(unwanted, transport_switch=True, session=session_id,
                         pair_token=self.pairing.token)
                    with self.assertRaises((OSError, EOFError)):
                        receive(unwanted.makefile("rb"))
                source.close()
                usb.close()
                with self.wifi() as wifi:
                    send(wifi, transport_switch=True, session=session_id,
                         pair_token=self.pairing.token, dock_regions=True)
                    wifi_source = wifi.makefile("rb")
                    resumed = receive(wifi_source)
                    self.assertTrue(resumed["resumed"])
                    self.assertEqual(resumed["session"], session_id)
                    self.assertEqual(resumed["transport"], "wifi")
                    self.assertNotIn("pairing", resumed)
                    self.assertEqual({s["slot"]: s["generation"] for s in resumed["slots"]},
                                     announced)
                    # USB wins again without tearing down the logical session.
                    with self.usb() as replug:
                        send(replug, transport_switch=True, session=session_id,
                             dock_regions=True)
                        replug_source = replug.makefile("rb")
                        back = receive(replug_source)
                        self.assertTrue(back["resumed"])
                        self.assertEqual(back["session"], session_id)
                        self.assertEqual(back["transport"], "usb")
                        self.assertEqual({s["slot"]: s["generation"] for s in back["slots"]},
                                         announced)
                        self.assertEqual(outputs.create.call_count, 2)
                        outputs.remove.assert_not_called()
                        desktop.release.assert_not_called()
                        send(replug, "off")
                        replug_source.close()
                    wifi_source.close()
            finally:
                stopping.set()
                thread.join(timeout=5)
            self.assertFalse(thread.is_alive())
            self.assertFalse(failure)
            desktop.close.assert_called_once()
            outputs.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
