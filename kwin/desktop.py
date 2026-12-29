"""Session-scoped KWin scripting connection, with synchronous host operations."""
import json
import logging
from pathlib import Path
import queue
import threading
import time
import uuid

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
from panel_journal import PanelJournal

SERVICE = "org.kuest.Desktop"


class Exchange(dbus.service.Object):
    def __init__(self, bus):
        super().__init__(bus, "/org/kuest/Desktop")
        self.commands = queue.Queue()
        self.results = queue.Queue()
        self.pending = None
        self.input_lock = threading.Lock()
        self.input_cursor = {}
        self.input_drag = queue.Queue(maxsize=32)

    @dbus.service.method(SERVICE, in_signature="s", out_signature="s",
                         async_callbacks=("reply", "fail"), sender_keyword="sender")
    def Exchange(self, value, reply, fail, sender=None):
        if sender != self.kwin:
            fail(dbus.exceptions.DBusException("Not the session compositor"))
            return
        response = json.loads(value)
        if response.get("seq"):
            self.results.put(response)
        self.pending = reply
        self.dispatch()

    @dbus.service.method(SERVICE, in_signature="s", out_signature="", sender_keyword="sender")
    def InputState(self, value, sender=None):
        if sender != self.kwin or len(value) > 1500000:
            return
        try:
            state = json.loads(value)
            kind = state.get("kind")
            if kind == "cursor":
                output = state.get("output")
                if isinstance(output, str) and output.startswith("Virtual-kuest-"):
                    with self.input_lock:
                        self.input_cursor[output] = state
            elif kind in ("drag_start", "drag_end", "drag_icon"):
                self.input_drag.put_nowait(state)
        except (ValueError, TypeError, AttributeError, queue.Full):
            logging.warning("KWin native input state rejected")

    def take_input_states(self):
        with self.input_lock:
            cursors = list(self.input_cursor.values())
            self.input_cursor.clear()
        events = []
        while True:
            try:
                events.append(self.input_drag.get_nowait())
            except queue.Empty:
                break
        return events + cursors

    def dispatch(self):
        if self.pending and not self.commands.empty():
            callback, self.pending = self.pending, None
            callback(self.commands.get_nowait())
        return False

    def heartbeat(self):
        if self.pending and self.commands.empty():
            self.commands.put('{"op":"noop","seq":0}')
            self.dispatch()
        return True


class Desktop:
    def __init__(self):
        self.plugin = "kuest_" + uuid.uuid4().hex
        self.sequence = 0
        self.panels = {}
        self.panel_journal = PanelJournal()
        self.panel_heights = {}
        self.started = False
        self.input_observer_owned = False

    def start(self):
        self.bus = dbus.SessionBus(private=True, mainloop=DBusGMainLoop())
        self.name = dbus.service.BusName(SERVICE, bus=self.bus, do_not_queue=True)
        self.exchange = Exchange(self.bus)
        self.exchange.kwin = self.bus.get_name_owner("org.kde.KWin")
        self.loop = GLib.MainLoop()
        self.thread = threading.Thread(target=self.loop.run, daemon=True)
        self.thread.start()
        self.timer = GLib.timeout_add_seconds(5, self.exchange.heartbeat)
        self.scripting = self.interface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting")
        self.started = True
        try:
            index = self.scripting.loadScript(str(Path(__file__).with_name("kuest.js").resolve()), self.plugin)
            if index < 0:
                raise RuntimeError("KWin rejected session script")
            self.interface("org.kde.KWin", f"/Scripting/Script{index}", "org.kde.kwin.Script").run()
            self.snapshot()
            self.recover_panel()
        except BaseException:
            self.shutdown()
            raise

    def start_input_observer(self):
        try:
            effects = self.interface("org.kde.KWin", "/Effects", "org.kde.kwin.Effects")
            name = "kuest_input_observer"
            if effects.isEffectLoaded(name):
                return True
            self.input_observer_owned = bool(effects.loadEffect(name))
            return self.input_observer_owned
        except dbus.DBusException as exc:
            logging.warning("Native input observer unavailable: %s", exc)
            return False

    def take_input_states(self):
        return self.exchange.take_input_states()

    def interface(self, service, path, iface):
        return dbus.Interface(self.bus.get_object(service, path, introspect=False), iface)

    def call(self, op, **args):
        self.sequence += 1
        self.exchange.commands.put(json.dumps(dict(op=op, seq=self.sequence, **args)))
        GLib.idle_add(self.exchange.dispatch)
        # A timed-out minimize can still complete. Discard its delayed
        # reply so it cannot poison all subsequent serialized requests.
        deadline = time.monotonic() + 4
        while True:
            try:
                response = self.exchange.results.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise TimeoutError("KWin failed to answer " + op) from None
            seq = response["seq"]
            if seq < self.sequence:
                if time.monotonic() >= deadline:
                    raise TimeoutError("KWin failed to answer " + op)
                continue
            if seq != self.sequence or "error" in response:
                raise RuntimeError(str(response))
            return response["data"]

    def snapshot(self):
        state = self.call("snapshot")
        try:
            state["locked"] = bool(self.interface("org.freedesktop.ScreenSaver", "/ScreenSaver",
                                                   "org.freedesktop.ScreenSaver").GetActive(timeout=1))
        except dbus.DBusException:
            pass
        for window in state["windows"]:
            if window["dock"] and window["output"] in self.panel_heights:
                window["floating_height"] = self.panel_heights[window["output"]]
        return state

    def plasma(self, code):
        api = self.interface("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell")
        return str(api.evaluateScript(code, timeout=4)).strip()

    def move_panel(self, panel, connector):
        for _ in range(25):
            result = self.plasma(f"""
                var p=panelById({int(panel)}), target=screenForConnector({json.dumps(connector)});
                if (!p) print("gone");
                else if (target < 0 || target >= screenCount) print("wait");
                else {{
                    p.screen = target;
                    if (p.screen !== target) print("wait");
                    else print(p.floating && p.location === "bottom" ? p.height : 0);
                }}
            """)
            if result == "gone":
                return False
            if result.isdecimal():
                if connector.startswith("Virtual-kuest-"):
                    self.panel_heights[connector] = int(result)
                return True
            time.sleep(.08)
        raise RuntimeError(f"Plasma could not place panel on {connector}: {result}")

    def task_panels(self, connector):
        raw = self.plasma(f"""
            var source = screenForConnector({json.dumps(connector)});
            print(JSON.stringify(panels().filter(p => p.screen === source &&
                p.widgets().some(w => w.type === 'org.kde.plasma.icontasks' ||
                                      w.type === 'org.kde.plasma.taskmanager')).map(p => p.id)));
        """)
        return json.loads(raw)

    def recover_panel(self):
        """Restore only the recorded panel if it is stranded after a crash.

        If the user moved it to another valid physical monitor, honor that
        choice. Never edit Plasma configuration on disk or recreate a panel.
        """
        lease = self.panel_journal.load()
        if lease is None:
            return
        state = self.snapshot()
        names = [o["name"] for o in state["outputs"]
                 if not o["name"].startswith("Virtual-kuest-")]
        panel = lease["panel"]
        result = self.plasma(f"""
            var p=panelById({panel});
            var physical={json.dumps(names)}.map(n => screenForConnector(n)).filter(n => n >= 0);
            if (!p) print("gone");
            else if (physical.indexOf(p.screen) >= 0) print("physical");
            else print("stranded");
        """)
        if result in ("gone", "physical"):
            self.panel_journal.clear(lease)
        elif result == "stranded" and lease["original"] in names:
            if self.move_panel(panel, lease["original"]):
                self.panel_journal.clear(lease)
                logging.info("Recovered Kuest panel %s to %s", panel, lease["original"])
        else:
            logging.warning("Previous Kuest panel lease unresolved; original connector unavailable")

    def assign(self, key, output):
        state = self.snapshot()
        window = next((w for w in state["windows"] if w["id"] == key), None)
        if not window:
            return
        if window["dock"]:
            # Moving Panel.screen can replace the KWin window and UUID.
            # Keep the Plasma containment and the original connector separately.
            connectors = dict.fromkeys(w["output"] for w in state["windows"] if w["dock"])
            for connector in connectors:
                ids = self.task_panels(connector)
                if ids:
                    self.panel_journal.save(ids[0], connector, output)
                    self.panels[key] = ids[0], connector
                    self.move_panel(ids[0], output)
                    return
            raise RuntimeError("Plasma has no panel with a task manager")
        else:
            info = self.interface("org.kde.KWin", "/KWin", "org.kde.KWin").getWindowInfo(key)
            self.call("assign", id=key, output=output,
                      maxH=bool(info.get("maximizeHorizontal")), maxV=bool(info.get("maximizeVertical")))

    def repair(self, key):
        self.call("repair", id=key)

    def reassign_panel(self, key, output):
        panel, original = self.panels[key]
        try:
            if not self.move_panel(panel, output):
                ids = self.task_panels(original)
                if ids:
                    # If the previous containment was deleted, do not
                    # silently overwrite its lease with a different panel.
                    if ids[0] == panel:
                        self.move_panel(panel, output)
        except (dbus.DBusException, RuntimeError, ValueError) as exc:
            logging.warning("Waiting for Plasma panel during restart: %s", exc)

    def focus(self, key):
        return self.call("focus", id=key).get("focused", False)

    def focus_capture(self, key):
        return self.call("focus_capture",id=key).get("focused",False)

    def minimize(self, key):
        result = self.call("minimize", id=key)
        if result.get("minimized") is False:
            raise RuntimeError("KWin rejected minimize")

    def release(self, key):
        if key in self.panels:
            panel, connector = self.panels[key]
            if not connector.startswith("Virtual-kuest-"):
                try:
                    if self.move_panel(panel, connector):
                        self.panel_journal.clear(dict(panel=panel, original=connector,
                                                      target="Virtual-kuest-0"))
                except (dbus.DBusException, RuntimeError, OSError, ValueError) as exc:
                    logging.warning("Panel unavailable during shutdown: %s", exc)
            del self.panels[key]
        else:
            self.call("release", id=key)

    def shutdown(self):
        if self.input_observer_owned:
            try:
                self.interface("org.kde.KWin", "/Effects", "org.kde.kwin.Effects").unloadEffect("kuest_input_observer")
            except dbus.DBusException:
                pass
            self.input_observer_owned = False
        GLib.source_remove(self.timer)
        try:
            self.scripting.unloadScript(self.plugin)
        finally:
            self.loop.quit()
            self.thread.join(2)
            self.exchange.remove_from_connection()
            self.name = None
            self.bus.close()
            self.started = False

    def close(self):
        if self.started:
            try:
                for key in list(self.panels):
                    self.release(key)
                self.call("restore")
            finally:
                self.shutdown()
