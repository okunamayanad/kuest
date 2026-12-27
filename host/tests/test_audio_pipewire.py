"""Opt-in integration proof using a dedicated PipeWire/Pulse runtime.

Never runs against the user's desktop daemon. Requires local executable
pipewire, pipewire-pulse, wireplumber, pactl, paplay, parecord.
"""
import contextlib
import json
import os
from pathlib import Path
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audio import ACK, MAGIC, MIC_BYTES, SPEAKER_BYTES, AudioServer, recv_exact


@unittest.skipUnless(os.getenv("KUEST_TEST_ISOLATED_AUDIO") == "1",
                     "opt-in isolated PipeWire integration")
class PipeWireAudioTest(unittest.TestCase):
    def test_real_virtual_sink_and_source_pcm(self):
        for binary in ("pipewire", "pipewire-pulse", "wireplumber", "pactl", "paplay", "parecord"):
            if not shutil.which(binary):
                self.skipTest("missing " + binary)
        with tempfile.TemporaryDirectory(prefix="kuest-pw-test-") as runtime, contextlib.ExitStack() as stack:
            p = Path(runtime)
            config = p / "config/wireplumber/wireplumber.conf.d"
            config.mkdir(parents=True)
            (config / "99-isolated.conf").write_text(
                "wireplumber.profiles = { main = { monitor.alsa = disabled "
                "monitor.bluez = disabled monitor.v4l2 = disabled } }\n")
            state = p / "state"
            state.mkdir()
            env = dict(os.environ, XDG_RUNTIME_DIR=runtime, XDG_CONFIG_HOME=str(p / "config"),
                       XDG_STATE_HOME=str(state), PIPEWIRE_RUNTIME_DIR=runtime,
                       PULSE_SERVER="unix:" + runtime + "/pulse/native",
                       PIPEWIRE_REMOTE="pipewire-0")
            env.pop("DBUS_SESSION_BUS_ADDRESS", None)

            def process(*args, **kwargs):
                child = subprocess.Popen(args, env=env, stderr=subprocess.DEVNULL, **kwargs)
                def cleanup():
                    if child.poll() is None:
                        child.terminate()
                        try: child.wait(3)
                        except subprocess.TimeoutExpired:
                            child.kill()
                            child.wait()
                    for stream in (child.stdin, child.stdout):
                        if stream is not None: stream.close()
                stack.callback(cleanup)
                return child

            process("pipewire", stdout=subprocess.DEVNULL)
            process("pipewire-pulse", stdout=subprocess.DEVNULL)
            deadline = time.monotonic() + 5
            while not ((p / "pipewire-0").is_socket() and (p / "pulse/native").is_socket()):
                self.assertLess(time.monotonic(), deadline, "isolated daemon did not start")
                time.sleep(.05)
            process("wireplumber", stdout=subprocess.DEVNULL)
            def pactl(*args):
                return subprocess.check_output(["pactl", *args], env=env, text=True, timeout=5)
            self.assertIn(env["PULSE_SERVER"], pactl("info"))
            # Only the session's pactl subprocesses inherit this isolated runtime.
            with mock.patch.dict(os.environ, env, clear=True), contextlib.ExitStack() as audio_stack:
                server = AudioServer(0)
                server.worker.start()
                audio_stack.callback(server.close)
                conn = socket.create_connection(("127.0.0.1", server.port), timeout=7)
                audio_stack.callback(conn.close)
                conn.sendall(MAGIC + server.token + b"\x01")
                self.assertEqual(ACK + b"", recv_exact(conn, 2))
                self.assertIn("kuest_headset", pactl("list", "short", "sinks"))
                self.assertIn("kuest_microphone", pactl("list", "short", "sources"))
                sinks = json.loads(pactl("-f", "json", "list", "sinks"))
                sources = json.loads(pactl("-f", "json", "list", "sources"))
                self.assertEqual("Kuest Headset", next(s["description"] for s in sinks
                                                      if s["name"] == "kuest_headset"))
                self.assertEqual("Kuest Microphone", next(s["description"] for s in sources
                                                         if s["name"] == "kuest_microphone"))
                speaker_pattern = struct.pack("<hh", 1300, -1300)
                paplay = process("paplay", "--raw", "--device=kuest_headset",
                                 "--format=s16le", "--rate=48000", "--channels=2",
                                 "--latency-msec=20", stdin=subprocess.PIPE)
                def inject():
                    try:
                        paplay.stdin.write(speaker_pattern * 48000)
                        paplay.stdin.close()
                    except (BrokenPipeError, ValueError):
                        pass
                threading.Thread(target=inject, daemon=True).start()
                result = bytearray()
                deadline = time.monotonic() + 4
                while speaker_pattern * 2 not in result and time.monotonic() < deadline:
                    if select.select([conn], [], [], .2)[0]:
                        result.extend(conn.recv(SPEAKER_BYTES))
                self.assertIn(speaker_pattern * 2, result, "PC sink PCM did not reach Quest socket")
                mic_pattern = struct.pack("<h", 1900)
                recorder = process("parecord", "--raw", "--device=kuest_microphone",
                                   "--format=s16le", "--rate=48000", "--channels=1",
                                   "--latency-msec=20", stdout=subprocess.PIPE)
                result = bytearray()
                deadline = time.monotonic() + 4
                while mic_pattern * 2 not in result and time.monotonic() < deadline:
                    conn.sendall(mic_pattern * (MIC_BYTES // 2))
                    if select.select([recorder.stdout], [], [], .02)[0]:
                        result.extend(os.read(recorder.stdout.fileno(), 4096))
                    time.sleep(.01)
                self.assertIn(mic_pattern * 2, result, "Quest socket PCM did not reach PC source")
                conn.close()
                server.close()
                self.assertNotIn("kuest_headset", pactl("list", "short", "sinks"))
                self.assertNotIn("kuest_microphone", pactl("list", "short", "sources"))
