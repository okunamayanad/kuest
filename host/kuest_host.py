"""One serialized controller per Quest connection. KWin owns window state."""
from dataclasses import dataclass
import json
import base64
import logging
import os
import struct
import time

log = logging.getLogger("kuest")


def encode_frame(slot, generation, data, pts_us, width, height, regions=None):
    fields = dict(slot=slot, generation=generation, width=width, height=height, pts_us=pts_us)
    if regions is not None:
        fields["regions"] = regions
    header = json.dumps(fields, separators=(",", ":")).encode()
    return struct.pack("!4sHI", b"KST1", len(header), len(data)) + header + data


def encode_input_image(record, slot, generation, payload, **extra):
    head = json.dumps(dict(record=record, slot=slot, generation=generation, **extra),
                      separators=(",", ":")).encode()
    return struct.pack("!4sHI", b"KST1", len(head), len(payload)) + head + payload


def visible_regions(screen, panel, popups):
    """KWin logical coordinates to normalized bounds of the dock's video."""
    x, y = screen["x"], screen["y"]
    width, height = screen["width"], screen["height"]
    if width <= 0 or height <= 0:
        return ()

    def bounds(w):
        left, top = w["x"] - x, w["y"] - y
        right, bottom = left + w["width"], top + w["height"]
        if max(0, left) < min(width, right) and max(0, top) < min(height, bottom):
            return (max(0, left / width), max(0, top / height),
                    min(1, right / width), min(1, bottom / height))

    # A floating Plasma panel includes equal wallpaper margins in its KWin
    # frame. Plasma reports the actual panel thickness in logical pixels.
    thickness = panel.get("floating_height", 0)
    if 0 < thickness < panel["height"] and panel["width"] > panel["height"]:
        margin = (panel["height"] - thickness) / 2
        panel = dict(panel, x=panel["x"] + margin, y=panel["y"] + margin,
                     width=panel["width"] - margin * 2, height=thickness)
    panel_rect = bounds(panel)
    if not panel_rect:
        return ()
    regions = [panel_rect]
    for popup in popups:
        if popup["output"] == screen["name"] and (rect := bounds(popup)):
            regions.append(rect)
    # Replace the tuple atomically for the encoder thread.
    return tuple(regions[:64])


def size(width, height):
    scale = min(1, 3840 / max(1, width), 2160 / max(1, height))
    return max(320, int(width * scale) & ~1), max(240, int(height * scale) & ~1)


@dataclass
class Slot:
    number: int
    generation: int
    uuid: str
    size: tuple
    used: int
    title: str = ""
    owner: str = ""
    name: str = ""
    node: int = 0
    ready: bool = False
    capture: object = None
    rect: tuple = ()
    pending: tuple = ()
    full_dock: bool = False
    regions: tuple | None = None
    retry: float = 0
    announced: float = 0
    repair_after: float = 0
    transport_retained: bool = False
    overlay_uuid: str = ""
    minimize_retry: float = 0
    minimize_pending: bool = False
    cursor_packet: bytes | None = None


class Session:
    def __init__(self, desktop, outputs, link, capture, *, limit=11, pids=None, bitrate=6000,
                 dock_regions=False, focus_sync=False, native_input=False, minimize_initial=False):
        if not 1 <= limit <= 11:
            raise ValueError("Application capacity must be between 1 and 11")
        self.desktop, self.outputs, self.link = desktop, outputs, link
        self.capture, self.limit, self.pids, self.bitrate = capture, limit, pids, bitrate
        self.dock_regions = dock_regions
        self.focus_sync = focus_sync
        self.native_input = native_input
        self.minimize_initial = minimize_initial
        self.initial_checked = False
        self.locked = False
        self.native_cursor_cache = {}
        self.drag = None
        self.drag_serial = 0
        self.focus_announced = None
        self.focus_sequence = 0
        self.focus_acked = 0
        self.video_stats = os.environ.get('KUEST_VIDEO_STATS') == '1'
        self.slots = {}
        self.generations = 0
        self.focused = None
        self.dock_popup_active = False
        self.blocked = set()
        self.reuse_after = {}
        self.restore_after = {}
        self.running = True

    def by_id(self, uuid):
        return next((s for s in self.slots.values() if s.uuid == uuid), None)

    def stop_video(self, s):
        previous, s.capture = s.capture, None
        if previous:
            previous.stop()

    def start_video(self, s):
        if not s.ready or s.capture or not s.rect or s.pending:
            return

        stats_started = time.monotonic()
        frames = 0
        max_send = 0.0
        report_stats = self.video_stats

        def publish(data, pts, width, height):
            nonlocal frames, stats_started, max_send
            if s.capture is stream:
                before = time.monotonic() if report_stats else 0
                self.link.frame(encode_frame(s.number, s.generation, data, pts, width, height, s.regions))
                if report_stats:
                    now = time.monotonic()
                    frames += 1
                    max_send = max(max_send, now - before)
                    elapsed = now - stats_started
                    if elapsed >= 5:
                        log.info("video stats slot=%d gen=%d fps=%.1f max_send_ms=%.1f",
                                 s.number, s.generation, frames / elapsed, max_send * 1000)
                        frames, max_send, stats_started = 0, 0.0, now

        # The transparent dock keeps a single output node across popup changes.
        # Other slots always use per-window capture.
        output_capture = s.full_dock or bool(s.overlay_uuid)
        opts = dict(node=s.node) if output_capture else {}
        stream = self.capture(None if output_capture else s.uuid, publish, bitrate=self.bitrate, **opts)
        s.capture = stream
        s.retry = time.monotonic() + 1
        stream.start()

    def place(self, s):
        s.name, s.node = self.outputs.create(s.number, s.size)
        self.desktop.assign(s.uuid, s.name)
        s.repair_after = 0
        log.info("assigned slot=%d output=%s size=%s", s.number, s.name, s.size)

    def add(self, window):
        if window["dock"]:
            number = 0
            dims = (size(window["width"], 800) if window["width"] >= window["height"]
                    else size(1280, window["height"]))
        else:
            now = time.monotonic()
            number = next((n for n in range(1, self.limit + 1)
                           if n not in self.slots and now >= self.reuse_after.get(n, 0)), None)
            if number is None:
                now = time.monotonic()
                if any(n not in self.slots and now < self.reuse_after.get(n, 0)
                       for n in range(1, self.limit + 1)):
                    return
                victims = [s for s in self.slots.values() if s.number and now >= s.minimize_retry]
                if not victims:
                    return
                victim = min(victims, key=lambda s: s.used)
                number = victim.number
                log.info("LRU minimize slot=%d", number)
                self.drop(victim, minimize=True)
                return
            dims = size(window["width"], window["height"])
        self.generations += 1
        s = Slot(number, self.generations, window["id"], dims, time.monotonic_ns())
        s.owner = s.uuid
        s.title = window.get("title", "")[:256]
        self.slots[number] = s
        self.place(s)
        self.link.control("slot_open", slot=number, generation=s.generation,
                          title=s.title, width=dims[0], height=dims[1])
        s.announced = time.monotonic()

    def release(self, s):
        if self.drag and self.drag["slot"] == s.number:
            self.cancel_native_drag()
        self.native_cursor_cache.pop(s.number, None)
        s.cursor_packet = None
        self.stop_video(s)
        self.outputs.release_buttons()
        self.outputs.release_keys()
        self.outputs.release_touches()
        try:
            self.desktop.release(s.owner)
        finally:
            self.outputs.remove(s.number)

    def drop(self, s, minimize=False, rapid_restore=False):
        if minimize:
            now = time.monotonic()
            if now < s.minimize_retry:
                return False
            try:
                self.desktop.minimize(s.uuid)
            except (RuntimeError, TimeoutError) as exc:
                # A closing window or a temporarily non-minimizable window
                # must not terminate the entire headset session. Reconcile
                # the next fresh snapshot; try another LRU victim if needed.
                s.minimize_retry = now + 2
                log.warning("Minimize deferred slot=%d: %s", s.number, exc)
                return False
            self.blocked.add(s.uuid)
        self.release(s)
        del self.slots[s.number]
        if s.number:
            now = time.monotonic()
            self.reuse_after[s.number] = now + 0.8
            # A rapid minimize/restore previously walked through different
            # slots, repeatedly opening native Activities and KWin outputs
            # while Android was still destroying the preceding task.
            self.restore_after[s.uuid] = (now + 0.8, rapid_restore)
            self.link.control("slot_close", slot=s.number, generation=s.generation)
        log.info("released slot=%d generation=%d", s.number, s.generation)
        return True

    def process_native_input(self):
        if not self.native_input or self.locked:
            return
        for state in self.desktop.take_input_states():
            kind = state.get("kind")
            if kind == "drag_end":
                if self.drag:
                    if self.drag["touch"]:
                        self.outputs.touch(self.drag["slot"],(0,0,1,1),dict(kind="up",id=self.drag["finger"]))
                    elif 272 in self.outputs.buttons:
                        self.outputs.send("button 272 0")
                        self.outputs.buttons.discard(272)
                self.finish_native_drag()
                continue
            slot = next((s for s in self.slots.values() if s.name == state.get("output")), None)
            if slot is None or (not slot.ready and kind != "cursor"):
                continue
            try:
                payload = base64.b64decode(state.get("png", ""), validate=True)
                if len(payload) > 1024*1024:
                    continue
                if kind == "cursor":
                    packet = encode_input_image("cursor", slot.number, slot.generation, payload,
                                                hotX=state.get("hotX",0), hotY=state.get("hotY",0))
                    slot.cursor_packet = packet
                    if slot.ready and self.native_cursor_cache.get(slot.number) != packet:
                        self.native_cursor_cache[slot.number] = packet
                        self.link.frame(packet)
                elif kind == "drag_start":
                    touch = state.get("touch") is True
                    fingers = [k[1] for k in self.outputs.touches if k[0] == slot.number] if touch else []
                    if self.drag or (touch and not fingers) or (not touch and 272 not in self.outputs.buttons):
                        continue
                    self.drag_serial += 1
                    self.drag = dict(id=self.drag_serial, slot=slot.number, gen=slot.generation,
                                     touch=touch, finger=fingers[0] if fingers else None)
                    self.link.frame(encode_input_image("drag_start",slot.number,slot.generation,payload,
                        drag=self.drag_serial, offsetX=state.get("offsetX",0), offsetY=state.get("offsetY",0)))
                    log.info("native drag start slot=%d drag=%d touch=%s",slot.number,self.drag_serial,touch)
                elif kind == "drag_icon" and self.drag and self.drag["slot"]==slot.number:
                    if payload:
                        self.link.frame(encode_input_image("drag_icon",slot.number,slot.generation,payload,
                            drag=self.drag["id"],offsetX=state.get("offsetX",0),offsetY=state.get("offsetY",0)))
            except (ValueError, TypeError):
                log.warning("Invalid KWin native input image")

    def finish_native_drag(self):
        if self.drag:
            d, self.drag = self.drag, None
            self.link.control("drag_end",slot=d["slot"],generation=d["gen"],drag=d["id"])

    def cancel_native_drag(self):
        if not self.drag:
            return
        # Cancel the existing KWin drag rather than accidentally dropping
        # into the source at a stale pointer position.
        self.outputs.send("key 1 1")
        self.outputs.send("key 1 0")
        self.outputs.release_buttons()
        self.outputs.release_touches()
        self.finish_native_drag()

    def native_drag_event(self, s, msg):
        d = self.drag
        if not d or msg.get("drag") != d["id"]:
            return
        kind = msg.get("kind")
        if kind in ("cancel", "start_failed"):
            if s.number == d["slot"] and s.generation == d["gen"]:
                self.cancel_native_drag()
            return
        if kind not in ("move", "drop") or not s.rect or not s.ready:
            return
        x,y = msg.get("x"),msg.get("y")
        if not (type(x) in (int,float) and type(y) in (int,float) and 0 <= x <= 1 and 0 <= y <= 1):
            return
        if d["touch"]:
            self.outputs.touch(d["slot"],s.rect,dict(kind="move",id=d["finger"],x=x,y=y))
            if kind == "drop":
                self.outputs.touch(d["slot"],s.rect,dict(kind="up",id=d["finger"]))
        else:
            self.outputs.input(s.rect,dict(kind="move",x=x,y=y))
            if kind == "drop":
                self.outputs.input(s.rect,dict(kind="up",button=272,x=x,y=y))
        if kind == "drop":
            log.info("native drag drop slot=%d drag=%d",s.number,d["id"])
            self.finish_native_drag()

    def command(self, msg):
        kind = msg["type"]
        if kind == "off":
            self.running = False
            return
        if kind == "pong" or self.locked:
            return
        s = self.slots.get(msg.get("slot"))
        if not s or msg.get("generation") != s.generation:
            return
        if kind == "drag":
            self.native_drag_event(s,msg)
            return
        if kind == "ready":
            # Surface recreation needs a fresh IDR even for a static window.
            if s.ready:
                self.stop_video(s)
            s.ready = True
            s.transport_retained = False
            if s.cursor_packet is not None:
                # A cursor received before the native surface was ready, or
                # retained across a reconnect, must not be lost forever.
                self.native_cursor_cache[s.number] = s.cursor_packet
                self.link.frame(s.cursor_packet)
            self.start_video(s)
        elif kind == "minimize" and s.number:
            s.minimize_pending = True
            self.drop(s, minimize=True, rapid_restore=True)
        elif kind == "focus":
            s.used = time.monotonic_ns()
            if s.overlay_uuid:
                self.desktop.focus_capture(s.overlay_uuid)
                return
            if self.focus_sync and s.number:
                # An Android callback caused by a host request acknowledges
                # that request, rather than trying to activate KWin again.
                ack = msg.get("ack")
                if ack is not None:
                    if isinstance(ack, int) and 0 < ack <= self.focus_sequence:
                        self.focus_acked = max(self.focus_acked, ack)
                        log.debug("Quest focus acknowledged slot=%d seq=%d", s.number, ack)
                    return
                if self.desktop.focus(s.uuid):
                    self.focus_announced = (s.number, s.generation)
                    log.debug("Quest activated slot=%d", s.number)
        elif kind == "resize" and s.number:
            w, h = msg["width"], msg["height"]
            if 0 < w <= 16384 and 0 < h <= 16384:
                dims = size(w, h)
                s.pending = () if dims == s.size else (time.monotonic() + .35, dims)
        elif kind == "key" and s.ready:
            # Do not send fresh keystrokes to an unrelated desktop app if
            # the KWin focus request was denied. Key releases still clear the
            # session key state when focus changes during a shortcut.
            if (msg.get("down") is False or self.focused == s.uuid
                    or s.overlay_uuid or self.dock_popup_active):
                dock = self.slots.get(0)
                self.outputs.key(msg, dock.rect if dock and dock.ready and dock.full_dock else None)
        elif kind == "keys_release":
            self.outputs.release_keys()
        elif kind == "side_buttons_release":
            self.outputs.release_side_buttons()
        elif kind == "mouse_side" and s.ready:
            if msg.get("down") is False or self.focused == s.uuid or self.dock_popup_active:
                self.outputs.mouse_side(msg)
        elif kind == "touch" and s.ready and s.rect:
            if s.regions is not None and msg.get("kind") == "down":
                u, v = msg.get("x"), msg.get("y")
                if not (type(u) in (int, float) and type(v) in (int, float)
                        and any(l <= u < r and t <= v < b for l,t,r,b in s.regions)):
                    return
            if msg.get("kind") == "down":
                s.used = time.monotonic_ns()
            self.outputs.touch(s.number, s.rect, msg)
        elif kind == "input" and s.rect:
            if s.regions is not None and msg["kind"] in ("down", "scroll"):
                # A press outside an open menu dismisses the Plasma grab.
                # Never click through an idle transparent area to the desktop.
                hit = any(l <= msg["x"] < r and t <= msg["y"] < b
                          for l, t, r, b in s.regions)
                if not hit and (len(s.regions) <= 1 or msg["kind"] == "scroll"):
                    return
            if msg["kind"] in ("down", "scroll"):
                s.used = time.monotonic_ns()
            self.outputs.input(s.rect, msg)

    def reconcile(self):
        state = self.desktop.snapshot()
        locked = state.get("locked") is True
        if locked:
            if not self.locked:
                self.locked = True
                self.cancel_native_drag()
                self.outputs.release_buttons()
                self.outputs.release_keys()
                self.outputs.release_touches()
                for s in self.slots.values():
                    self.stop_video(s)
                log.info("Manual desktop lock: paused Kuest input and capture")
            return
        if self.locked:
            self.locked = False
            log.info("Desktop unlocked: resuming Kuest")
        windows = {w["id"]: w for w in state["windows"]
                   if w["dock"] or not self.pids or w.get("pid") in self.pids}
        self.blocked.intersection_update(windows)
        now = time.monotonic()
        if not self.initial_checked and self.minimize_initial:
            self.initial_checked = True
            # Only windows in the initial snapshot; newly opened windows
            # and windows restored from the dock are streamed normally.
            for w in windows.values():
                if not w["dock"] and not w["minimized"]:
                    try:
                        self.desktop.minimize(w["id"])
                        self.blocked.add(w["id"])
                        self.restore_after[w["id"]] = (now + .8, True)
                    except (RuntimeError, TimeoutError):
                        log.warning("Could not minimize initial window %s",w["id"])
            # Re-read KWin state after minimization rather than allocating
            # against a stale snapshot of the already open windows.
            return
        for uuid, (deadline, rapid_restore) in list(self.restore_after.items()):
            if uuid not in windows or now >= deadline:
                del self.restore_after[uuid]
                # A minimize followed by an immediate restore can happen
                # between snapshots. The async stale-state guard must expire,
                # or the restored application would remain blocked forever.
                if rapid_restore:
                    self.blocked.discard(uuid)
        screens = {o["name"]: o for o in state["outputs"]}
        overlays = {w["output"]:w["id"] for w in state.get("capture_overlays",[])
                    if w.get("output","").startswith("Virtual-kuest-")}
        dock = self.slots.get(0)
        panels = [w for w in windows.values() if w["dock"]]
        self.dock_popup_active = bool(dock and any(
            p.get("active") and p["output"] == dock.name
            for p in state.get("popups", [])))
        if not dock and panels:
            self.add(panels[0])
            return
        if dock and (dock.uuid not in windows or windows[dock.uuid]["output"] != dock.name):
            # Changing Panel.screen recreates the shell surface too. Keep
            # both the leased output and the original physical destination.
            self.stop_video(dock)
            dock.rect = ()
            dock.full_dock = False
            dock.regions = None
            replacement = next((w for w in panels if w["output"] == dock.name), None)
            if replacement:
                dock.uuid = replacement["id"]
                dock.ready = False
                self.generations += 1
                dock.generation = self.generations
                dock.cursor_packet = None
                self.native_cursor_cache.pop(0, None)
                dock.announced = time.monotonic()
                dock.title = "KDE"
                self.link.control("slot_open", slot=0, generation=dock.generation, title=dock.title)
                log.info("reconnected Plasma dock generation=%d", dock.generation)
            elif panels and time.monotonic() - dock.announced > 2:
                self.desktop.reassign_panel(dock.owner, dock.name)
                dock.announced = time.monotonic()
        now = time.monotonic()
        for s in list(self.slots.values()):
            w = windows.get(s.uuid)
            if not s.number and (not w or w["output"] != s.name):
                continue
            if not w or (s.number and w["minimized"]):
                self.drop(s)
                continue
            if s.minimize_pending:
                self.drop(s, minimize=True, rapid_restore=True)
                continue
            if s.pending and now >= s.pending[0]:
                self.release(s)
                s.size, s.pending, s.rect = s.pending[1], (), ()
                self.place(s)
                return
            if w["output"] != s.name or s.name not in screens:
                s.rect = ()
                # Hotplug can briefly move even a long-established window.
                # Let KWin settle, then retry only this assignment.
                if not s.repair_after:
                    s.repair_after = now + .5
                elif now >= s.repair_after and s.name in screens:
                    log.warning("repairing slot=%d expected=%s got=%s", s.number, s.name, w["output"])
                    self.desktop.repair(s.uuid)
                    s.repair_after = now + 2
                continue
            s.repair_after = 0
            overlay = overlays.get(s.name,"")
            if overlay != s.overlay_uuid:
                self.stop_video(s)
                s.overlay_uuid=overlay
                log.info("Spectacle selection slot=%d active=%s",s.number,bool(overlay))
            if not s.number and self.dock_regions:
                r = screens[s.name]
                s.regions = ((0,0,1,1),) if overlay else visible_regions(r, w, state.get("popups", []))
                s.full_dock = True
            else:
                # Older APKs cannot hide the wallpaper, so use the panel when idle.
                popup = not s.number and any(p["output"] == s.name for p in state.get("popups", []))
                if popup != s.full_dock:
                    self.stop_video(s)
                    s.full_dock = popup
                r = screens[s.name] if popup or overlay else w
            s.rect = tuple(r[k] for k in ("x", "y", "width", "height"))
            if s.capture and s.capture.failed and now >= s.retry:
                log.warning("retrying capture slot=%d", s.number)
                self.stop_video(s)
            self.start_video(s)
            if not s.ready and not s.transport_retained and s.number and now - s.announced > 12:
                # Horizon's cap is shared. A launch can be refused by the OS.
                log.warning("no surface for slot=%d, returning window to KDE", s.number)
                self.drop(s, minimize=True)
        if 0 not in self.slots:
            return
        apps = [w for w in windows.values() if not w["dock"]]
        for w in apps:
            if w["minimized"]:
                self.blocked.discard(w["id"])
        # KWin lists older windows first. Allocate focused windows last on
        # initial connection so they cannot be evicted by background windows.
        for w in sorted(apps, key=lambda w: w["active"]):
            if (not w["minimized"] and w["id"] not in self.blocked
                    and w["id"] not in self.restore_after and not self.by_id(w["id"])):
                self.add(w)
                # Re-read after every hotplug. Do not act on stale geometry.
                return
        current = next((w["id"] for w in apps if w["active"]), None)
        active = self.by_id(current)
        if overlays:
            self.focused=current
            return
        if current != self.focused:
            self.focused = current
            if active:
                active.used = time.monotonic_ns()
            else:
                self.focus_announced = None
        if self.focus_sync and active and active.ready:
            identity = (active.number, active.generation)
            if self.focus_announced != identity:
                self.focus_announced = identity
                self.focus_sequence += 1
                self.link.control("focus", slot=active.number, generation=active.generation,
                                  seq=self.focus_sequence)
                log.debug("KWin requested Quest focus slot=%d seq=%d", active.number,
                          self.focus_sequence)

    def transport_suspend(self):
        """Pause video and release input without tearing down the leased outputs."""
        self.cancel_native_drag()
        self.native_cursor_cache.clear()
        self.outputs.release_buttons()
        self.outputs.release_keys()
        self.outputs.release_touches()
        streams = []
        for s in self.slots.values():
            if s.capture is not None:
                streams.append(s.capture)
            s.capture = None
            s.transport_retained = s.transport_retained or s.ready
            s.ready = False
        if streams:
            # Each capture owns its worker. Stop concurrently so a dozen
            # encoders cannot consume the client's entire handover deadline.
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=len(streams)) as pool:
                list(pool.map(lambda stream: stream.stop(), streams))

    def transport_resume(self, link):
        """Keep IDs and output placement; the client supplies fresh surface readiness."""
        self.link = link
        self.focus_announced = None
        now = time.monotonic()
        for s in self.slots.values():
            s.announced = now

    def transport_manifest(self):
        return [dict(slot=s.number, generation=s.generation, title=s.title,
                     width=s.size[0], height=s.size[1])
                for s in self.slots.values()]

    def close(self):
        self.running = False
        for s in reversed(list(self.slots.values())):
            try:
                self.release(s)
            except Exception:
                log.exception("Could not release slot %d", s.number)
        self.slots.clear()
        self.reuse_after.clear()
        self.restore_after.clear()
