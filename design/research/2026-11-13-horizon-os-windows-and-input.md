---
type: research
date: 2026-11-13
tags: [horizon-os, quest, window-management, input]
evidence: [confirmed, reported, tested, unknown]
---
# Horizon OS: windows, input and video decode (Quest 3)

**Date:** 2026-11-13. Tags: CONFIRMED (official), REPORTED (news/community), TESTED (by us), UNKNOWN.

## Window limit
- **CONFIRMED:** Meta announced **up to 12 simultaneous windows in stable v81** (2025-10-28). The limit is system-wide and **shared across all apps**. [Meta v81](https://www.meta.com/blog/horizon-os-v81-update-mixed-reality-link-store-discoverability/)
- **CONFIRMED (conflicting):** Meta's help page still says 6 (3 attached + 3 detached). [Help](https://www.meta.com/help/quest/542427545314119/)
- **REPORTED:** UploadVR still got 6 on two v81 headsets, so the rollout may be staged. [UploadVR](https://www.uploadvr.com/quest-v81-new-immersive-home-window-anchoring-quickplay/)
- **CONFIRMED:** The latest stable is 2.10 (week of 2026-11-09). The 2.9 window-management overhaul went stable 2026-10-19. [Release notes](https://www.meta.com/help/quest/172903867975450/)
- **TESTED (by the user):** Opening browser windows: at 12, Horizon showed a "12 is the maximum" notification and **did not open the new window.** It did **not** close an existing window.

## Multiple panels from one Android app
- **CONFIRMED:** Officially supported ("Multi-panel activities"). Start the extra Activity with `FLAG_ACTIVITY_LAUNCH_ADJACENT | FLAG_ACTIVITY_NEW_TASK | FLAG_ACTIVITY_MULTIPLE_TASK`. No SDK needed. [Features overview](https://latest.developers.meta.com/horizon/documentation/android-apps/features-overview/)
- **CONFIRMED:** The **Meta VR Layout SDK** adds spatial windows around a normal Android app (Compose / React Native; fallback behaviour before v207). [Layout SDK](https://developers.meta.com/vr/llmstxt/documentation/android-apps/meta-vr-layout-sdk.md)
  - React Native reserves 2 window slots; Compose gets its capacity from the platform. [Priority](https://developers.meta.com/vr/llmstxt/documentation/android-apps/meta-vr-layout-priority.md)
- **UNKNOWN:** A per-app limit for plain Activity panels, and whether one app can use all 12 slots.

## Placement and size
- **CONFIRMED:** **Horizon decides placement;** users move and resize panels. The initial size comes from the manifest `<layout android:defaultWidth/defaultHeight/minWidth/minHeight>`. [Panel sizing](https://developers.meta.com/vr/essentials/horizon-os-panel-sizing/), [create app](https://developers.meta.com/vr/llmstxt/documentation/android-apps/create-app.md)
- **CONFIRMED:** Layout SDK windows support **anchors relative to the parent** (offsets in dp, bounded depth). Horizon still chooses the final placement. [Anchors](https://developers.meta.com/vr/llmstxt/documentation/android-apps/meta-vr-layout-anchors.md)
- **CONFIRMED:** v81 added user pinning. 2.9 replaced it with snapping windows to surfaces.
- **REPORTED:** Anchored windows survive leaving immersive apps and reboots. [UploadVR](https://www.uploadvr.com/quest-v81-new-immersive-home-window-anchoring-quickplay/)
- **UNKNOWN:** Any API that reads or writes a panel's room position, or saves and restores a layout.

## Resize
- **CONFIRMED:** Meta expects responsive layouts that reflow on resize. **Resize ≠ rescale:** rescaling enlarges a window without changing its pixel size. [Create app](https://developers.meta.com/vr/llmstxt/documentation/android-apps/create-app.md)
- **UNKNOWN:** The exact callback behaviour: whether a resize always produces a new surface size, and in what order callbacks arrive.
- **REPORTED:** 2.10 PTC made resizing smoother. [UploadVR](https://www.uploadvr.com/quests-latest-ptc-brings-streamlined-interface-theater-environment/)

## Input in panels
- **CONFIRMED:** Controller rays and hand pinch work on Android panels. Hover states are required. [Design requirements](https://trunkstable.developers.meta.com/horizon/documentation/android-apps/design-requirements/)
- **CONFIRMED:** "Look and Pinch" sends standard touch events.
- **UNKNOWN:** The exact MotionEvent mapping (touch vs. mouse source, hover, scroll, secondary button) for each input method.

## Bluetooth mouse and keyboard
- **CONFIRMED:** Bluetooth mice are supported. The cursor acts like a desktop pointer over panels and moves through invisible extensions of the panel surfaces across empty space. **Holding a panel handle and scrolling moves the panel's depth.** Bluetooth keyboards are supported and hide the virtual keyboard. [Peripherals](https://latest.developers.meta.com/horizon/design/interactions-input-peripherals/)
- **REPORTED:** Mouse support first appeared in v25 (2021). [UploadVR](https://www.uploadvr.com/oculus-quest-bluetooth-mouse/)
- **REPORTED:** In Moonlight on Quest 3, the keyboard works, but the mouse is slow in games and **side buttons also trigger the Quest UI.** [moonlight-android #1426](https://github.com/moonlight-stream/moonlight-android/issues/1426)
- **UNKNOWN:** Whether `SOURCE_MOUSE`, hover, wheel and all buttons are guaranteed; whether pointer capture works; cursor-shape control; OS-reserved shortcuts.

## Video decode
| | |
|---|---|
| H.264 / HEVC / VP9 / AV1 | **CONFIRMED**, hardware decoded; AV1 on Quest 3+. [Media](https://developers.meta.com/vr/llmstxt/documentation/android-apps/media-requirements.md), [Browser](https://developers.meta.com/vr/documentation/web/browser-video/) |
| 4:4:4 | **UNKNOWN** |
| Max decoders at once | **UNKNOWN.** `getMaxSupportedInstances()` is only a hint. [Android](https://developer.android.com/reference/android/media/MediaCodecInfo.CodecCapabilities) |
| Virtual Desktop | **REPORTED:** 3 monitors, up to 1440p each. [UploadVR](https://www.uploadvr.com/virtual-desktop-multiple-monitors-update/) |

## Related products
- **CONFIRMED:** Meta's Virtual Display (formerly Remote Desktop, renamed in 2.7) supports Windows and Mac with up to 3 screens.
- **REPORTED (vendor claim):** **Ethereal Planes** streams each PC/Mac window as its own movable Quest panel. It's unknown whether those are Horizon system panels. [Ethereal](https://ethereal.glass/features/per-window-streaming)
