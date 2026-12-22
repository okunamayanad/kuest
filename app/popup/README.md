# Kuest Popup

This standalone probe uses the dock's initial dimensions and one Android
Activity. The colored rows are test content. No host or Plasma session is required.

Build from `app/` with JDK 17 or 21 and a Quest connected via USB.

```sh
./gradlew :popup:installDebug
adb -d shell am start -n dev.kuest.popup/.PopupActivity
adb -d logcat -s KuestPopup:I
```

The turquoise line marks the top of the Activity. Try each position and tap
the orange first row. A check mark and a counter on the bottom button confirm
input. Press the same button again to dismiss.

| Button | Requested placement |
| --- | --- |
| İçeride | All rows inside, clipping enabled |
| Kısmen | First two rows above the line, clipping disabled |
| Dışarıda | All three rows above the line, clipping disabled |

Compare the headset view with the requested and actual Y offsets in logcat.
A negative offset alone cannot establish that Horizon renders the external
part or routes pointer events to it. Check both visually and by tapping.
