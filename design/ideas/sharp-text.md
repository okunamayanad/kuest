---
type: idea
status: proposed
tags: [text, video, quest]
---
# Sharp text

**Status:** proposed

## The problem
Normal video (4:2:0) blurs small coloured text. Nobody has confirmed that the Quest 3 can decode 4:4:4 video.

## Proposal (what xpra does)
- Use **video while a window is changing.**
- When it stops changing for ~200 ms, send **lossless image tiles** of only the parts that changed.
- The Quest draws the tiles on top of the video, which is why we draw with our own OpenGL ES (see [tech-stack](tech-stack.md)).

## Other options
- Render each window at a higher DPI (fractional scale). This works best with [one virtual screen per window](per-window-virtual-output.md).
- H.264/HEVC 4:4:4 on NVIDIA or Intel, if the Quest can decode it. Needs testing.
