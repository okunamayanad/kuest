---
type: experiment
date: 2026-11-13
tags: [kwin, capture, video, performance]
---
# Live virtual-output experiment

This directory contains the raw CSV metrics, consumer logs, scripts, probes, and restore evidence for the 2026-11-13 live KDE Plasma/KWin run. The four user configuration backups are under `backups/` and ignored by Git. No commit or push was performed.

The runner completed S0, S1, S2, S3a, and S3b without a KWin crash. S4 add/remove timings are in `s4-hotplug.json`. S5 placement evidence is in `s5-adjacent.txt` and `s5-gap.txt`; cursor and lost-window behavior remain UNKNOWN because the cursor probe did not emit a valid structured result.
