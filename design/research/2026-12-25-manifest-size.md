---
type: research
status: tested
date: 2026-12-25
tags: [quest, horizon-os, window-sizing]
evidence: [confirmed, tested, unknown]
---
# Manifest minimums on Quest 3

**CONFIRMED** Meta documents a 320 × 500 to 1600 × 960 dp resize range. An Activity can raise the lower bound with minWidth and minHeight. [Meta window sizes](https://developers.meta.com/vr/documentation/android-apps/features-overview/) · [Android layout attributes](https://developer.android.com/guide/topics/manifest/layout-element)

**TESTED** On Quest 3 build 53145330037100520, both activities requested 800 × 540 dp at launch. Baran dragged the corners. The [probe](experiments/2026-12-25-manifest-size/Panel.java) used full-size content. Parent task bounds in pixels divided by 1.25 matched the reported dp sizes after rounding. [Manifest](experiments/2026-12-25-manifest-size/AndroidManifest.xml) · [Launch](experiments/2026-12-25-manifest-size/launch.log) · [Drag samples](experiments/2026-12-25-manifest-size/drag.log) · [Final bounds](experiments/2026-12-25-manifest-size/final.log) · [Headset crop](experiments/2026-12-25-manifest-size/large.png)

| Activity (dp) | Declared minimum | Launch | Smallest observed | Largest observed |
| --- | --- | --- | --- | --- |
| A | 480 × 500 | 800 × 540 | 505 × 500 | 1600 × 960 |
| B | 1120 × 720 | 1120 × 720 | 1120 × 720 | 1600 × 960 |

**TESTED** B returned to its declared minimum after reaching maximum size. Its outer task measured 1400 × 900 px. [Final bounds](experiments/2026-12-25-manifest-size/final.log)

**UNKNOWN** Why A stopped at 505 dp wide. The [samples](experiments/2026-12-25-manifest-size/drag.log) do not establish a universal width floor.

**UNKNOWN** No runtime per-instance min/max setter was identified in [Meta panel sizing](https://developers.meta.com/horizon/essentials/horizon-os-panel-sizing/) or [AOSP features](https://developers.meta.com/vr/documentation/android-apps/features-overview/). See the [runtime sizing experiment](2026-12-25-panel-size.md).

## Reproduce

Run the [build script](experiments/2026-12-25-manifest-size/build.sh) from the repository root with JAVA_HOME pointing to JDK 21. Launch with `adb shell am start -n dev.kuest.minsizetest/.Panel`. Drag both panels to each extreme while recording `adb logcat -s KuestMinTest:I` and sampling `adb shell dumpsys activity activities`. Remove with `adb uninstall dev.kuest.minsizetest`.
