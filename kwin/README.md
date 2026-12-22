# KWin and Plasma

Run `./kuest on` from the repository root. The host loads kuest.js through
KWin's scripting API for one session and unloads it on shutdown. No persistent
plugin installation or compositor restart is needed.

- [desktop.py](desktop.py) exposes the asynchronous Exchange method on the
  session bus. It accepts calls from KWin and exchanges numbered commands
  with [kuest.js](kuest.js).
- The script reports windows, shell popups and outputs. It saves geometry
  before assignment, repairs unintended output changes and restores windows
  before the host releases the corresponding Wayland screencast.
- Plasma moves the panel containing Task Manager by setting its screen
  through PlasmaShell.evaluateScript. The host keeps the original connector
  and Plasma panel ID separately from the replaceable KWin window UUID.
- [outputs.py](../host/outputs.py) owns per-slot virtual outputs, a gap from
  the physical monitors and the KWin fake-input client. [cleanup.py](../host/cleanup.py)
  backs up config files before removing entries attributable to the session.
  Ambiguous, customized and pre-existing entries are preserved.

Run `kwin/test/run.sh` with Node.js to exercise the script in a simulated
workspace. [Hardware observations](../docs/quest/README.md) cover the real session.
