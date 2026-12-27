"""Manual hardware test entry point. SIGUSR1 simulates one USB control loss.

Invoke only on a dedicated test session using existing ADB reverse mappings.
No physical cable, network configuration, or microphone permission is changed.
"""
import importlib.util
from pathlib import Path
import signal
import socket
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("kuest_handover_driver", ROOT / "kuest-host.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)

current_usb = None
original_init = server.Link.__init__


def track_usb(self, sock):
    global current_usb
    original_init(self, sock)
    if type(self) is server.Link and sock.getsockname()[0] == "127.0.0.1":
        current_usb = sock


def disconnect_usb(*_):
    if current_usb is not None:
        try:
            current_usb.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


if __name__ == "__main__":
    server.Link.__init__ = track_usb
    signal.signal(signal.SIGUSR1, disconnect_usb)
    server.main()
