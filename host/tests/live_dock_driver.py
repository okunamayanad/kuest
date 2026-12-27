"""Manual visual evidence for native dock popups, without extra capture nodes.

KUEST_DOCK_TEST_AU names a local file for already captured slot-0 H264 packets.
Use only with disposable test windows and stop the host after the test.
"""
import importlib.util
import json
import os
from pathlib import Path
import struct
import sys
import contextlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("kuest_dock_driver", ROOT / "kuest-host.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)
original = server.Link.frame


if __name__ == "__main__":
    # Deliberately fail closed unless a local destination is supplied.
    destination = os.environ["KUEST_DOCK_TEST_AU"]
    with open(destination, "xb") as output:
        def record(self, packet):
            if packet[:4] == b"KST1":
                hl, length = struct.unpack("!HI", packet[4:10])
                header = json.loads(packet[10:10+hl])
                if header["slot"] == 0:
                    output.write(packet[10+hl:10+hl+length])
                    output.flush()
            original(self, packet)
        server.Link.frame = record
        server.main()
