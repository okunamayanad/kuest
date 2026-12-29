from test_kuest_host import SessionFixture

class SpectacleTests(SessionFixture):
    def test_selection_uses_existing_node_without_a_new_slot(self):
        app=self.open_window("app")
        self.send(app,"ready")
        self.desktop.snapshot.side_effect=lambda:dict(windows=[w.copy() for w in self.windows.values()],
            outputs=list(self.screens.values()),popups=[],capture_overlays=self.overlays)
        self.overlays=[dict(id="selection",output=app.name)]
        gen=app.generation
        self.tick()
        self.assertEqual(app.overlay_uuid,"selection")
        self.assertEqual(self.capture.call_args.args[0],None)
        self.assertEqual(self.capture.call_args.kwargs["node"],app.node)
        self.assertEqual(app.generation,gen)
        self.assertEqual(len(self.session.slots),2)
        self.send(app,"focus")
        self.desktop.focus_capture.assert_called_once_with("selection")
        self.overlays=[]
        self.tick()
        self.assertEqual(app.overlay_uuid,"")
        self.assertEqual(self.capture.call_args.args[0],"app")
        result=self.open_window("spectacle-result")
        self.assertIsNotNone(result)
        self.overlays=[dict(id="selection2",output=app.name)]
        self.tick()
        self.assertEqual(result.overlay_uuid,"")
        self.assertEqual(app.overlay_uuid,"selection2")
