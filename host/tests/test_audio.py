import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audio import ACK, MAGIC, MIC_BYTES, SPEAKER_BYTES, AudioServer, PipeDevices, recv_exact


class Devices:
    def __init__(self, microphone):
        self.microphone = microphone
        self.speaker_fd, self.speaker_write = os.pipe()
        self.mic_read, self.mic_fd = os.pipe()
        os.set_blocking(self.speaker_fd, False)
        os.set_blocking(self.mic_fd, False)
        self.closed = threading.Event()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for fd in (self.speaker_fd, self.speaker_write, self.mic_read, self.mic_fd):
            os.close(fd)
        self.closed.set()


class AudioTest(unittest.TestCase):
    def setUp(self):
        self.devices = []
        def factory(microphone):
            device = Devices(microphone)
            self.devices.append(device)
            return device
        self.server = AudioServer(0, factory)
        self.server.worker.start()
        self.addCleanup(self.server.close)

    def connect(self):
        self.assertEqual("127.0.0.1", self.server.listener.getsockname()[0])
        conn = socket.create_connection(("127.0.0.1", self.server.port), timeout=3)
        self.addCleanup(conn.close)
        return conn

    def hello(self, microphone):
        conn = self.connect()
        conn.sendall(MAGIC + self.server.token + bytes([microphone]))
        self.assertEqual(ACK + bytes([microphone]), recv_exact(conn, 2))
        self.assertEqual(microphone, self.devices[-1].microphone)
        return conn, self.devices[-1]

    def test_rejects_wrong_token_and_flags_before_devices(self):
        for token, flag in ((b"\x00" * 32, 1), (self.server.token, 2)):
            conn = self.connect()
            conn.sendall(MAGIC + token + bytes([flag]))
            self.assertEqual(b"", conn.recv(1))
            self.assertFalse(self.devices)

    def test_duplex_fragmented_microphone_frame_and_speaker(self):
        conn, devices = self.hello(True)
        speaker = b"\xa1\x00\x5f\xff" * (SPEAKER_BYTES // 4)
        self.assertEqual(len(speaker), os.write(devices.speaker_write, speaker))
        self.assertEqual(speaker, recv_exact(conn, SPEAKER_BYTES))
        microphone = b"\x11\x02" * (MIC_BYTES // 2)
        conn.sendall(microphone[:63])
        conn.sendall(microphone[63:])
        ready, _, _ = select.select([devices.mic_read], [], [], 3)
        self.assertTrue(ready)
        self.assertEqual(microphone, os.read(devices.mic_read, MIC_BYTES))
        conn.shutdown(socket.SHUT_RDWR)
        conn.close()
        self.assertTrue(devices.closed.wait(4))

    def test_playback_only_and_permission_reconnect(self):
        conn, devices = self.hello(False)
        self.assertFalse(devices.microphone)
        speaker = b"\x00" * SPEAKER_BYTES
        os.write(devices.speaker_write, speaker)
        self.assertEqual(speaker, recv_exact(conn, SPEAKER_BYTES))
        conn.close()
        self.assertTrue(devices.closed.wait(4))
        next_conn, next_devices = self.hello(True)
        self.assertTrue(next_devices.microphone)
        self.assertIsNot(devices, next_devices)
        next_conn.close()

    def test_no_microphone_after_rejected_capability(self):
        conn, devices = self.hello(False)
        conn.sendall(b"x")
        self.assertEqual(b"", conn.recv(1))
        self.assertTrue(devices.closed.wait(4))

    def test_close_unblocks_idle_duplex_connection(self):
        conn, devices = self.hello(True)
        self.server.close()
        self.assertTrue(devices.closed.wait(2))
        self.assertFalse(self.server.worker.is_alive())
        self.assertEqual(b"", conn.recv(1))

    def test_microphone_module_failure_preserves_speaker(self):
        commands = []
        def pactl(*args):
            commands.append(args)
            if args[:2] == ("load-module", "module-pipe-sink"):
                return "101"
            if args[:2] == ("load-module", "module-pipe-source"):
                raise subprocess.CalledProcessError(1, args)
            return ""
        with mock.patch.object(PipeDevices, "pactl", side_effect=pactl):
            with PipeDevices(True) as devices:
                self.assertFalse(devices.microphone)
                self.assertIsNotNone(devices.speaker_fd)
                self.assertIsNone(devices.mic_fd)
        self.assertEqual(("unload-module", "101"), commands[-1])

    def test_pipe_devices_only_own_created_modules(self):
        commands = []
        def pactl(*args):
            commands.append(args)
            if args[0] == "load-module":
                return str(100 + len(commands))
            return ""
        with mock.patch.object(PipeDevices, "pactl", side_effect=pactl):
            with PipeDevices(True) as devices:
                self.assertIsNotNone(devices.speaker_fd)
                self.assertIsNotNone(devices.mic_fd)
        self.assertEqual(["module-pipe-sink", "module-pipe-source"],
                         [a[1] for a in commands if a[0] == "load-module"])
        self.assertEqual([("unload-module", "102"), ("unload-module", "101")],
                         commands[-2:])
        self.assertFalse(any("set-default" in a[0] for a in commands))


if __name__ == "__main__":
    unittest.main()
