---
type: experiment
date: 2026-11-13
tags: [quest, horizon-os, input, window-management]
---
# What the user saw in the headset during the probe run (2026-11-13)

The adb logs can't show these, so they're recorded by hand.

- A **Settings** window was open the whole time. It counts toward the 12-window limit.
- The **"Quest Probe isn't responding"** (ANR) dialog appeared during the automated run.
- The user hovered over a panel with a **Bluetooth mouse** and with a **hand-tracking ray**, and saw **different sources** for the two.
  - Logcat (before it was cleared) had 13 mouse hover events: `SOURCE_MOUSE`, tool type 3 (`TOOL_TYPE_MOUSE`), device "MX Master 4 Mouse", buttonState 0.
  - The hand-ray events were cleared from logcat before they could be read. **To capture in the interactive input test.**
- Horizon showed its **"12 windows is the maximum"** notification when the probe hit the limit. That was probably at about 10 probe panels: 12 − Settings − the probe's Control window.
