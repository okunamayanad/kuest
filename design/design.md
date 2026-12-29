---
type: design
updated: 2026-12-28
---
# kuest design

**Last updated:** 2026-12-28

## What kuest is
Each Linux app window shows up as **its own native Meta Quest 3 window**.

- The PC streams each window as video.
- The Quest's own window manager (Horizon OS) handles placement, grabbing, resizing, hands, controllers and the 3D cursor.
- **The rule behind every decision:** don't build what professionals already build better.
  - Meta does the 3D window management.
  - KDE does the compositing.
  - **We only build the bridge between them.**

---

## ✅ Decided

### Platform
- **PC:** KDE Plasma **6.8+** on Wayland. **KWin is the only compositor.** We do not write our own.
  - Depending on KDE and its private APIs is fine.
  - Supporting other desktops is not a goal.
- **Headset:** Meta Quest 3, as a native Android app on Horizon OS.
- **Packaging:** a normal package, **not a Flatpak.** Plasma 6.8+ blocks sandboxed apps from the capture and input APIs we need.

### Why KWin (and not our own compositor)
- **Only one compositor runs**, so apps can't open on "the other" compositor. This is a common problem with single-instance apps: Firefox, Chrome and Electron apps, GNOME/KDE apps and terminal servers.
- **Headset on/off without relaunching apps.** Windows move between the monitors and the Quest.

### Windows
- **Headset on:** minimize the applications that were already open; start
  with the dock only. Restoring one from the dock or creating a new app
  window opens it in the Quest. New dialogs and browser windows are
  streamed normally. A scoped diagnostic (--pid) leaves unrelated
  existing windows unchanged.
- **Headset off:** windows go back to the physical monitors.
- **Window limit:** Horizon allows 12 windows **in total, shared by every app.** At the limit it **refuses** new windows and shows a notification; it doesn't close old ones (we tested this ourselves, see [research](research/2026-11-13-horizon-os-windows-and-input.md)).
  - **1 window is the kuest dock.** That leaves up to **11 app windows.**
  - When a new window needs a slot and none is free, **the window used longest ago is minimized to the dock.**
  - The dock is for launching apps, settings and minimized windows.
- **Closing:**
  - **Horizon's native X on a Quest window = minimize to the dock.** The app keeps running.
  - **The app's own close button** (inside the streamed window) closes it normally, just like on a desktop.
- **No workspaces** for now.

### PC-side window layout
- **One KWin virtual output per Quest window**, sized to that window. The window fills its output. ([idea](ideas/per-window-virtual-output.md), [live test](research/2026-11-13-kwin-virtual-output-performance-live.md))
  - **Why:** menus stay inside the window, each window gets its own scale, and input can't hit the wrong window.
  - **Cost:** small. In the live test it added ~5 points of KWin CPU and ~3 W over one shared output.
- **Create and remove outputs rarely**, only when a window is opened, closed or resized on the Quest. Each change rebuilds KWin's whole layout (~15 ms).
- **Place virtual outputs far from the real monitors, with a gap.** KWin keeps the gap.
  - **Tested:** next to the monitor, the mouse wanders onto them. With a gap, it can't, including when dragging windows ([test](research/2026-11-13-cursor-gap-test.md)).
- **Our KWin script keeps kuest windows on their own outputs** and keeps other windows off them.
  - **Snap-back:** if any window lands on the wrong output (e.g. through a "move to next screen" shortcut), the script moves it back. No separate testing is needed beyond the script's own tests.
- **Removing an output works like unplugging a monitor:** the windows go to the remaining monitors.
  - KWin sends them to the **nearest** output, which could be another virtual output. So **the script moves a window to its destination itself** (the real monitor, or minimized) **before** removing its output, rather than relying on KWin.
- **Clean up after ourselves:** every new output leaves entries behind, and kuest must remove them when the outputs go away:
  - a Plasma desktop containment in `plasma-org.kde.plasma.desktop-appletsrc`
  - an entry in `kwinoutputconfig.json`
  - tiling entries in `kwinrc`

### Capture
- Spectacle region editors stay on their original outputs. Temporarily capture the existing virtual output; restore the app stream after completion/cancel. Physical editor is ignored and result windows stay ordinary.
- For app windows we use **KWin's per-window capture directly** (`zkde_screencast_unstable_v1.stream_window`), **not** the screen-share portal. That means **no "pick a window" popup.**
- Popup menus are included in their window's capture. Dialogs are separate windows.

The dock uses the existing Plasma task manager panel at the bottom of one
transparent Quest window. Its launcher, previews and tooltips appear above it
in the same window. Opening them keeps the dock's scale and position fixed.
KDE owns the controls and the minimize and restore behavior.

### Input
- Input from the Quest goes into KWin, through **EIS** or **fake-input**.
- The Quest's **3D cursor for Bluetooth mice** is a key feature. Meta handles the cursor, and we forward mouse events into the window.
- Forward both direct finger contact and hand-ray pinch as native touch,
  independently of the synthetic button mask; mouse is still mouse.
- Forward mouse-specific Back/Forward key events as side buttons, without
  intercepting Android system Back from other input devices.
- Use Horizon native global drag-and-drop and its drag shadow for actual
  KWin drags; preserve the host's original drag payload and ownership.
  [Research](research/2026-12-29-native-cursor-touch-and-side-buttons.md).

### Focus and native shortcuts (decided 2026-12-28)
- Synchronize actual KDE and Horizon native window focus, not hover. A
  native focus event and the existing PC application selection refer to the
  same window slot; selecting a stacked panel from KDE should foreground
  the native task when supported. Do not launch a duplicate task.
- Use KDE's real KRunner (top) and native Alt+Tab UI (center), within the
  existing dock panel. Do not implement their own UI. Quest-origin Alt+Space
  can target the dock output; detecting the native TabBox region remains
  unresolved. See [overnight validation](research/2026-12-28-overnight-validation.md).

### Native panel placement (decided 2026-12-28)
- Prefer a configurable opening position slightly above and behind the dock
  and window-proportional initial native size, where Horizon permits it.
  Keep existing native tasks and positions through transport switches.
- Horizon OS still owns the 3D window arrangement. Real launch-bounds test
  was ignored; no supported independent-task relative 3D positioning
  API confirmed. Do not simulate another room or compositor.
  See [layout research](research/2026-12-28-native-panel-layout.md).

### Audio
- **Quest headset output and microphone are separate selectable PC audio
  devices.** PC audio routes to the virtual Kuest output; Quest microphone
  reaches the PC virtual Kuest input. The OS owns default-device selection
  and fallback; Kuest does not assign or change defaults.
- Microphone capture requires the normal Android permission. Denying it
  does not prevent PC audio playback. Audio endpoints are session-scoped
  and removed when the logical session ends. Audio uses a separate authenticated
  USB or certificate-pinned TLS Wi-Fi channel; virtual audio devices remain
  present through transport handover, without changing OS defaults.
  ([USB research](research/2026-12-28-usb-audio.md), [Wi-Fi validation](research/2026-12-28-wifi-audio.md))

### Connection (decided 2026-12-28)
- USB is preferred. Pair PC and Quest automatically over the existing physical
  USB / ADB reverse session; use the resulting paired identity for encrypted
  authenticated Wi-Fi without repeated pairing.
- Preserve the logical session and existing native panels through a bounded
  transport handover; restore USB automatically when the cable returns.
- Dock shows the active connection type.
- First-time wireless-only pairing and discovery are lower priority; an
  explicit address must be possible so a later Tailscale endpoint can use the
  same transport without requiring a Tailscale app dependency.
- See [transport protocol](../docs/protocol.md#usb--wi-fi-handover) for
  implementation details. Actual cable-unplug/replug behavior requires Quest
  validation; this design does not imply that persistent 3D placement APIs exist.

### Agent workflow (top priority)
**Rule: agents and reviewers must be able to *see* the change working, in real use. Normal tests are not enough.**

- **Agents can see their work visually.**
  - **Quest connected (adb):** they use the real headset.
  - **No Quest connected:** if the change affects anything the headset shows or does (the Quest app, the capture → encode → network → decode path, or input from the Quest), the agent **stops and tells the user** that no Quest is connected. It continues only if the user says so.
  - PC-only changes (e.g. the KWin script or output cleanup) can be shown on the PC desktop without a Quest.
- **No desktop client.** We don't build a PC stand-in for the Quest app. The user keeps the Quest ready instead (decided 2026-11-19, [idea](ideas/desktop-client.md)).
- **Before merging, an agent tests every PR on a real Quest** and attaches proof (screenshots and video of real apps doing real work).
- **No merge without a Quest test and proof.**

---

## ❓ Open questions
- **Can stock KWin sustain 11 × 60 fps on the live desktop?** The [first stress test](research/2026-11-13-zero-copy-kwin-nvenc.md) measured about 29 fps in one run. A [follow-up](research/2026-11-18-capture-fps.md) delivered 59.9 fps on all 11 decoded streams in an isolated KWin session, using faster virtual outputs and a larger capture buffer pool. Live DRM and Quest validation are open. The [frame-rate budget](ideas/frame-rate-budget.md) remains a proposal.
- **EIS or fake-input** for input? Pick whichever doesn't show a permission prompt.

## 🥽 Quest facts (tested 2026-11-13)
- **Window limit:** one app can open panels until the **shared** 12-window limit, which counts other apps' windows too ([probe](research/2026-11-13-quest3-platform-probe.md)).
- **Decoders:** 11–12 simultaneous 1280×800 60 fps streams. **AV1 has the most headroom** (12 at ~62 fps); H.264 and HEVC are about 11.
- **4:4:4 video:** no frames decoded for H.264 or HEVC 4:4:4. Sharp text needs another approach (see [sharp-text](ideas/sharp-text.md)).
- **Mouse:** arrives as a real mouse (`SOURCE_MOUSE`), with hover, left/right/middle click, vertical and horizontal scroll, and back/forward. **Back/forward arrive twice** (button state and key event). Logitech's extra buttons don't come through ([input test](research/2026-11-13-quest3-input-test.md)).

## 🧪 Facts we still need to test on a real Quest
- **Hand-tracking and controller** event sources (the user saw a different source than the mouse, but the events weren't captured).
- Whether the **cursor changes shape** (`PointerIcon`).
- **Pointer capture** and **Bluetooth keyboard**.
- Whether the full 3D view can be captured over adb for agent proofs (`adb exec-out screencap` worked for the probe's screenshots; the 3D view itself is untested).

## Proposed, not yet confirmed
See [`ideas/`](ideas/). Main one: [tech stack](ideas/tech-stack.md).
