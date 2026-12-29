"""Session-owned KDE idle inhibition, independent of user settings."""
import logging
import dbus

log = logging.getLogger("kuest")
APIS = (
    ("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver"),
    ("org.freedesktop.PowerManagement", "/org/freedesktop/PowerManagement/Inhibit",
     "org.freedesktop.PowerManagement.Inhibit"),
)


class IdleInhibitor:
    """Keep one private D-Bus connection alive for both inhibition cookies.

    KDE removes inhibitors when their originating D-Bus connection vanishes,
    including a host process crash. Manual screen locking is not changed.
    """
    def __init__(self, bus_factory=dbus.SessionBus):
        self.bus = None
        self.leases = []
        try:
            self.bus = bus_factory(private=True)
        except dbus.DBusException as exc:
            log.warning("Session bus unavailable for idle inhibition: %s", exc)

    def start(self):
        if self.bus is None:
            return
        for service, path, iface in APIS:
            try:
                api = dbus.Interface(self.bus.get_object(service, path, introspect=False), iface)
                cookie = api.Inhibit("Kuest", "Active headset session", timeout=3)
                self.leases.append((api, cookie))
                log.info("Session idle inhibitor acquired: %s", iface)
            except dbus.DBusException as exc:
                log.warning("Idle inhibitor unavailable (%s): %s", iface, exc)

    def close(self):
        try:
            for api, cookie in reversed(self.leases):
                try:
                    api.UnInhibit(cookie, timeout=3)
                except dbus.DBusException as exc:
                    log.warning("Idle inhibitor release returned: %s", exc)
            self.leases.clear()
        finally:
            if self.bus is not None:
                self.bus.close()
                self.bus = None
