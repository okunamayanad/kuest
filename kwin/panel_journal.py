"""Crash-safe, narrowly scoped record of the Plasma panel Kuest moved."""
import json
import os
from pathlib import Path
import stat
import tempfile


class PanelJournal:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else (
            Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") /
            "kuest" / "panel-lease.json")

    def load(self):
        try:
            info = self.path.lstat()
        except FileNotFoundError:
            return None
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or
                info.st_nlink != 1 or info.st_mode & 0o077 or info.st_size > 4096):
            raise ValueError("Unsafe panel lease")
        data = json.loads(self.path.read_text())
        if (not isinstance(data, dict) or set(data) != {"panel", "original", "target"} or
                type(data["panel"]) is not int or data["panel"] < 0 or
                not isinstance(data["original"], str) or not data["original"] or
                data["original"].startswith("Virtual-kuest-") or
                data["target"] != "Virtual-kuest-0"):
            raise ValueError("Invalid panel lease")
        return data

    def _sync(self):
        fd = os.open(self.path.parent, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def save(self, panel, original, target):
        lease = dict(panel=int(panel), original=original, target=target)
        existing = self.load()
        if existing == lease:
            return
        if existing is not None:
            raise ValueError("Previous Kuest panel lease still unresolved")
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as file:
            name = Path(file.name)
            try:
                file.write(json.dumps(lease).encode())
                file.flush()
                os.fsync(file.fileno())
                # Publish only if no other lease exists.
                os.link(name, self.path)
                name.unlink()
                self._sync()
            finally:
                name.unlink(missing_ok=True)

    def clear(self, lease):
        if self.load() == lease:
            self.path.unlink()
            self._sync()
