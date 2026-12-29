from test_kuest_host import SessionFixture
from unittest.mock import call

class NativeDragTests(SessionFixture):
    def start_drag(self):
        self.source=self.open_window("source")
        self.target=self.open_window("target")
        self.send(self.source,"ready")
        self.send(self.target,"ready")
        self.session.native_input=True
        self.outputs.buttons={272}
        self.outputs.touches={}
        self.desktop.take_input_states.return_value=[
            dict(kind="drag_start",output=self.source.name,png="",touch=False)]
        self.session.process_native_input()
        self.assertIsNotNone(self.session.drag)
    def test_cross_panel_drop(self):
        self.start_drag()
        token=self.session.drag["id"]
        self.send(self.target,"drag",drag=token,kind="move",x=.5,y=.6)
        self.send(self.target,"drag",drag=token,kind="drop",x=.7,y=.8)
        self.assertEqual(self.outputs.input.call_args_list,[
            call(self.target.rect,dict(kind="move",x=.5,y=.6)),
            call(self.target.rect,dict(kind="move",x=.7,y=.8)),
            call(self.target.rect,dict(kind="up",button=272,x=.7,y=.8))])
        self.assertIsNone(self.session.drag)
    def test_reject_stale_drop_and_cancel_source(self):
        self.start_drag()
        token=self.session.drag["id"]
        self.send(self.target,"drag",drag=token+1,kind="drop",x=.5,y=.6)
        self.outputs.input.assert_not_called()
        self.send(self.source,"drag",drag=token,kind="cancel",x=0,y=0)
        self.outputs.send.assert_has_calls([call("key 1 1"),call("key 1 0")])
        self.assertIsNone(self.session.drag)
