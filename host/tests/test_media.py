import re
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import media


class CaptureTests(unittest.TestCase):
    def test_one_source_required(self):
        with self.assertRaises(ValueError):
            media.Capture(None, print)
        with self.assertRaises(ValueError):
            media.Capture("uuid", print, node=42)

    def test_fallback_and_framing(self):
        processes = []
        popen = subprocess.Popen
        payload = b"a" * 100000
        header = media._HEADER.pack(len(payload), 100, 1280, 800)

        def launch(args, **kwargs):
            self.assertEqual(args[2:4], ["42", "3500"])
            # Fail NVENC startup, then send two AUs larger than a pipe read.
            script = ("import sys,time\n"
                      f"sys.stdout.buffer.write(({header!r}+b'a'*100000)*2)\n"
                      "sys.stdout.buffer.flush()\ntime.sleep(10)")
            child = popen([sys.executable, "-c", "exit(1)" if args[-1] == "nvenc" else script],
                          **kwargs)
            processes.append(child)
            return child

        frames = []
        ready = threading.Event()

        def receive(*frame):
            frames.append(frame)
            if len(frames) == 2:
                ready.set()

        capture = media.Capture(None, receive, node=42, bitrate=3500)
        with patch.object(media.subprocess, "Popen", launch), self.assertLogs("media"):
            capture.start()
            try:
                self.assertTrue(ready.wait(3))
            finally:
                capture.stop()
                capture.stop()
        self.assertFalse(capture.failed)
        self.assertEqual(frames, [(payload, 100, 1280, 800)] * 2)
        self.assertEqual(len(processes), 2)
        self.assertTrue(all(p.returncode is not None for p in processes))

    def test_failed_helper_is_reaped(self):
        child = subprocess.Popen([sys.executable, "-c",
                                  "import time; print('failed gone', flush=True); time.sleep(10)"],
                                 stdout=subprocess.PIPE)
        with patch.object(media.subprocess, "Popen", return_value=child), self.assertLogs("media"):
            capture = media.Capture("uuid", print)
            capture.start()
            capture._thread.join(2)
            capture.stop()
        self.assertTrue(capture.failed)
        self.assertIsNotNone(child.returncode)


class EncoderTests(unittest.TestCase):
    def test_single_frame_is_decodable_annex_b(self):
        try:
            import gi
            gi.require_version("Gst", "1.0")
            from gi.repository import Gst
        except (ImportError, ValueError):
            self.skipTest("Requires PyGObject with GStreamer")
        Gst.init(None)
        if not Gst.ElementFactory.find("x264enc"):
            self.skipTest("Requires x264enc")
        for w, h in [(1280, 800), (1279, 799), (1920, 62), (1919, 61)]:
            with self.subTest(size=(w, h)):
                # No second frame or EOS to flush the encoder.
                source = (f"videotestsrc is-live=true ! video/x-raw,width={w},height={h} "
                          "! valve name=gate")
                pipeline = media._pipeline(source, 6000, False)
                gate = pipeline.get_by_name("gate")
                gate.get_static_pad("src").add_probe(
                    Gst.PadProbeType.BUFFER, lambda *_: self._close_gate(gate, Gst))
                try:
                    pipeline.set_state(Gst.State.PLAYING)
                    sample = pipeline.get_by_name("out").emit("try-pull-sample", 2 * Gst.SECOND)
                    self.assertIsNotNone(sample)
                    caps = sample.get_caps().get_structure(0)
                    width, height = caps.get_value("width"), caps.get_value("height")
                    self.assertEqual((width % 2, height % 2), (0, 0))
                    self.assertAlmostEqual(width / height / (w / h), 1, delta=0.002)
                    self.assertGreaterEqual(min(width, height), 96)
                    if w % 2 == h % 2 == 0 and min(w, h) >= 96:
                        self.assertEqual((width, height), (w, h))
                    self.assertEqual(caps.get_value("alignment"), "au")
                    buf = sample.get_buffer()
                    data = buf.extract_dup(0, buf.get_size())
                    nals = [n[0] & 31 for n in re.split(b"\x00\x00\x00?\x01", data) if n]
                    self.assertLess(nals.index(7), nals.index(8))
                    self.assertLess(nals.index(8), nals.index(5))
                finally:
                    pipeline.set_state(Gst.State.NULL)

    @staticmethod
    def _close_gate(gate, Gst):
        gate.set_property("drop", True)
        return Gst.PadProbeReturn.REMOVE


if __name__ == "__main__":
    unittest.main()
