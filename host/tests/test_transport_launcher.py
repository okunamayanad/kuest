"""Test launcher reverse-map restoration using only fake adb and host commands."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]

ADB = r'''#!/usr/bin/env python3
import os, pathlib, sys
state = pathlib.Path(os.environ["KUEST_TEST_STATE"])
args = sys.argv[1:]
if args == ["devices", "-l"]:
    print("List of devices attached")
    if (state / "usb").exists():
        print("Q123 device usb:1-1 product:quest model:Quest_3")
    elif (state / "wireless").exists():
        print("Q123 device product:quest model:Quest_3")
elif args == ["reverse", "--list"]:
    if (state / "mapped").exists():
        print("UsbFfs tcp:19001 tcp:19001")
elif args == ["reverse", "--no-rebind", "tcp:19001", "tcp:19001"]:
    if not ((state / "usb").exists() or (state / "wireless").exists()):
        sys.exit(1)
    try:
        (state / "mapped").touch(exist_ok=False)
    except FileExistsError:
        sys.exit(1)
elif args == ["reverse", "--remove", "tcp:19001"]:
    (state / "mapped").unlink(missing_ok=True)
elif args[:3] == ["shell", "am", "start"]:
    pass
else:
    sys.exit(1)
'''
HOST = r'''import json, os, pathlib, signal, time, sys
state = pathlib.Path(os.environ["KUEST_TEST_STATE"])
(state / "host_args").write_text(json.dumps(sys.argv[1:]))
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
while True: time.sleep(.05)
'''


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.root / "state"
        self.state.mkdir()
        self.runtime = self.root / "runtime"
        self.runtime.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        fake = self.bin / "adb"
        fake.write_text(ADB)
        fake.chmod(0o755)
        self.repo = self.root / "checkout"
        self.repo.mkdir()
        shutil.copy2(ROOT / "kuest", self.repo / "kuest")
        host = self.repo / "host"
        host.mkdir()
        (host / "kuest-host.py").write_text(HOST)
        for executable in ("kuest-capture", "kuest-input"):
            p = host / executable
            p.touch()
            p.chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.bin) + ":" + os.environ["PATH"],
                        XDG_RUNTIME_DIR=str(self.runtime), ANDROID_SERIAL="Q123",
                        KUEST_TEST_STATE=str(self.state))
        self.process = None

    def wait_for(self, predicate, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            if self.process and self.process.poll() is not None:
                self.fail("fake launcher exited: " + self.process.communicate()[1])
            time.sleep(.05)
        self.fail("launcher predicate not reached")

    def start(self, *args):
        self.process = subprocess.Popen([str(self.repo / "kuest"), "on", *args],
                                        cwd=self.repo, env=self.env,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        text=True)
        self.addCleanup(self.stop)
        self.wait_for(lambda: (self.state / "host_args").exists())

    def stop(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.send_signal(signal.SIGTERM)
            try:
                out, err = self.process.communicate(timeout=6)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.communicate()
                self.fail("fake launcher failed to shut down")
            self.assertEqual(self.process.returncode, 0, err)
            self.process = None

    def test_replug_restores_only_its_reverse_map(self):
        cable = self.state / "usb"
        cable.touch()
        self.start()
        args = json.loads((self.state / "host_args").read_text())
        self.assertIn("--lan-host", args)
        self.assertTrue((self.state / "mapped").exists())

        cable.unlink()
        (self.state / "mapped").unlink()
        time.sleep(1.3)
        self.assertFalse((self.state / "mapped").exists())
        cable.touch()
        self.wait_for(lambda: (self.state / "mapped").exists())
        self.stop()
        self.assertFalse((self.state / "mapped").exists())

    def test_nonphysical_adb_does_not_enable_lan_pairing(self):
        (self.state / "wireless").touch()
        self.start()
        args = json.loads((self.state / "host_args").read_text())
        self.assertNotIn("--lan-host", args)
        self.stop()


if __name__ == "__main__":
    unittest.main()
