"""Exercise the host session without connecting to KWin or a headset."""
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kuest_host import Session


class SessionFixture(unittest.TestCase):
    options = {}

    def setUp(self):
        self.clock = self.enterContext(patch("kuest_host.time"))
        self.clock.monotonic.return_value = 100.0
        self.clock.monotonic_ns.side_effect = iter(range(1000))
        self.windows = {}
        self.screens = {}
        self.popups = []
        self.desktop = Mock()
        self.desktop.snapshot.side_effect = lambda: dict(
            windows=[w.copy() for w in self.windows.values()],
            outputs=list(self.screens.values()), popups=self.popups)
        self.desktop.assign.side_effect = self.assign
        self.outputs = Mock()
        self.outputs.create.side_effect = self.create
        self.outputs.remove.side_effect = self.screens.pop
        self.link = Mock()
        self.capture = Mock(side_effect=lambda *args, **kwargs: Mock(failed=False))
        self.session = Session(self.desktop, self.outputs, self.link, self.capture, limit=2,
                               **self.options)
        self.tick = self.session.reconcile
        self.panel = self.open_window("panel", dock=True)

    def create(self, number, dims):
        name = f"Virtual-kuest-{number}"
        self.screens[number] = dict(name=name, x=10000 + number * 4000, y=0,
                                    width=dims[0], height=dims[1])
        return name, 50 + number

    def assign(self, uuid, name):
        screen = next(s for s in self.screens.values() if s["name"] == name)
        w = self.windows[uuid]
        w.update(output=name, x=screen["x"], y=0, width=screen["width"])
        if not w["dock"]:
            w["height"] = screen["height"]

    def open_window(self, uuid, dock=False):
        self.windows[uuid] = dict(id=uuid, title=uuid, dock=dock, minimized=False,
                                  active=False, output="DP-1", x=0, y=0,
                                  width=1280, height=64 if dock else 800)
        self.tick()  # Create the output.
        self.tick()  # Observe the new geometry in a fresh snapshot.
        return self.session.by_id(uuid)

    def send(self, slot, action, **fields):
        self.session.command(dict(type=action, slot=slot.number,
                                  generation=slot.generation, **fields))


class SessionTests(SessionFixture):
    def test_keyboard_is_forwarded_only_for_live_ready_generation(self):
        app = self.open_window("editor")
        self.send(app, "key", code=15, down=True)
        self.outputs.key.assert_not_called()
        self.send(app, "ready")
        self.send(app, "key", code=15, down=True)
        self.outputs.key.assert_not_called()
        self.windows["editor"]["active"] = True
        self.tick()
        self.send(app, "key", code=15, down=True)
        self.outputs.key.assert_called_once()
        self.session.command(dict(type="key", slot=app.number,
            generation=app.generation - 1, code=15, down=False))
        self.assertEqual(self.outputs.key.call_count, 1)
        self.send(app, "keys_release")
        self.outputs.release_keys.assert_called()

    def test_slot_open_carries_initial_capture_dimensions(self):
        self.windows["portrait"] = dict(id="portrait", title="Portrait", dock=False,
            minimized=False, active=False, output="DP-1", x=0, y=0, width=720, height=1280)
        self.tick()
        app = self.session.by_id("portrait")
        self.assertEqual(app.size, (720, 1280))
        self.link.control.assert_any_call("slot_open", slot=app.number,
            generation=app.generation, title="Portrait", width=720, height=1280)

    def test_minimize_can_temporarily_displace_an_established_window(self):
        first = self.open_window("first")
        other = self.open_window("other")
        self.send(other, "ready")
        self.clock.monotonic.return_value += 60
        self.windows["first"]["minimized"] = True
        self.windows["other"]["output"] = first.name
        self.tick()
        self.assertNotIn(first.number, self.session.slots)
        self.assertFalse(other.rect)
        self.desktop.repair.assert_not_called()
        self.assign("other", other.name)
        self.tick()
        self.assertTrue(other.rect)
        self.desktop.repair.assert_not_called()

    def test_retry_only_displaced_window_when_destination_exists(self):
        app = self.open_window("editor")
        self.send(app, "ready")
        self.windows["editor"]["output"] = "DP-1"
        screen = self.screens.pop(app.number)
        self.tick()
        self.clock.monotonic.return_value += 6
        self.tick()
        self.desktop.repair.assert_not_called()
        self.screens[app.number] = screen
        self.tick()
        self.tick()
        self.desktop.repair.assert_called_once_with("editor")
        self.assertFalse(app.rect)
        self.send(app, "input", kind="down")
        self.outputs.input.assert_not_called()
        self.desktop.repair.side_effect = lambda key: self.assign(key, app.name)
        self.clock.monotonic.return_value += 2
        self.tick()
        self.tick()
        self.assertTrue(app.rect)
        self.assertEqual(app.repair_after, 0)
        self.assertTrue(self.panel.rect)

    def test_late_resize_allows_asynchronous_kwin_placement(self):
        app = self.open_window("editor")
        self.send(app, "ready")
        self.clock.monotonic.return_value = 110.0
        self.send(app, "resize", width=900, height=600)
        self.clock.monotonic.return_value = 110.5
        self.tick()
        self.windows["editor"]["output"] = "DP-1"
        self.tick()
        self.assertFalse(app.rect)
        self.assign("editor", app.name)
        self.tick()
        self.assertEqual(app.rect[2:], (900, 600))

    def test_same_panel_moves_away_then_rebinds(self):
        self.clock.monotonic.return_value += 4
        self.windows["panel"]["output"] = "DP-1"
        self.tick()
        self.desktop.reassign_panel.assert_called_once_with("panel", self.panel.name)
        self.assertFalse(self.panel.rect)

    def test_focus_changes_lru_and_dock_never_competes_for_app_slots(self):
        first = self.open_window("first")
        second = self.open_window("second")
        self.send(first, "focus")
        third = self.open_window("third")
        self.desktop.minimize.assert_called_once_with("second")
        self.assertIsNone(third)
        self.clock.monotonic.return_value += 1
        self.tick()
        third = self.session.by_id("third")
        self.assertIsNotNone(third)
        self.assertEqual(third.number, second.number)
        self.assertIs(self.session.slots[0], self.panel)
        self.assertIs(self.session.by_id("first"), first)
        self.assertEqual(self.link.control.call_args_list[-2:], [
            call("slot_close", slot=second.number, generation=second.generation),
            call("slot_open", slot=second.number, generation=third.generation, title="third", width=1280, height=800),
        ])

    def test_stale_controls_cannot_target_reused_slot(self):
        old = self.open_window("old")
        del self.windows["old"]
        new = self.open_window("new")
        self.assertNotEqual(old.generation, new.generation)
        self.assertIsNotNone(new)
        self.assertNotEqual(new.number, old.number)
        used = new.used
        self.send(old, "ready")
        self.send(old, "focus")
        self.send(old, "input", kind="down")
        self.send(old, "resize", width=900, height=600)
        self.send(old, "minimize")
        self.clock.monotonic.return_value += 1
        self.tick()
        self.assertIs(self.session.by_id("new"), new)
        self.assertEqual(new.used, used)
        self.assertEqual(new.size, (1280, 800))
        self.capture.assert_not_called()
        self.outputs.input.assert_not_called()
        self.desktop.minimize.assert_not_called()
        self.send(new, "input", kind="down")
        self.assertEqual(self.outputs.input.call_args.args[0], (18000, 0, 1280, 800))

    def test_native_x_waits_for_kwin_minimize_then_allows_restore(self):
        app = self.open_window("editor")
        self.send(app, "ready")
        stream = app.capture
        self.send(app, "minimize")
        self.desktop.minimize.assert_called_once_with("editor")
        stream.stop.assert_called_once_with()
        self.desktop.release.assert_called_once_with("editor")
        self.outputs.remove.assert_called_once_with(app.number)
        self.tick()  # KWin still reports the old unminimized state.
        self.assertIsNone(self.session.by_id("editor"))
        self.windows["editor"]["minimized"] = True
        self.tick()
        self.assertIsNone(self.session.by_id("editor"))
        self.windows["editor"]["minimized"] = False
        self.tick()
        self.assertIsNone(self.session.by_id("editor"))
        self.clock.monotonic.return_value += .81
        self.tick()
        restored = self.session.by_id("editor")
        self.assertGreater(restored.generation, app.generation)
        self.link.control.assert_called_with("slot_open", slot=restored.number,
                                             generation=restored.generation, title="editor", width=1280, height=800)

    def test_rapid_restore_without_minimized_snapshot_is_not_blocked_forever(self):
        app = self.open_window("editor")
        self.send(app, "ready")
        self.send(app, "minimize")
        # The minimize command succeeded, but the user restored before the
        # polling snapshot. Keep the window closed briefly, then recover.
        self.assertFalse(self.windows["editor"]["minimized"])
        self.clock.monotonic.return_value += .79
        self.tick()
        self.assertIsNone(self.session.by_id("editor"))
        self.clock.monotonic.return_value += .02
        self.tick()
        restored = self.session.by_id("editor")
        self.assertIsNotNone(restored)
        self.assertEqual(restored.number, app.number)
        self.assertGreater(restored.generation, app.generation)

    def test_recreated_panel_keeps_output_and_original_release_owner(self):
        self.send(self.panel, "ready")
        stream = self.panel.capture
        old = self.panel.generation
        panel = self.windows.pop("panel")
        self.tick()
        stream.stop.assert_called_once_with()
        self.windows["replacement"] = dict(panel, id="replacement")
        self.tick()
        dock = self.session.slots[0]
        self.assertGreater(dock.generation, old)
        self.link.control.assert_called_with("slot_open", slot=0,
                                             generation=dock.generation, title="KDE")
        self.session.command(dict(type="ready", slot=0, generation=old))
        self.assertIsNone(dock.capture)
        self.send(dock, "ready")
        self.assertEqual(self.capture.call_args.args[0], "replacement")
        self.outputs.create.assert_called_once_with(0, (1280, 800))
        self.session.close()
        self.desktop.release.assert_called_once_with("panel")
        self.outputs.remove.assert_called_once_with(0)

    def test_panel_popup_switches_capture_and_input_to_whole_output(self):
        self.send(self.panel, "ready")
        panel_stream = self.panel.capture
        self.popups.append(dict(output=self.panel.name))
        self.tick()
        panel_stream.stop.assert_called_once_with()
        self.assertIsNone(self.capture.call_args.args[0])
        self.assertEqual(self.capture.call_args.kwargs["node"], 50)
        self.send(self.panel, "input", kind="down")
        self.assertEqual(self.outputs.input.call_args.args[0], (10000, 0, 1280, 800))
        self.popups.clear()
        self.tick()
        self.assertEqual(self.capture.call_args.args[0], "panel")
        self.assertEqual(self.panel.rect, (10000, 0, 1280, 64))

    def test_resize_coalesces_and_waits_for_new_geometry_before_capture(self):
        app = self.open_window("editor")
        self.send(app, "ready")
        stream = app.capture
        self.outputs.create.reset_mock()
        self.send(app, "resize", width=900, height=600)
        self.clock.monotonic.return_value += .25
        self.send(app, "resize", width=1001, height=701)
        self.clock.monotonic.return_value += .2
        self.tick()
        self.outputs.create.assert_not_called()
        stream.stop.assert_not_called()
        self.clock.monotonic.return_value += .2
        self.tick()
        stream.stop.assert_called_once_with()
        self.outputs.create.assert_called_once_with(app.number, (1000, 700))
        self.assertIsNone(app.capture)
        self.send(app, "input", kind="down")
        self.outputs.input.assert_not_called()
        self.tick()
        app.capture.start.assert_called_once_with()
        self.assertEqual(app.rect, (14000, 0, 1000, 700))

    def test_transport_retains_existing_inactive_panel_until_ready(self):
        app = self.open_window("editor")
        self.send(app, "ready")
        stream = app.capture
        old = app.generation
        self.session.transport_suspend()
        stream.stop.assert_called_once_with()
        self.assertFalse(app.ready)
        self.assertTrue(app.transport_retained)
        self.assertEqual(self.session.transport_manifest()[1]["generation"], old)
        self.outputs.remove.assert_not_called()
        self.session.transport_resume(self.link)
        self.clock.monotonic.return_value += 30
        self.tick()
        self.assertIs(self.session.by_id("editor"), app)
        self.desktop.minimize.assert_not_called()
        self.send(app, "ready")
        self.assertTrue(app.ready)
        self.assertFalse(app.transport_retained)
        self.assertEqual(app.generation, old)

    def test_ready_restarts_capture_and_only_current_stream_can_publish_kst1(self):
        app = self.open_window("editor")
        self.capture.assert_not_called()
        self.send(app, "ready")
        old_publish = self.capture.call_args.args[1]
        self.send(app, "ready")
        publish = self.capture.call_args.args[1]
        payload = b"\x00\x00\x00\x01\x65" + bytes(range(256)) * 256
        pts = 2**40 + 17
        old_publish(payload, pts, 1280, 800)
        self.link.frame.assert_not_called()
        publish(payload, pts, 1280, 800)
        self.link.frame.assert_called_once()
        packet, = self.link.frame.call_args.args
        magic, header_len, data_len = struct.unpack("!4sHI", packet[:10])
        self.assertEqual(magic, b"KST1")
        self.assertEqual(data_len, len(payload))
        self.assertEqual(json.loads(packet[10:10 + header_len]), dict(
            slot=app.number, generation=app.generation, pts_us=pts, width=1280, height=800))
        self.assertEqual(packet[10 + header_len:], payload)


class FocusSyncTests(SessionFixture):
    options = dict(focus_sync=True)

    def test_kwin_focus_announces_existing_ready_panel_once(self):
        a = self.open_window("a")
        b = self.open_window("b")
        self.windows["a"]["active"] = True
        self.tick()
        self.assertNotIn("focus", [c.args[0] for c in self.link.control.call_args_list])
        self.send(a, "ready")
        self.tick()
        self.link.control.assert_called_with("focus", slot=a.number, generation=a.generation, seq=1)
        self.link.control.reset_mock()
        self.tick()
        self.link.control.assert_not_called()
        self.send(a, "focus", ack=1)
        self.desktop.focus.assert_not_called()
        self.send(b, "ready")
        self.windows["a"]["active"] = False
        self.windows["b"]["active"] = True
        self.tick()
        self.link.control.assert_called_once_with("focus", slot=b.number, generation=b.generation, seq=2)

    def test_quest_focus_activates_kwin_without_echo(self):
        app = self.open_window("app")
        self.send(app, "ready")
        self.desktop.focus.return_value = True
        self.link.control.reset_mock()
        self.send(app, "focus")
        self.desktop.focus.assert_called_once_with("app")
        self.windows["app"]["active"] = True
        self.tick()
        self.link.control.assert_not_called()
        self.send(self.panel, "focus")
        self.desktop.focus.assert_called_once_with("app")
        self.session.command(dict(type="focus", slot=app.number, generation=app.generation-1))
        self.desktop.focus.assert_called_once_with("app")


class DockRegionTests(SessionFixture):
    options = dict(dock_regions=True)

    def test_floating_panel_excludes_wallpaper_margin(self):
        self.windows["panel"].update(y=738, height=62, floating_height=46)
        self.tick()
        self.send(self.panel, "ready")
        publish = self.capture.call_args.args[1]
        self.assertEqual(self.header(publish)["regions"],
                         [[8/1280, 746/800, 1272/1280, 792/800]])

    def header(self, publish):
        self.link.frame.reset_mock()
        publish(b"frame", 123, 1280, 800)
        self.link.frame.assert_called_once()
        packet, = self.link.frame.call_args.args
        magic, length, _ = struct.unpack("!4sHI", packet[:10])
        self.assertEqual(magic, b"KST1")
        return json.loads(packet[10:10 + length])

    def test_popup_regions_update_on_one_output_stream(self):
        self.windows["panel"].update(x=10160, y=736, width=960)
        self.tick()
        self.send(self.panel, "ready")
        self.assertEqual(self.panel.rect, (10000, 0, 1280, 800))
        self.assertIsNone(self.capture.call_args.args[0])
        self.assertEqual(self.capture.call_args.kwargs["node"], 50)
        publish = self.capture.call_args.args[1]
        panel = [.125, .92, .875, 1]
        self.assertEqual(self.header(publish)["regions"], [panel])

        self.popups.extend([
            dict(output=self.panel.name, x=9840, y=400, width=480, height=320),
            dict(output=self.panel.name, x=10960, y=-80, width=480, height=280),
            dict(output=self.panel.name, x=11280, y=0, width=80, height=80),
            dict(output=self.panel.name, x=10400, y=0, width=0, height=80),
            dict(output="DP-1", x=10400, y=0, width=80, height=80),
        ])
        self.tick()
        self.assertEqual(self.header(publish)["regions"],
                         [panel, [0, .5, .25, .9], [.75, 0, 1, .25]])
        self.popups[0].update(x=10320, y=560)
        self.popups.pop(1)
        self.tick()
        self.assertEqual(self.header(publish)["regions"], [panel, [.25, .7, .625, 1]])
        self.popups.clear()
        self.tick()
        self.assertEqual(self.header(publish)["regions"], [panel])
        self.capture.assert_called_once()
        self.panel.capture.stop.assert_not_called()

    def test_popup_dismissal_keeps_input_relative_to_output(self):
        self.send(self.panel, "ready")
        self.popups.append(dict(output=self.panel.name, x=10320, y=200, width=640, height=400))
        self.tick()
        self.send(self.panel, "input", kind="down", x=.5, y=.5)
        self.popups.clear()
        self.tick()
        self.send(self.panel, "input", kind="up", x=.5, y=.5)
        self.send(self.panel, "input", kind="down", x=.5, y=.5)
        self.send(self.panel, "input", kind="down", x=.5, y=.04)
        screen = (10000, 0, 1280, 800)
        event = dict(type="input", slot=0, generation=self.panel.generation, x=.5)
        self.assertEqual(self.outputs.input.call_args_list, [
            call(screen, dict(event, kind="down", y=.5)),
            call(screen, dict(event, kind="up", y=.5)),
            call(screen, dict(event, kind="down", y=.04)),
        ])

    def test_app_video_still_captures_window_without_regions(self):
        app = self.open_window("editor")
        self.send(app, "ready")
        uuid, publish = self.capture.call_args.args
        self.assertEqual(uuid, "editor")
        self.assertEqual(self.header(publish), dict(slot=app.number, generation=app.generation,
                                                    width=1280, height=800, pts_us=123))


if __name__ == "__main__":
    unittest.main()
