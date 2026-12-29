"""Startup should expose only the dock, without losing existing apps."""
from test_kuest_host import SessionFixture

class InitialMinimizeTests(SessionFixture):
    def test_existing_apps_minimized_restored_or_new_stream(self):
        self.session.minimize_initial=True
        self.windows["existing"]=dict(id="existing",title="existing",dock=False,minimized=False,
            active=True,output="DP-1",x=0,y=0,width=800,height=600)
        self.desktop.minimize.side_effect=lambda id:self.windows[id].update(minimized=True)
        self.tick()
        self.desktop.minimize.assert_called_once_with("existing")
        self.assertIsNone(self.session.by_id("existing"))
        self.tick()
        self.windows["existing"]["minimized"]=False
        self.clock.monotonic.return_value += 1
        self.tick()
        self.assertIsNotNone(self.session.by_id("existing"))
        self.open_window("new")
        self.assertIsNotNone(self.session.by_id("new"))
        self.desktop.minimize.assert_called_once_with("existing")
