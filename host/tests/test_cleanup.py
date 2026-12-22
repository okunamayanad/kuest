import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1]))
from cleanup import DESKTOP, STORE, TILES, OutputCleanup


def store(outputs, *layouts):
    setups = [{"outputs": [{"outputIndex": index, "priority": i + 1, "enabled": True}
                           for i, index in enumerate(layout)]} for layout in layouts]
    return json.dumps([{"name": "outputs", "data": outputs},
                       {"name": "setups", "data": setups}]).encode()


DP = {"connectorName": "DP-1", "uuid": "real"}
OWN = {"connectorName": "Virtual-kuest-0", "uuid": "ours"}
OTHER = {"connectorName": "Virtual-kuest-1", "uuid": "other"}
TILE = b"[Tiling][desktop][ours]\ntiles={}\n\n"
FOLDER = b"[Containments][42]\nplugin=org.kde.plasma.folder\nlastScreen=1\n\n"


class CleanupTests(unittest.TestCase):
    def test_tied_output_priorities_during_resize(self):
        from cleanup import _screens
        layout = [{"outputs": [
            dict(enabled=True, outputIndex=n, priority=p)
            for n, p in enumerate([1, 2, 2, 3])
        ]}]
        self.assertEqual(_screens(layout, [], {1, 2, 3}), {1, 2, 3})
        self.assertEqual(_screens(layout, [], {1, 3}), {3})


    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, XDG_CONFIG_HOME=temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.store, self.tiles, self.desktop = [self.root / f for f in (STORE, TILES, DESKTOP)]
        self.store.write_bytes(store([DP], [0]))

    def start(self):
        cleanup = OutputCleanup()
        cleanup.created(OWN["connectorName"])
        self.store.write_bytes(store([DP, OWN], [0], [0, 1]))
        return cleanup

    def test_concurrent_changes_remap_and_backups(self):
        cleanup = self.start()
        changed = dict(DP, brightness=0.25)
        self.store.write_bytes(store([changed, OWN, OTHER], [0, 1], [2, 0]))
        unrelated = b"# comment\n[Tiling][desktop][other]\ntiles={}\n"
        self.tiles.write_bytes(TILE + unrelated)
        panel = b"[Containments][20]\nplugin=org.kde.panel\nlastScreen=0\n"
        self.desktop.write_bytes(FOLDER + panel)
        originals = {p: p.read_bytes() for p in self.root.iterdir()}
        cleanup.finish()
        self.assertEqual(json.loads(self.store.read_bytes()), json.loads(store([changed, OTHER], [1, 0])))
        self.assertEqual(self.tiles.read_bytes(), unrelated)
        # Another screen also used slot 1.
        self.assertEqual(self.desktop.read_bytes(), FOLDER + panel)
        for path in (self.store, self.tiles):
            backup, = self.root.glob(path.name + "*.bak")
            self.assertEqual(backup.read_bytes(), originals[path])
            self.assertEqual(backup.stat().st_mode & 0o077, 0)

    def test_only_empty_new_desktop(self):
        cleanup = self.start()
        panel = b"[Containments][2]\nplugin=org.kde.panel\nlastScreen=0\n"
        self.desktop.write_bytes(panel + FOLDER)
        cleanup.finish()
        self.assertEqual(self.desktop.read_bytes(), panel)

    def test_existing_groups_and_new_widgets_survive(self):
        self.tiles.write_bytes(TILE)
        self.desktop.write_bytes(FOLDER)
        cleanup = self.start()
        changed = FOLDER.replace(b"1\n", b"3\n") + FOLDER.replace(b"42", b"43")
        changed += b"[Containments][43][Applets][5]\nplugin=clock\n"
        self.desktop.write_bytes(changed)
        cleanup.finish()
        self.assertEqual(self.desktop.read_bytes(), changed)
        self.assertEqual(self.tiles.read_bytes(), TILE)

    def test_existing_output_preserved_with_new_output(self):
        self.store.write_bytes(store([DP, OWN], [0, 1]))
        cleanup = self.start()
        cleanup.created(OTHER["connectorName"])
        self.store.write_bytes(store([DP, OWN, OTHER], [0, 1], [0, 1, 2]))
        cleanup.finish()
        self.assertEqual(json.loads(self.store.read_bytes()), json.loads(store([DP, OWN], [0, 1])))

    def test_unsafe_store_untouched(self):
        cleanup = self.start()
        for raw in (b"{", store([DP, OWN], [-1]), store([DP, OWN], [2]),
                    store([DP, OWN, OWN]), store([DP, dict(OWN, uuid="real")])):
            self.store.write_bytes(raw)
            with self.assertLogs("cleanup", "WARNING"):
                cleanup.finish()
            self.assertEqual(self.store.read_bytes(), raw)
        self.assertFalse(list(self.root.glob("*.bak")))

    def test_concurrent_writer(self):
        cleanup = self.start()
        lock = self.root / (STORE + ".lock")
        lock.write_bytes(b"busy")
        original = self.store.read_bytes()
        with self.assertLogs("cleanup", "WARNING"):
            cleanup.finish()
        self.assertEqual(self.store.read_bytes(), original)
        self.assertEqual(lock.read_bytes(), b"busy")

    def test_change_during_backup_wins(self):
        cleanup = self.start()
        latest = store([dict(DP, brightness=0.7), OWN], [0, 1])
        def update(_):
            self.store.write_bytes(latest)
        with patch("cleanup.os.fsync", side_effect=update), self.assertLogs("cleanup", "WARNING"):
            cleanup.finish()
        self.assertEqual(self.store.read_bytes(), latest)
        self.assertFalse(list(self.root.glob("*.lock")))

    def test_multiple_created_outputs_and_repeated_creation(self):
        cleanup = self.start()
        cleanup.created(OWN["connectorName"])
        cleanup.created(OTHER["connectorName"])
        self.store.write_bytes(store([DP, OWN, OTHER], [0], [0, 1], [0, 1, 2]))
        self.desktop.write_bytes(FOLDER + FOLDER.replace(b"42", b"43").replace(b"=1", b"=2"))
        cleanup.finish()
        self.assertEqual(self.desktop.read_bytes(), b"")
        self.assertEqual(json.loads(self.store.read_bytes()), json.loads(store([DP], [0])))
