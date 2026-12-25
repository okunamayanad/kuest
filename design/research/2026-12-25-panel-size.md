---
type: research
status: tested
date: 2026-12-25
tags: [quest, horizon-os, window-sizing]
evidence: [tested, reported, unknown]
---
# Quest 3 per-window sizing

## Findings

- **TESTED** On Quest 3 build 53145330037100520, two instances of the [same activity](experiments/2026-12-25-panel-size/AndroidManifest.xml) opened in 1600 × 1000 px tasks at density 1.25. B requested 1100 × 700 px via ActivityOptions.setLaunchBounds. [Probe](experiments/2026-12-25-panel-size/Panel.java) · [Measurements](experiments/2026-12-25-panel-size/results.log)
- **TESTED** Window.setLayout changed the content to 900 × 600 for A and 1500 × 960 for B. Both outer tasks stayed 1600 × 1000. The on-screen “Panel” value is the activity’s WindowMetrics. Check the parent task separately in dumpsys. [Headset crop](experiments/2026-12-25-panel-size/panel-a.png) · [Task bounds](experiments/2026-12-25-panel-size/results.log)
- **REPORTED** Baran observed transparent margins around the smaller content inside the original large panels during this run (headset feedback, 2026-12-25).
- **TESTED** Forcing B to 720 × 450 with adb changed the child task despite its decor minimum of 1000 × 640. Its parent remained 1600 × 1000. The child was restored. [Log](experiments/2026-12-25-panel-size/results.log)
- **UNKNOWN** Whether Horizon supports per-instance limits on corner dragging through another API. The [probe](experiments/2026-12-25-panel-size/Panel.java) requests a fixed content size, and the [shell resize](experiments/2026-12-25-panel-size/results.log) targets a child task.

## Reproduce

From the repository root with JDK 21 and the Quest probe SDK path configured, run the [build script](experiments/2026-12-25-panel-size/build.sh), then launch the test.

```sh
bash design/research/experiments/2026-12-25-panel-size/build.sh
adb shell am start -n dev.kuest.sizetest/.Panel
sleep 6
adb logcat -d -s SizeTest:I
adb shell dumpsys activity activities | grep -B6 'topResumedActivity=.*sizetest'
adb uninstall dev.kuest.sizetest
```
