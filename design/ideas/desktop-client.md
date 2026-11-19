---
type: idea
status: decided
date: 2026-11-19
tags: [agent-tooling, tech-stack, quest]
---
# Desktop client

**Status:** decided (2026-11-19): **no desktop client.** See [design.md](../design.md#agent-workflow-top-priority).

## Decision
- We don't build a PC stand-in for the Quest app.
- The user keeps the Quest ready to use at all times.
- **If no Quest is connected** and a change affects anything the headset shows or does, the agent stops and tells the user. It continues only if the user says so.
- PC-only changes can still be shown on the PC desktop.

## Why
- The tech stack puts the client in Kotlin with MediaCodec, which can't run as a Linux window. Making it run there would have meant moving most of the client into shared Rust code just for testing.
- Most of what matters can only be tested on a real Quest anyway: Horizon panels, Qualcomm decoding, hand, controller and Bluetooth input, and headset Wi‑Fi.

## Options we considered
- **A. Shared Rust client core with two thin shells (Kotlin on the Quest, Rust on the PC).** Feasible, with precedent in WiVRn and ALVR ([research](../research/2026-11-19-shared-client-core.md)). Not needed without a desktop client, but the research still applies if the tech stack moves decoding into Rust.
- **B. Android emulator.** Ruled out: Meta's simulator has no Linux build and shows only 1 + 3 panels, and a stock emulator has no Horizon panels and only 4 HEVC decoders ([research](../research/2026-11-19-quest-emulator-options.md)).
- **C. Share only protocol and networking.** Desktop proofs would skip most of the client.
