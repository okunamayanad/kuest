from test_kuest_host import SessionFixture
from unittest.mock import Mock

class CursorReplayTests(SessionFixture):
    def test_cursor_before_ready_and_through_reconnect(self):
        app = self.open_window("cursor")
        self.session.native_input = True
        self.desktop.take_input_states.return_value = [
            dict(kind="cursor",output=app.name,png="YWJj",hotX=2,hotY=3)]
        self.session.process_native_input()
        self.link.frame.assert_not_called()
        self.assertIsNotNone(app.cursor_packet)
        self.send(app,"ready")
        self.link.frame.assert_called_once_with(app.cursor_packet)
        self.session.process_native_input()
        self.assertEqual(self.link.frame.call_count,1)
        self.session.transport_suspend()
        replacement=Mock()
        self.session.transport_resume(replacement)
        self.desktop.take_input_states.return_value=[]
        self.send(app,"ready")
        replacement.frame.assert_called_once_with(app.cursor_packet)
        self.session.drop(app)
        self.assertIsNone(app.cursor_packet)
