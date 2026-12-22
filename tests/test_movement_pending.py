#!/usr/bin/env python3
"""A held movement key must not queue commands behind the running one (#44).

These are pure unit tests: no tkinter window, no simulator, no drone. The GUI
object is built without __init__ and only the attributes move_drone()/rotate_drone()
touch are supplied. A fake controller records calls and blocks until released.
"""

import os
import sys
import threading
import types
import unittest
from unittest.mock import MagicMock

# The GUI module imports tkinter/cv2 at module load, but these unit tests only
# exercise the movement-guard logic on an object built without __init__. Stub
# those modules so the import works on a headless machine.
_TK_ATTRS = ("ttk", "messagebox", "scrolledtext", "filedialog", "colorchooser",
             "simpledialog", "font")
for name in ("tkinter", "cv2", "PIL.ImageTk"):
    sys.modules.setdefault(name, types.ModuleType(name))
for attr in _TK_ATTRS:
    full = "tkinter." + attr
    sys.modules.setdefault(full, types.ModuleType(full))
    if not hasattr(sys.modules["tkinter"], attr):
        setattr(sys.modules["tkinter"], attr, sys.modules[full])

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from gui.main_window import DroneControllerGUI  # noqa: E402


class _BlockingController:
    """Records movement calls; the first one blocks until release() is called."""

    def __init__(self):
        self.calls = []
        self._entered = threading.Event()
        self._release = threading.Event()

    def _move(self, name):
        self.calls.append(name)
        self._entered.set()
        self._release.wait(timeout=2)

    def move_forward(self, d):
        self._move("forward")
        return True

    def move_backward(self, d):
        self._move("backward")
        return True

    def move_left(self, d):
        self._move("left")
        return True

    def move_right(self, d):
        self._move("right")
        return True

    def move_up(self, d):
        self._move("up")
        return True

    def move_down(self, d):
        self._move("down")
        return True

    def rotate_clockwise(self, d):
        self._move("rotate_right")
        return True

    def rotate_counterclockwise(self, d):
        self._move("rotate_left")
        return True

    def land(self):
        self.calls.append("land")
        return True

    def release(self):
        self._release.set()


def _gui(controller):
    gui = object.__new__(DroneControllerGUI)
    gui.controller = controller
    gui._movement_pending = False
    gui.log_message = MagicMock()
    gui.config = {"flight": {"default_move_distance": 30, "default_rotation_degrees": 45}}
    # land_drone()'s thread touches these on success; keep the test warning-free.
    gui.root = MagicMock()
    gui.status_vars = {"flying": MagicMock()}
    return gui


class TestMovementPending(unittest.TestCase):
    def test_second_move_while_pending_is_ignored(self):
        controller = _BlockingController()
        gui = _gui(controller)

        gui.move_drone("forward")
        self.assertTrue(controller._entered.wait(timeout=2))
        gui.move_drone("forward")  # held-key auto-repeat while first is running

        self.assertEqual(controller.calls, ["forward"])
        controller.release()

    def test_land_is_not_blocked_by_a_pending_move(self):
        controller = _BlockingController()
        gui = _gui(controller)

        gui.move_drone("forward")
        self.assertTrue(controller._entered.wait(timeout=2))
        gui.land_drone()  # must go through regardless of the movement flag

        self.assertIn("land", controller.calls)
        controller.release()

    def test_pending_flag_clears_after_command_finishes(self):
        controller = _BlockingController()
        gui = _gui(controller)

        gui.move_drone("forward")
        self.assertTrue(controller._entered.wait(timeout=2))
        self.assertTrue(gui._movement_pending)
        controller.release()

        # A later press (after the first command finished) is accepted again.
        deadline = 2.0
        while gui._movement_pending and deadline > 0:
            threading.Event().wait(0.01)
            deadline -= 0.01
        self.assertFalse(gui._movement_pending)
        gui.move_drone("backward")
        self.assertIn("backward", controller.calls)
        controller.release()


if __name__ == "__main__":
    unittest.main()
