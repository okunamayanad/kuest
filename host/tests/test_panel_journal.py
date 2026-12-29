from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2] / "kwin"))
from panel_journal import PanelJournal
from desktop import Desktop


class PanelJournalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "state" / "panel-lease.json"
        self.journal = PanelJournal(self.path)
        self.journal.save(97, "DP-1", "Virtual-kuest-0")

    def test_durable_lease_can_be_read_after_process_restart(self):
        value=PanelJournal(self.path).load()
        self.assertEqual(value, dict(panel=97, original="DP-1", target="Virtual-kuest-0"))
        with self.assertRaises(ValueError):
            self.journal.save(98, "HDMI-1", "Virtual-kuest-0")
        self.assertEqual(self.path.stat().st_mode & 0o077, 0)
        self.journal.clear(value)
        self.assertIsNone(self.journal.load())

    def make_desktop(self, physical, status):
        d = Desktop()
        d.panel_journal = PanelJournal(self.path)
        d.snapshot = Mock(return_value=dict(outputs=[dict(name=n) for n in physical]))
        d.plasma = Mock(return_value=status)
        d.move_panel = Mock(return_value=True)
        return d

    def test_recover_stranded_panel_without_touching_other_panels(self):
        d = self.make_desktop(["DP-1"], "stranded")
        d.recover_panel()
        d.move_panel.assert_called_once_with(97, "DP-1")
        self.assertIsNone(self.journal.load())

    def test_leave_user_moved_panel_alone(self):
        d = self.make_desktop(["DP-1", "HDMI-1"], "physical")
        d.recover_panel()
        d.move_panel.assert_not_called()
        self.assertIsNone(self.journal.load())

    def test_disconnected_origin_preserves_recovery_record(self):
        d = self.make_desktop(["HDMI-1"], "stranded")
        d.recover_panel()
        d.move_panel.assert_not_called()
        self.assertIsNotNone(self.journal.load())

    def test_failed_panel_move_keeps_lease(self):
        d = self.make_desktop(["DP-1"], "stranded")
        d.move_panel.return_value=False
        d.recover_panel()
        self.assertIsNotNone(self.journal.load())

class DesktopReplyTests(unittest.TestCase):
    def test_late_minimize_response_does_not_poison_next_snapshot(self):
        import queue
        from unittest.mock import patch
        d=Desktop()
        d.sequence=1
        d.exchange=Mock()
        d.exchange.results=queue.Queue()
        d.exchange.results.put(dict(seq=1,data=dict(minimized=False)))
        d.exchange.results.put(dict(seq=2,data=dict(windows=[])))
        with patch("desktop.GLib.idle_add"):
            self.assertEqual(d.call("snapshot"),dict(windows=[]))
