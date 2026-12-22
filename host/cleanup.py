"""Remove only KDE output records attributable to this host session."""
import itertools
import json
import logging
import os
from pathlib import Path
import re
import stat
import tempfile

STORE = "kwinoutputconfig.json"
TILES = "kwinrc"
DESKTOP = "plasma-org.kde.plasma.desktop-appletsrc"
log = logging.getLogger(__name__)


def _read(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return b""
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
        raise ValueError(f"unsafe file {path}")
    return path.read_bytes()


def _save(path, original, data):
    if data == original:
        return
    # Respect KConfig's lock and check for writers that don't use it.
    lock = path.with_name(path.name + ".lock")
    with lock.open("x") as handle:
        handle.write(f"{os.getpid()}\nkuest\n{os.uname().nodename}\n")
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".kuest-",
                                         suffix=".bak", delete=False) as backup:
            backup.write(original)
            backup.flush()
            os.fsync(backup.fileno())
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as new:
            try:
                new.write(data)
                new.flush()
                os.fsync(new.fileno())
                if _read(path) != original:
                    raise ValueError(f"{path} changed during cleanup")
                os.replace(new.name, path)
            finally:
                Path(new.name).unlink(missing_ok=True)
    finally:
        lock.unlink()


def _store(raw):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("duplicate JSON key")
        return dict(pairs)

    root = json.loads(raw, object_pairs_hook=unique)
    sections = {s["name"]: s["data"] for s in root}
    if len(root) != 2 or set(sections) != {"outputs", "setups"}:
        raise ValueError("unknown KWin output store")
    outputs, setups = sections["outputs"], sections["setups"]
    if not isinstance(outputs, list) or not isinstance(setups, list):
        raise ValueError("invalid output store")
    for output in outputs:
        if not all(isinstance(output[k], str) and output[k] for k in ("uuid", "connectorName")):
            raise ValueError("missing output identity")
    for setup in setups:
        if not isinstance(setup["outputs"], list):
            raise ValueError("invalid setup")
        for ref in setup["outputs"]:
            index = ref["outputIndex"]
            if type(index) is not int or not 0 <= index < len(outputs):
                raise ValueError("invalid outputIndex")
    return root, outputs, setups


def _screens(setups, old_setups, removed):
    # Plasma numbers enabled screens in priority order. Exclude slots also
    # occupied by other outputs in any layout added during this session.
    ours, other = set(), set()
    for setup in setups:
        if setup in old_setups:
            continue
        refs = setup["outputs"]
        if any(type(r.get("enabled")) is not bool or r.get("replicationSource") for r in refs):
            return set()
        enabled = [r for r in refs if r["enabled"]]
        priorities = [r.get("priority") for r in enabled]
        if any(type(p) is not int for p in priorities):
            return set()
        # During resize KWin can temporarily give equal priority to two
        # screens. A tied range belongs to us only if every member does.
        slot = 0
        ordered = sorted(enabled, key=lambda r: r["priority"])
        for _, group in itertools.groupby(ordered, key=lambda r: r["priority"]):
            members = list(group)
            target = ours if all(r["outputIndex"] in removed for r in members) else other
            target.update(range(slot, slot + len(members)))
            slot += len(members)
    return ours - other - {0}


def _groups(raw):
    return re.split(rb"(?m)(?=^\[)", raw)


def _tiles(before, current, uuids):
    old = {g.partition(b"\n")[0] for g in _groups(before)}
    def keep(group):
        header = group.partition(b"\n")[0]
        match = re.fullmatch(rb"\[Tiling\]\[[^]]*\]\[([^]]+)\]", header)
        return not match or header in old or match[1] not in uuids
    return b"".join(g if keep(g) else _comments(g) for g in _groups(current))


def _comments(group):
    return b"".join(line for line in group.splitlines(True) if line.lstrip().startswith((b"#", b";")))


def _desktops(before, current, screens):
    groups = _groups(current)
    pattern = rb"^\[Containments\]\[(\d+)\]"
    old = set(re.findall(b"(?m)" + pattern, before))
    entries = {}
    for group in groups:
        match = re.match(pattern, group)
        if match and match[1] not in old:
            entries.setdefault(match[1], []).append(group)
    remove = set()
    slots = {str(i).encode() for i in screens}
    occupied = re.findall(rb"(?m)^lastScreen=(\d+)$", current)
    for ident, blocks in entries.items():
        # Only plain, empty desktops. Keep panels, widgets and custom subgroups.
        if len(blocks) != 1 or blocks[0].splitlines()[0] != b"[Containments][" + ident + b"]":
            continue
        lines = [line for line in blocks[0].splitlines()[1:]
                 if line and not line.lstrip().startswith((b"#", b";"))]
        if any(b"=" not in line for line in lines):
            continue
        fields = dict(line.split(b"=", 1) for line in lines)
        if len(fields) != len(lines) or fields.get(b"plugin") not in (
                b"org.kde.plasma.folder", b"org.kde.desktopcontainment"):
            continue
        allowed = {b"activityId", b"formfactor", b"immutability", b"lastScreen",
                   b"location", b"plugin", b"wallpaperplugin"}
        if any(k not in allowed and (not k.startswith(b"ItemGeometries") or v)
               for k, v in fields.items()):
            continue
        slot = fields.get(b"lastScreen")
        if (slot in slots and occupied.count(slot) == 1
                and fields.get(b"wallpaperplugin", b"org.kde.image") == b"org.kde.image"
                and fields.get(b"location", b"0") == fields.get(b"formfactor", b"0") == b"0"):
            remove.add(blocks[0])
    if entries and len(remove) != len(entries):
        log.warning("Leaving unverified Plasma containments in place")
    return b"".join(_comments(g) if g in remove else g for g in groups)


class OutputCleanup:
    def __init__(self):
        self.directory = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
        self.names = set()
        self.before = None
        try:
            self.before = {f: _read(self.directory / f) for f in (STORE, TILES, DESKTOP)}
        except (OSError, ValueError) as exc:
            log.warning("Skipping output cleanup: %s", exc)

    def created(self, name):
        if re.fullmatch(r"Virtual-kuest-[0-9]+", name):
            self.names.add(name)

    def finish(self):
        if not self.names or self.before is None:
            return
        try:
            self._clean()
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
            log.warning("Skipping output cleanup: %s", exc)

    def _clean(self):
        current = {f: _read(self.directory / f) for f in self.before}
        old, old_setups = [], []
        if self.before[STORE]:
            _, old, old_setups = _store(self.before[STORE])
        root, outputs, setups = _store(current[STORE])
        names = [o["connectorName"] for o in outputs]
        ids = [o["uuid"] for o in outputs]
        removed = {i for i, name in enumerate(names)
                   if name in self.names and names.count(name) == ids.count(ids[i]) == 1
                   and all(o["connectorName"] != name and o["uuid"] != ids[i] for o in old)}
        if len(removed) != len(self.names):
            log.warning("Skipping missing, pre-existing or ambiguous kuest outputs")
        if not removed:
            return
        # Comparing setup indexes is safe only while old indexes still match.
        stable = ids[:len(old)] == [o["uuid"] for o in old]
        screens = _screens(setups, old_setups if stable else [], removed)
        uuids = {ids[i].encode() for i in removed}
        kept = [i for i in range(len(outputs)) if i not in removed]
        remap = {i: n for n, i in enumerate(kept)}
        outputs[:] = [outputs[i] for i in remap]
        setups[:] = [s for s in setups if all(r["outputIndex"] in remap for r in s["outputs"])]
        for setup in setups:
            for ref in setup["outputs"]:
                ref["outputIndex"] = remap[ref["outputIndex"]]
        changes = {
            STORE: (json.dumps(root, indent=4, allow_nan=False) + "\n").encode(),
            TILES: _tiles(self.before[TILES], current[TILES], uuids),
            DESKTOP: _desktops(self.before[DESKTOP], current[DESKTOP], screens),
        }
        for filename, data in changes.items():
            _save(self.directory / filename, current[filename], data)
