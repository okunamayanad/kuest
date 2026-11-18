"""Read the ten frame-number squares from captured mpv samples."""
import csv
from pathlib import Path
import subprocess
import sys

out = Path(sys.argv[1])
writer = csv.writer(sys.stdout)
writer.writerow(["case", "window", "frames", "first_id", "last_id", "repeats", "skipped_ids", "invalid_ids"])
for case in sorted(out.glob("*hz-*buffers")):
    for video in sorted(case.glob("sample-*.h264"), key=lambda p: int(p.stem.split("-")[-1])):
        row = subprocess.check_output([
            "ffmpeg", "-v", "error", "-threads", "1", "-r", "60", "-i", str(video),
            "-vf", "crop=320:8:16:760,scale=320:1", "-fps_mode", "passthrough",
            "-f", "rawvideo", "-pix_fmt", "gray", "-threads", "1", "-"
        ])
        if len(row) == 0 or len(row) % 320:
            raise ValueError(f"Missing or incomplete decoded frame in {video}")
        ids = [sum((row[start + 32 * bit + 12] > 128) << bit for bit in range(10))
               for start in range(0, len(row), 320)]
        steps = [(b - a) % 900 for a, b in zip(ids, ids[1:])]
        writer.writerow([case.name, video.stem.split("-")[-1], len(ids), ids[0], ids[-1],
                         steps.count(0), sum(max(0, s - 1) for s in steps), sum(i >= 900 for i in ids)])
