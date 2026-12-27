---
type: idea
status: deferred
tags: [capture, spectacle, vr]
---
# Spectacle in a native-window VR desktop

**Status:** deferred on 2026-12-28 until a product decision.

## Problem
Spectacle's full-desktop selection layer assumes a 2D monitor geometry.
Kuest's per-window virtual outputs are not the native Horizon arrangement.
An earlier attempt to screenshot while Kuest was active ended in a KWin
crash, but the exact cause is unverified.

## Options
Consider active KDE window capture and a window-local rectangular
selection; leave entire VR-scene capture to Horizon itself.

## Open questions
Which selection UI and which capture modes should Kuest intentionally
expose? No implementation or further live Spectacle tests tonight.
