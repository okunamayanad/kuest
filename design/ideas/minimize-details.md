---
type: idea
status: proposed
tags: [window-management, horizon-os]
---
# Minimize-to-dock details

**Status:** proposed. The core rule (minimize the window used longest ago) is decided in [design.md](../design.md).

- **The PC app keeps running.** KWin minimizes the window, and we stop streaming it.
- **The dock shows the window's last frame** as a thumbnail. Tap it to bring the window back, which may minimize another one.
- **Never minimize the window that has keyboard focus.**
- **Dialogs move with their parent.** When one is minimized, both are.
- **If Horizon closes one of our panels** on its own, treat it as a minimize.
- **Decided:** Horizon's native X minimizes to the dock. The app's own close button closes it normally.
