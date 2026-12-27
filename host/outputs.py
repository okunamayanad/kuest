"""Owned KWin virtual outputs and input on the local Wayland session."""
import math
from pathlib import Path
import select
import subprocess
import time

ROOT = Path(__file__).resolve().parent


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    if process.stdout:
        process.stdout.close()
    if process.stdin:
        process.stdin.close()


def helper(exe, *args):
    proc = subprocess.Popen([ROOT / exe, *map(str, args)], text=True,
                            stdout=subprocess.PIPE, stdin=subprocess.PIPE, bufsize=1)
    try:
        if select.select([proc.stdout], [], [], 5)[0]:
            line = proc.stdout.readline().strip()
            if line == "ready" or line.startswith("created "):
                return proc, line
            raise RuntimeError(f"{exe} failed: {line or proc.poll()}")
        raise TimeoutError(f"{exe} startup timed out")
    except BaseException:
        stop(proc)
        raise


class Outputs:
    def __init__(self, desktop, cleanup):
        self.desktop = desktop
        self.cleanup = cleanup
        self.owned = {}
        self.pointer = None
        self.buttons = set()
        self.keys = set()
        screens = desktop.snapshot()["outputs"]
        if not screens or any(s["name"].startswith("Virtual-kuest-") for s in screens):
            raise RuntimeError("Missing physical display or an existing kuest session")
        self.origin = max(s["x"] + s["width"] for s in screens) + 512

    def wait(self, name, exists, position=None):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            outputs = self.desktop.snapshot()["outputs"]
            output = next((s for s in outputs if s["name"] == name), None)
            if bool(output) == exists and (not position or (output["x"], output["y"]) == position):
                return
            time.sleep(.04)
        raise RuntimeError(f"Display change timed out for {name}: {outputs}")

    def create(self, slot, size):
        assert slot not in self.owned
        short = f"kuest-{slot}"
        name = "Virtual-" + short
        proc, line = helper("kuest-capture", "--virtual", short, *size)
        self.owned[slot] = (name, proc)
        try:
            self.cleanup.created(name)
            self.wait(name, True)
            # Stable grid with a gap, including after individual slot resizes.
            x, y = self.origin + slot % 4 * 4096, slot // 4 * 4096
            subprocess.run(["kscreen-doctor", f"output.{name}.position.{x},{y}"],
                           check=True, timeout=5, stdout=subprocess.DEVNULL)
            self.wait(name, True, (x, y))
            return name, int(line.split()[1])
        except BaseException:
            self.remove(slot)
            raise

    def remove(self, slot):
        if slot in self.owned:
            name, proc = self.owned.pop(slot)
            stop(proc)
            self.wait(name, False)

    def send(self, line):
        if self.pointer is None:
            self.pointer, _ = helper("kuest-input")
        self.pointer.stdin.write(line + "\n")
        self.pointer.stdin.flush()

    def input(self, rect, msg):
        x, y, w, h = rect
        u, v = float(msg["x"]), float(msg["y"])
        if not (0 <= u <= 1 and 0 <= v <= 1 and w > 0 and h > 0):
            return
        kind = msg["kind"]
        self.send(f"absolute {x + min(w - 1, int(u * w))} {y + min(h - 1, int(v * h))}")
        if kind in ("down", "up"):
            button = int(msg.get("button", 272))
            if button not in (272, 273, 274):
                return
            down = kind == "down"
            if down != (button in self.buttons):
                self.send(f"button {button} {int(down)}")
                (self.buttons.add if down else self.buttons.discard)(button)
        elif kind == "scroll":
            for axis, key in enumerate(("dy", "dx")):
                value = float(msg.get(key, 0))
                if math.isfinite(value) and value:
                    self.send(f"axis {axis} {max(-1200, min(1200, value * -15))}")

    def key(self, msg, dock_rect=None):
        code, down = msg.get("code"), msg.get("down")
        # Only standard keyboard keys, never power/sleep/media buttons.
        if type(code) is not int or type(down) is not bool or not (
                1 <= code <= 83 or 86 <= code <= 88 or 96 <= code <= 111 or
                code in (119, 125, 126, 127)):
            return
        if down != (code in self.keys):
            # KRunner chooses the active output from the KWin pointer. A
            # Quest-originated Alt+Space should open on the isolated dock
            # instead of the focused app's virtual display. Only this exact
            # shortcut is steered; native PC shortcuts are not intercepted.
            if (down and code == 57 and dock_rect and self.keys.intersection((56, 100))
                    and not self.keys.intersection((29, 42, 54, 97, 125, 126))):
                x, y, w, h = dock_rect
                if w > 0 and h > 0:
                    self.send(f"absolute {x + w // 2} {y + h // 2}")
            self.send(f"key {code} {int(down)}")
            (self.keys.add if down else self.keys.discard)(code)

    def release_keys(self):
        for code in self.keys.copy():
            self.send(f"key {code} 0")
            self.keys.remove(code)

    def release_buttons(self):
        for button in self.buttons.copy():
            self.send(f"button {button} 0")
            self.buttons.remove(button)

    def close(self):
        if self.pointer:
            try:
                self.release_buttons()
                self.release_keys()
                self.pointer.stdin.close()
                self.pointer.wait(1)
            finally:
                stop(self.pointer)
        for _, proc in self.owned.values():
            stop(proc)
        self.owned.clear()
