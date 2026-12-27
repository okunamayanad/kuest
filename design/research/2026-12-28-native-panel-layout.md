---
type: research
status: documented
date: "2026-12-28"
tags: [horizon-os, quest, window-management, layout]
evidence: [confirmed, tested, unknown]
---
# Native panel launch size and placement

## Decision
Baran requested naturally sized new panels slightly above/behind the dock, with configurable offsets where supported. Existing native panel placements should survive reconnect if possible. Kuest remains strictly a bridge; no own compositor, simulated room pose, or alternative 3D scene.

## Findings
- **CONFIRMED:** Ordinary Activity panels are OS-positioned, with static initial and minimum dimensions in the manifest. Additional activities launched in adjacent/multiple tasks retain independent native panel semantics. [Panel sizing](https://developers.meta.com/vr/essentials/horizon-os-panel-sizing/) and [AOSP features](https://developers.meta.com/vr/documentation/android-apps/features-overview/).
- **CONFIRMED:** Meta VR Layout SDK supports parent-relative anchors, exact planar dp offsets, semantic depth tiers and dynamic size, but applies to app-owned child windows in Compose or React Native, not independent Activity panels currently used by Kuest. Horizon resolves actual placement. [SDK overview](https://developers.meta.com/vr/documentation/android-apps/meta-vr-layout-sdk/), [anchors](https://developers.meta.com/vr/documentation/android-apps/meta-vr-layout-anchors/). Meta [multi-window testing docs](https://developers.meta.com/vr/documentation/android-apps/spatial-sim-multi-window/) distinguish child layout (shared 1600 × 960 dp footprint) from top-level panels. This is not a drop-in positioning API for independent tasks.
- **CONFIRMED:** Standard Android [ActivityOptions.setLaunchBounds](https://developer.android.com/reference/android/app/ActivityOptions#setLaunchBounds(android.graphics.Rect)) accepts a 2D pixel rectangle, conditioned on display freeform/PiP support; it is not an XR pose API.
- **TESTED (read-only device metadata):** Connected Quest returned SDK 34, reported `android.software.picture_in_picture` and `android.software.activities_on_secondary_displays`, but did not report `android.software.freeform_window_management`. No focus, placement or resizing commands issued.
- **UNKNOWN:** Whether installed Horizon honors native Activity bounds requests. No documented public API found for independent activity panels world position, dock-relative depth, or querying/restoring user-positioned transforms. Retain native panel instances rather than recreate their world pose during brief network interruptions.

## Implementation and verification
Host includes initial stream dimensions on slot_open. Android requests launch bounds only when freeform support is advertised or a developer explicitly enables `test_launch_bounds` and PiP is advertised. Invalid/missing dimensions fall back to existing manifest defaults, and rejected bounds fall back to standard launch. This is only a sizing diagnostic, not 3D positioning. Existing activity tasks are never repositioned. Normal Quest launch is unchanged until actual support is validated.

Lead-only live test:
1. Use new APK and host; first use normal launcher, open a portrait KDE demo window, then a wide window. Confirm current default native behavior remains.
2. Launch dock with `--ez test_launch_bounds true` using normal host/port extras, after intentionally ending previous test session. Watch Kuest requested width/height logs; compare actual native panel dimensions and initial Activity root size to source dimensions. Log alone is not proof. Check resizing, closing/reopening, multiple panels, system UI and other apps.
3. If native bounds ignored, retain opt-in and manifest fallback. If honored, verify no unintended native panel repositioning; enable by default only with separate confirmed device evidence.
4. Transport should preserve existing task instances on resumable sessions. True restart/close and reopen restores remain OS-controlled; do not claim saved world positions.

