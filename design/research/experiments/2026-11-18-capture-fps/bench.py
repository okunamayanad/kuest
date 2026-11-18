"""Place eleven clients and measure the same windows across capture configurations."""
import argparse
import contextlib
import csv
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import time
import uuid

parser = argparse.ArgumentParser()
parser.add_argument("out", type=Path)
parser.add_argument("work", type=Path)
parser.add_argument("compositor", type=int)
parser.add_argument("--producer", choices=("mpv", "original"), default="mpv")
parser.add_argument("--seconds", type=int, default=45)
parser.add_argument("--cases", nargs="+", choices=("60/3", "120/3", "60/16", "120/16"),
                    default=["60/3", "120/3", "120/16", "60/16", "120/16"])
args = parser.parse_args()
here = Path(__file__).resolve().parent
if os.environ["WAYLAND_DISPLAY"] != "kuest-bench" or Path(os.environ["XDG_RUNTIME_DIR"]) != args.work / "run":
    raise SystemExit("Start the private compositor with run.sh")


def command(*argv):
    return subprocess.check_output(argv, text=True).strip()


def qdbus(*argv):
    return command("qdbus6", "org.kde.KWin", *argv)


@contextlib.contextmanager
def child(argv, **options):
    proc = subprocess.Popen(argv, **options)
    try:
        yield proc
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def snapshot(pids, move=False):
    marker = "KUESTFPS" + uuid.uuid4().hex
    script = args.work / "snapshot.js"
    placement = """
        const o = workspace.screens.find(o => o.name === 'Virtual-' + i);
        workspace.sendClientToScreen(w, o);
        w.noBorder = true;
        w.frameGeometry = {x:o.geometry.x, y:o.geometry.y, width:1280, height:800};
    """ if move else ""
    script.write_text(f"""
        const pids = {json.dumps(pids)};
        const rows = [];
        for (const w of workspace.windowList()) {{
            const i = pids.indexOf(w.pid);
            if (i < 0) continue;
            {placement}
            rows.push([i, String(w.internalId), w.output.name, w.frameGeometry.width, w.frameGeometry.height]);
        }}
        console.warn('{marker} ' + JSON.stringify(rows));
    """)
    idx = qdbus("/Scripting", "org.kde.kwin.Scripting.loadScript", str(script), marker)
    try:
        qdbus("/Scripting/Script" + idx, "org.kde.kwin.Script.run")
        for _ in range(30):
            log = command("journalctl", "--user", f"_PID={args.compositor}", "-n", "100", "-o", "cat", "--no-pager")
            match = re.search(marker + r" (\[.*\])", log)
            if match:
                return sorted(json.loads(match[1]))
            time.sleep(0.1)
        raise RuntimeError("KWin did not report placement")
    finally:
        qdbus("/Scripting", "org.kde.kwin.Scripting.unloadScript", marker)


def read_client(proc, prefix):
    if not select.select([proc.stdout], [], [], 12)[0]:
        raise RuntimeError("Timed out waiting for " + prefix)
    reply = proc.stdout.readline().strip()
    if not reply.startswith(prefix):
        raise RuntimeError(f"Expected {prefix}, got {reply}")
    return reply.split()


def measure(stack, rows, case, index, writer):
    hz, buffers = map(int, case.split("/"))
    folder = args.out / f"{index}-{hz}hz-{buffers}buffers"
    folder.mkdir()
    outputs = json.loads(command("kscreen-doctor", "-j"))["outputs"]
    modes = []
    for output in outputs:
        mode = next(m for m in output["modes"] if abs(m["refreshRate"] - hz) < 1)
        modes.append(f'output.{output["name"]}.mode.{mode["id"]}')
    command("kscreen-doctor", *modes)
    Path(os.environ["KUEST_POOL"]).write_text(str(0 if buffers == 3 else buffers))
    time.sleep(1)
    client = stack.enter_context(child([args.work / "client"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True))
    read_client(client, "ready")
    receivers = []
    for i, wid, *_ in rows:
        client.stdin.write(f"window {i} {wid}\n")
        client.stdin.flush()
        node = read_client(client, f"created {i} ")[2]
        log = stack.enter_context((folder / f"{i}.jsonl").open("w"))
        err = stack.enter_context((folder / f"{i}.stderr").open("w"))
        receivers.append(stack.enter_context(child(
            [sys.executable, here / "receiver.py", node, "--sample", str(folder / f"sample-{i}")],
            stdout=log, stderr=err)))
    time.sleep(9)
    start = time.monotonic()
    time.sleep(args.seconds)
    stop = time.monotonic()
    for i, proc in enumerate(receivers):
        samples = [json.loads(s) for s in (folder / f"{i}.jsonl").read_text().splitlines()]
        interval = [s for s in samples if start <= s.get("t", 0) <= stop]
        if proc.poll() is not None or len(interval) < args.seconds - 2:
            raise RuntimeError(f"Incomplete receiver {i} in {folder}")
        a, b = interval[0], interval[-1]
        refresh = re.search(r"max-framerate=\(fraction\)(\d+)/(\d+)", b["caps"] or "")
        if not refresh or abs(int(refresh[1]) / int(refresh[2]) - hz) >= 1:
            raise RuntimeError(f"Unexpected capture refresh for window {i}: {b['caps']}")
        if "memory:DMABuf" not in b["caps"] or b["decoded"] == a["decoded"]:
            raise RuntimeError(f"No decoded DMA-BUF stream for window {i}")
        dt = b["t"] - a["t"]
        writer.writerow([index, hz, buffers, i, round(dt, 3),
                         *[round((b[k] - a[k]) / dt, 3) for k in ("captured", "encoded", "decoded")]])


for _ in range(80):
    if (args.work / "run/kuest-bench").is_socket():
        break
    time.sleep(0.1)
outputs = json.loads(command("kscreen-doctor", "-j"))["outputs"]
assert {o["name"] for o in outputs} == {f"Virtual-{i}" for i in range(11)}
command("kscreen-doctor", *[f'output.{o["name"]}.addCustomMode.1280.800.120000.reduced' for o in outputs])
if args.producer == "mpv":
    # Ten binary squares identify every frame in the 900-frame loop.
    filters = ["drawbox=x=0:y=736:w=352:h=64:color=black:t=fill"]
    for bit in range(10):
        filters.append(f"drawbox=x={16 + bit*32}:y=752:w=24:h=24:color=white:t=fill:enable='bitand(n,{1 << bit})'")
    command("ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1280x800:rate=60",
            "-vf", ",".join(filters), "-t", "15", "-c:v", "libx264", "-threads", "4", "-preset", "ultrafast",
            str(args.work / "motion.mp4"))

with contextlib.ExitStack() as apps, (args.out / "rates.csv").open("w", newline="") as result:
    procs = []
    for i in range(11):
        if args.producer == "original":
            cmd = ["gst-launch-1.0", "-q", "videotestsrc", "is-live=true", f"pattern={i%4}", "!",
                   "video/x-raw,width=1280,height=800,framerate=60/1", "!", "waylandsink", "sync=true"]
        else:
            cmd = ["mpv", "--no-config", "--no-audio", "--no-osc", "--osd-level=0", "--loop-file=inf",
                   "--vo=gpu", "--gpu-context=wayland", "--gpu-api=opengl", "--vd-lavc-threads=2",
                   str(args.work / "motion.mp4")]
        procs.append(apps.enter_context(child(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))
    pids = [p.pid for p in procs]
    for _ in range(25):
        time.sleep(0.4)
        if len(snapshot(pids)) == 11:
            break
    snapshot(pids, move=True)
    time.sleep(1)
    rows = snapshot(pids)
    assert [(i, o, w, h) for i, _, o, w, h in rows] == [(i, f"Virtual-{i}", 1280, 800) for i in range(11)]
    writer = csv.writer(result)
    writer.writerow(["run", "output_hz_nominal", "buffers", "window", "seconds", "captured_fps", "encoded_fps", "decoded_fps"])
    for index, case in enumerate(args.cases, 1):
        with contextlib.ExitStack() as clients:
            measure(clients, rows, case, index, writer)
        result.flush()
        print(f"Finished {case}", flush=True)
