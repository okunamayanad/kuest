---
type: idea
status: proposed
tags: [agent-tooling, quest, video]
---
# Agent and reviewer tooling

**Status:** proposed. The rule (see it working, real Quest test before merge) is decided in [design.md](../design.md).

## For agents
- **Control tool** (CLI + MCP):
  - list windows, and see which Quest slot shows which app
  - take a screenshot of any window
  - record a video clip
  - click and type into a window
  - read the event log: what was minimized, when, and why
- **Screenshots show what the headset really displays:**
  - The Quest app dumps its window's exact decoded pixels on command.
  - Or the PC decodes the same bytes it sent, so compression problems show up.
  - Full 3D view over adb (scrcpy / Quest casting). **Needs testing.**
- **No desktop client.** Dropped on 2026-11-19 (see [desktop-client](desktop-client.md)). Without a Quest, agents stop and ask.

## For human reviewers
- **PR builds install next to the normal build:**
  - **Quest:** a separate app ID (e.g. `app.pr123`).
  - **PC:** its own port.
  - Do real work on the PR build, then switch back in one tap.
- **Flight recorder** is always on: latency, dropped frames and bandwidth, compared with `main`.
- **Enforced merge rule:** a required GitHub check stays red until the Quest test agent posts its proof and results.
