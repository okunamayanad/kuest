# Kuest Quest Probe

A small Android probe for Quest 3/Horizon OS multi-panel limits, input mapping, and MediaCodec limits. It is intentionally a normal resizable Android app: each `PanelActivity` can become a Horizon panel.

## Build

The project uses the Gradle wrapper. The tested toolchain is:

- SDK: `/home/baran/Android/Sdk` (platform android-35, build-tools 35.0.0; Gradle may install build-tools 34 as needed)
- JDK: `/home/baran/.local/jdk21`

```sh
cd /home/baran/.t3/projects/kuest/probe/quest-probe
export JAVA_HOME=$HOME/.local/jdk21
./gradlew assembleDebug
```

APK: `app/build/outputs/apk/debug/app-debug.apk`

Install manually if desired:

```sh
$HOME/Android/Sdk/platform-tools/adb install -r app/build/outputs/apk/debug/app-debug.apk
```

## Test videos

Requires ffmpeg. The script prefers NVENC when present and falls back to software encoders:

```sh
tools/make-test-videos.sh
tools/push-test-videos.sh
```

The generated files are 10 seconds, 1280x800, 60 fps, approximately 15 Mbit/s. The 4:4:4 files are useful negative/compatibility tests; failure to configure or decode is logged as a valid result.

## UI tests

Open the app and use **Open panel**, **Open 12 panels**, **Close all panels**, **Codec info**, and the Decode test buttons. Choose h264, hevc, or av1 in the codec selector. Each panel shows its number and the last ten input events. Pointer capture and pointer-icon cycling are toggles in Control and Panel.

## adb remote control

```sh
adb shell am start -n dev.kuest.probe/.ControlActivity --es cmd open_panels --ei n 12
adb shell am start -n dev.kuest.probe/.ControlActivity --es cmd decode --ei n 11 --es codec hevc --es layout panels
adb shell am start -n dev.kuest.probe/.ControlActivity --es cmd decode --ei n 11 --es codec av1 --es layout grid
adb shell am start -n dev.kuest.probe/.ControlActivity --es cmd codec_info
adb shell am start -n dev.kuest.probe/.ControlActivity --es cmd close_all
```

Use `adb logcat -s KUESTPROBE` to watch single-line JSON records. Panel lifecycle, focus, configuration and surface sizes, panel counts, start timeouts, codec failures, decode FPS/drops, codec capabilities, MotionEvents, KeyEvents, pointer capture and pointer icon changes all use this tag.
