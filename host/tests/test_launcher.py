"""The ADB daemon outlives the launcher, but must not own its lock."""
import fcntl
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]


class LauncherTests(unittest.TestCase):
    def test_adb_daemon_cannot_retain_session_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            shutil.copy(ROOT / "kuest", t / "kuest")
            (t / "host").mkdir()
            (t / "bin").mkdir()
            runtime = t / "runtime"
            runtime.mkdir()
            for name in ("kuest-capture", "kuest-input"):
                p = t / "host" / name
                p.touch()
                p.chmod(0o755)
            (t / "host" / "kuest-host.py").write_text("import time\ntime.sleep(60)\n")
            adb = t / "bin" / "adb"
            adb.write_text("""#!/bin/sh
if [ "$1" = devices ]; then
    sleep 60 >/dev/null 2>&1 </dev/null &
    echo $! > "$XDG_RUNTIME_DIR/daemon.pid"
    printf 'quest device model:Quest_3\\n'
elif [ "$1" = shell ]; then
    touch "$XDG_RUNTIME_DIR/ready"
fi
""")
            adb.chmod(0o755)
            env = dict(os.environ, PATH=f"{t / 'bin'}:{os.environ['PATH']}",
                       XDG_RUNTIME_DIR=str(runtime))
            env.pop("ANDROID_SERIAL", None)
            launcher = subprocess.Popen([str(t / "kuest"), "on"], env=env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                        start_new_session=True)
            try:
                deadline = time.monotonic() + 5
                while not (runtime / "ready").exists() and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertTrue((runtime / "ready").exists())
                launcher.send_signal(signal.SIGTERM)
                self.assertEqual(launcher.wait(timeout=5), 0)
                pid = int((runtime / "daemon.pid").read_text())
                os.kill(pid, 0)
                with (runtime / "kuest" / "lock").open("wb") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                if launcher.poll() is None:
                    launcher.kill()
                    launcher.wait()
                if (runtime / "daemon.pid").exists():
                    try:
                        os.kill(int((runtime / "daemon.pid").read_text()), signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                launcher.stderr.close()
