---
type: research
status: observed
date: 2026-12-22
tags: [quest, android, plasma, popup]
evidence: [reported, confirmed, unknown]
---

# Quest 3 dock popup boundaries

- **REPORTED** — In the headset trial of the [standalone probe](../../app/popup/README.md) at commit `59c8332`, Baran saw all rows inside the panel, just the bottom row when two rows extended above it, and no rows when the whole popup was outside. The visible rows appeared flat within the app.
- **CONFIRMED** — The [probe code](../../app/popup/src/main/java/dev/kuest/popup/PopupActivity.java) disables Android popup clipping in both overflow modes. The popup belongs to the same Activity.
- **CONFIRMED** — Meta documents [separate panels and spatial windows](https://developers.meta.com/vr/documentation/android-apps/features-overview/). A single Activity can own several spatial windows. [Spatial capacity still applies](https://developers.meta.com/vr/documentation/android-apps/meta-vr-layout-priority/). The example defines Popup as an app-owned priority.
- **UNKNOWN** — The trial cannot distinguish Android window clipping from Horizon composition. The [observed behavior](../../app/popup/README.md) gives no evidence that an unmodified Home panel can display or receive input beyond its bounds.

## Transparency follow-up

- **REPORTED** — Baran saw transparency in the [standalone probe](../../app/popup/README.md) on Quest 3 with build 0.2 (`8021bad`).
- **CONFIRMED** — The [integrated dock](../../app/app/src/main/java/dev/kuest/DockView.java) uses a clipped TextureView inside the translucent Activity. The [host tests](../../host/tests/test_kuest_host.py) cover floating panel margins, popup geometry and output-relative input.
- **UNKNOWN** — The [probe's input test](../../app/popup/README.md) has no reported result for clicks reaching another Horizon window through the clear area. Transparency alone does not establish input routing.
