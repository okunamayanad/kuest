---
type: research
status: tested
date: "2026-12-28"
tags: [quest, kwin, stability, transport, focus, audio, performance]
evidence: [tested, confirmed, unknown]
---
# Overnight Kuest hardware verification

**Scope:** Kuest only, independent worktree; KWin and the user's other project
checkouts remained untouched. Physical Quest 3, Android SDK 34, USB connected;
the headset stayed on its stand, charging. Tests used dedicated KWrite
documents and seven disposable, silent mpv test-pattern windows.

## Stability and capture

- **TESTED:** [Launcher regression](../../host/tests/test_launcher.py) starts a
  synthetic long-lived ADB child and proves the launcher flock becomes
  available after TERM while the child is still alive. Real USB Kuest sessions
  were repeatedly stopped/restarted without restarting the ADB daemon.
- **TESTED:** ADB removal of one *test* native root task (not a physical X
  press) caused the corresponding KWin window to minimize and move back
  onto the physical connector. Five ordinary PC minimize/restore cycles
  completed, with new generations and decoded first frames each time.
  Twenty 170-ms toggle events originally produced nine release/reallocate
  cycles spread across four slot IDs. After [coalescing the closed window
  and expiring the native-minimize guard](../../host/kuest_host.py), twenty
  toggles under eight-panel load produced three releases, reusing slot 7,
  with final native panel and video recovered, no crash.
- **TESTED:** Initial integrated startup logged `AVC input queue full` on slot 0.
  A later startup detected an old first IDR before input; startup can itself
  exceed the 120-ms steady-state limit. [Ordered queue](../../app/app/src/main/java/dev/kuest/AvcQueue.java)
  and [decoder pump](../../app/app/src/main/java/dev/kuest/StreamActivity.java)
  drain first, retry without blocking or dropping an isolated AVC reference,
  bound pending work to eight AUs / 4 MiB, and ask for a new IDR on persistent
  backlog; initial decoder startup can submit its first keyframe. Two-panel
  and eight-panel repeat runs decoded correctly, with no queue-full/backlog
  reset reported in the final sampled stress period.
- **TESTED:** Seven animated 60-fps mpv inputs plus dock, USB and final APK.
  Dock source 2.9 fps idle and 12.2 fps through an interactive 5-s interval;
  Quest dock decoded corresponding source rate, 10.4 fps in its overlapping
  interval. Peak dock main-thread pump ~13 ms, zero decoder retries/resets
  in the reported interval; host send max 0.4 ms. App streams ~14.6-58.4 fps
  depending on capture stream; host and client rates closely matched.
  No NVENC fallback or capture exception during final sample. The source is
  damage-driven; this is not a measurement of 3D cursor input-to-photon
  latency. The user's original prolonged dock-only lag was not reproduced
  exactly and the cause remains **UNKNOWN**. [Opt-in counters](../../host/kuest_host.py)
  and [known prior capture-pool investigations](2026-11-18-capture-fps.md).

## Native focus and keyboard UI

- **TESTED:** PC activation of two existing stacked KWrite panels moved
  native Quest focus to their existing Android task IDs; real
  `onWindowFocusChanged` acknowledgements seq 1 and 2 were observed.
  ADB removal of the active test task caused focus on the peer native task
  (ack=0), and the PC subsequently showed the peer as its actual active
  KWin window. Thirty rapid PC focus changes during a separate eight-panel
  test generated actual foreground requests. [Focus implementation](../../app/app/src/main/java/dev/kuest/StreamActivity.java)
  and [protocol](../../docs/protocol.md#native-focus).
- **TESTED:** Native KRunner hosted on Virtual-kuest-0 when the fake cursor
  was deliberately positioned on that output before Alt+Space. KWin described
  a top-centered real runner popup, 563x38 logical pixels, with no new
  independent native task. The [Quest-origin keyboard route](../../host/outputs.py)
  now directs that exact chord to dock before dispatching it. This only
  steers Quest-forwarded shortcuts; no PC-global shortcut or setting changed.
- **TESTED:** Native stock Alt+Tab thumbnail-grid rendered centered in the
  raw dock capture when invoked under the same conditions. The KWin business
  window enumeration did not expose its internal geometry; current popup
  region masking does **not** yet reliably reveal that interface. No custom
  task switcher was built. [Popup research](2026-12-28-native-dock-shortcuts.md).
- **UNKNOWN:** Actual physical Quest keyboard dispatch of Alt+Tab / native X
  button remains to be checked with the user awake; Android's Shell may
  consume Alt+Tab before it reaches the Activity.

## Actual network transport, audio and layout

- **TESTED:** Ordinary USB launcher advertised private LAN pinned TLS
  endpoint on TCP 19003, leaving 19001 and USB audio 19002 loopback only.
  Pairing existed in Quest app-private storage; no credentials logged.
  [Unit tests](../../host/tests/test_transport.py) reject wrong tokens,
  plaintext and untrusted certificates, and exercise eight concurrent TLS
  producers and duplex control.
- **TESTED:** [Hardware handover driver](../../host/tests/live_handover_driver.py)
  removed only test ADB reverse control mapping and sent SIGUSR1 to its own
  USB socket (physical USB remained connected). Real Quest connected over
  authenticated LAN TLS. Dock and two KWrite tasks (15032, 15034, 15036) and
  slot generations 2/3/4 were identical throughout. All three streams
  decoded fresh frames about 0.67 s after Wi-Fi welcome. Reinstating reverse
  mapping automatically returned to USB and fresh video about 0.57 s after
  USB welcome, with no new native tasks. No physical cable unplug/replug was
  performed; that remains **UNKNOWN**. [Transport protocol](../../docs/protocol.md#usb--wi-fi-handover).
- **TESTED:** USB session created selectable Kuest Headset sink and did not
  change PC default sink/source. A silent synthetic PCM playback reached
  Quest `first PC audio PCM frame; playback active`. Sink removed on
  teardown / Wi-Fi, reappeared after USB return. No microphone permission
  requested or granted, no room sound recorded. Isolated private PipeWire
  integration exercised synthetic PCM in both directions; actual Quest mic
  requires later user permission and verification. [Audio test](../../host/tests/test_audio_pipewire.py).
- **TESTED:** Diagnostic `setLaunchBounds` requested 640x508 pixels for two
  existing PC windows; Horizon returned actual native app bounds 1600x1000
  for both, so the headset ignored the hint. Default remains disabled.
  Existing panel task identity preserved on resumable transport switch;
  new 3D dock-relative pose and full fresh-session placement remain
  **UNKNOWN**. [Layout research](2026-12-28-native-panel-layout.md).

## Evidence and checks

**TESTED:** 53/53 host tests (including isolated synthetic audio),
[KWin exchange harness](../../kwin/test/kuest.test.js),
[ordered AVC queue tests](../../app/tests/run.sh), native helper build,
launcher shell syntax and offline debug APK build.

Original stereoscopic Quest screenshots and logs are local to Okunadt in
`~/.cache/kuest-overnight/`: `quest-focus-b.png`,
`quest-minimize-restore.png`, `quest-real-wifi.png`,
`quest-real-usb-return.png`, `quest-launch-bounds.png`,
`quest-final-eight-streams.png`, `final-tests.log`,
`final-stress-host.log`, `final-stress-quest.log`.
Raw full-output popup recordings containing the desktop behind the dock
were discarded rather than retained as proof. There is no pushed PR.
