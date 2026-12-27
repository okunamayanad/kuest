"""Keyboard state without opening a Wayland connection."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from outputs import Outputs

class KeyboardTests(unittest.TestCase):
    def test_validation_repeat_and_cleanup(self):
        outputs = Outputs.__new__(Outputs)
        outputs.keys = set()
        outputs.send = Mock()
        for code in (0, 116, 142, 256, -1, "15"):
            outputs.key(dict(code=code, down=True))
        outputs.key(dict(code=15, down=1))
        outputs.send.assert_not_called()
        outputs.key(dict(code=56, down=True)) # Alt
        outputs.key(dict(code=15, down=True)) # Tab
        outputs.key(dict(code=15, down=True))
        outputs.key(dict(code=15, down=False))
        outputs.release_keys()
        self.assertEqual([call.args[0] for call in outputs.send.call_args_list],
                         ["key 56 1", "key 15 1", "key 15 0", "key 56 0"])
        self.assertFalse(outputs.keys)
