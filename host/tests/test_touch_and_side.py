"""Native touch contacts must not be mapped onto the mouse."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from outputs import Outputs

class NativeInputTests(unittest.TestCase):
    def setUp(self):
        self.o=Outputs.__new__(Outputs)
        self.o.touches={}
        self.o.next_touch=0
        self.o.buttons=set()
        self.o.send=Mock()
        self.rect=(100,200,800,600)
    def commands(self):
        return [c.args[0] for c in self.o.send.call_args_list]
    def touch(self,slot,kind,id=0,x=.25,y=.5):
        self.o.touch(slot,self.rect,dict(kind=kind,id=id,x=x,y=y))
    def test_touch_sequence_no_mouse(self):
        self.touch(2,"down")
        self.touch(2,"move",x=.5)
        self.touch(2,"up")
        self.assertEqual(self.commands(),["touch_down 1 300 500","touch_frame",
            "touch_motion 1 500 500","touch_frame","touch_up 1","touch_frame"])
        self.assertFalse(self.o.touches)
    def test_id_is_scoped_to_panel(self):
        self.touch(2,"down")
        self.touch(3,"down")
        self.touch(3,"move")
        self.touch(2,"up")
        self.assertEqual(self.o.touches,{(3,0):2})
        self.touch(2,"cancel")
        self.assertEqual(self.o.touches,{(3,0):2})
        self.touch(3,"cancel")
        self.assertEqual(self.commands()[-2:],["touch_cancel","touch_frame"])
        self.assertFalse(self.o.touches)
    def test_invalid_or_stale_contact(self):
        self.touch(2,"move")
        self.touch(2,"up")
        self.touch(2,"down",id=32)
        self.touch(2,"down",x=float("nan"))
        self.assertFalse(self.commands())
    def test_mouse_side_keys_and_cleanup(self):
        self.o.buttons.add(272)
        self.o.mouse_side(dict(button=275,down=True))
        self.o.mouse_side(dict(button=275,down=True))
        self.o.mouse_side(dict(button=276,down=True))
        self.o.release_side_buttons()
        self.assertEqual(self.commands()[:2],["button 275 1","button 276 1"])
        self.assertEqual(set(self.commands()[2:]),{"button 275 0","button 276 0"})
        self.assertEqual(self.o.buttons,{272})
