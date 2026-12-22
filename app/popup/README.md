# Kuest Popup

This standalone probe uses the dock's initial dimensions and one Android
Activity. The colored rows are test content. No host or Plasma session is required.

Build from `app/` with JDK 17 or 21 and a Quest connected via USB.

```sh
./gradlew :popup:installDebug
adb -d shell am start -n dev.kuest.popup/.PopupActivity
adb -d logcat -s KuestPopup:I
```

## Transparency and input

Place the probe in front of a harmless interactive target in another window.
The fourth button cycles the area above the dock through **Şeffaf** (clear),
**Yarı** (50% blue) and **Opak** (solid blue). The dock remains opaque.
Switching backgrounds leaves any open popup in place.

With the popup closed, first try the solid background. The number on the
fourth button counts presses delivered to the Activity above the dock.
It resets on each background change. Repeat with the clear background.
Verify that the target behind actually responds before inferring pass-through
from a zero count. The probe does not request system overlay privileges.

## Popup placement

In the blue modes a turquoise line marks the top. Try each position and tap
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
