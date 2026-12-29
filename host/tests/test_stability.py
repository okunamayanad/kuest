from unittest.mock import Mock, patch
import unittest
import dbus
from test_kuest_host import SessionFixture
from inhibit import IdleInhibitor, APIS


class StabilityTests(SessionFixture):
    def test_lru_failure_preserves_session_and_tries_next_victim(self):
        first, second = self.open_window("one"), self.open_window("two")
        self.desktop.minimize.side_effect = [RuntimeError("KWin rejected minimize"), None]
        self.windows["third"] = dict(self.windows["one"], id="third", output="DP-1")
        with self.assertLogs("kuest", "WARNING"):
            self.tick()
        self.assertIs(self.session.by_id("one"), first)
        self.assertIs(self.session.by_id("two"), second)
        self.assertTrue(self.session.running)
        self.tick()
        self.assertIsNone(self.session.by_id("two"))
        self.assertIs(self.session.by_id("one"), first)
        self.assertEqual(self.desktop.minimize.call_count, 2)

    def test_disappearing_victim_reconciles_without_crash(self):
        first, second = self.open_window("one"), self.open_window("two")
        def gone(key):
            del self.windows[key]
            raise RuntimeError("KWin rejected minimize")
        self.desktop.minimize.side_effect = gone
        self.windows["third"] = dict(self.windows["one"], id="third", output="DP-1")
        with self.assertLogs("kuest", "WARNING"):
            self.tick()
        self.tick()
        self.assertIsNone(self.session.by_id("one"))
        self.assertIs(self.session.by_id("two"), second)
        self.clock.monotonic.return_value += 1
        self.tick()
        self.assertIsNotNone(self.session.by_id("third"))

    def test_manual_lock_pauses_capture_and_ignores_input_until_unlock(self):
        app = self.open_window("editor")
        self.send(app, "ready")
        stream = app.capture
        original = self.desktop.snapshot.side_effect
        self.desktop.snapshot.side_effect = lambda: dict(original(), locked=True)
        self.tick()
        self.assertTrue(self.session.locked)
        self.assertIsNone(app.capture)
        stream.stop.assert_called_once()
        self.send(app, "input", kind="down", x=.5, y=.5)
        self.outputs.input.assert_not_called()
        self.desktop.snapshot.side_effect = original
        self.tick()
        self.assertFalse(self.session.locked)
        self.assertIsNotNone(app.capture)
        self.assertIsNot(app.capture, stream)

class InhibitorTests(unittest.TestCase):
    def test_private_bus_and_reverse_release(self):
        bus, first, second = Mock(), Mock(), Mock()
        first.Inhibit.return_value, second.Inhibit.return_value = 17, 19
        factory = Mock(return_value=bus)
        with patch("inhibit.dbus.Interface", side_effect=[first, second]):
            lease = IdleInhibitor(factory)
            lease.start()
        factory.assert_called_once_with(private=True)
        first.Inhibit.assert_called_once()
        second.Inhibit.assert_called_once()
        lease.close()
        first.UnInhibit.assert_called_once_with(17, timeout=3)
        second.UnInhibit.assert_called_once_with(19, timeout=3)
        bus.close.assert_called_once()

    def test_partial_failure_still_releases_successful_inhibitor(self):
        bus, first, second = Mock(), Mock(), Mock()
        first.Inhibit.side_effect = dbus.DBusException("unavailable")
        second.Inhibit.return_value = 19
        with patch("inhibit.dbus.Interface", side_effect=[first, second]), self.assertLogs("kuest", "WARNING"):
            lease = IdleInhibitor(Mock(return_value=bus))
            lease.start()
        lease.close()
        first.UnInhibit.assert_not_called()
        second.UnInhibit.assert_called_once_with(19, timeout=3)
        bus.close.assert_called_once()

class NativeCloseTests(SessionFixture):
    def test_native_close_retries_after_rejection_without_lru(self):
        app = self.open_window("one")
        self.desktop.minimize.side_effect = [RuntimeError("KWin rejected minimize"), None]
        with self.assertLogs("kuest", "WARNING"):
            self.send(app, "minimize")
        self.tick()
        self.assertIs(self.session.by_id("one"), app)
        self.assertEqual(self.desktop.minimize.call_count, 1)
        self.clock.monotonic.return_value += 2.1
        self.tick()
        self.assertIsNone(self.session.by_id("one"))
        self.assertEqual(self.desktop.minimize.call_count, 2)
