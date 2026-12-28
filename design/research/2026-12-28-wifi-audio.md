---
type: research
status: tested
date: 2026-12-28
tags: [audio, transport, quest, wifi]
evidence: real Quest 3, host journal, PipeWire device inventory, synthetic TLS audio tests
---

# Wi-Fi audio v2

- TESTED: Separate TLS audio TCP endpoint uses the same USB-provisioned certificate pin, freshly generated audio token, and KUA1 PCM handshake. Wrong token rejected before creating any endpoint; plaintext non-loopback refused.
- TESTED: Duplex synthetic PCM over TLS, fragmented mic frame, playback-only negotiation, USB→Wi-Fi→USB device lease continuity. Host suite 57 cases (56 passed, 1 skipped), KWin harness and AVC Java tests passed. APK built successfully.
- TESTED: Real Quest 3, 28 Dec 2026: USB connected at 21:18:00. At 21:19:15.629 host logged transport interrupted; resumed via Wi-Fi 21:19:15.631 and authenticated Wi-Fi audio 21:19:15.669 (40 ms between host log records, not measured audible interruption). Both TCP control 19003 and audio 19004 established on paired LAN. PipeWire sink/source IDs remained 6912/6919; sink RUNNING. User reported "mükemmel" after cable removal and request to play sound.
- UNKNOWN: Separate physical microphone recording and Wi-Fi→USB replug were not explicitly tested in this run; microphone capability negotiated true, no private audio sampled.
- CONFIRMED: Operating-system default device selection is unchanged; endpoint lease closes at session end, not handover. No plaintext LAN fallback.

See [protocol](../../docs/protocol.md#optional-usb-audio-v1-and-wi-fi-audio-v2).
