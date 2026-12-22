"""Unit tests for flight configuration settings and DroneControllerGUI usage (issue #46)."""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from config.settings import ConfigError, DEFAULT_CONFIG, load_config  # noqa: E402


def _load_main_window_module():
    """Load src/gui/main_window.py without requiring cv2/PIL/tkinter display."""
    stub_names = [
        "tkinter",
        "tkinter.ttk",
        "tkinter.messagebox",
        "tkinter.scrolledtext",
        "cv2",
        "PIL",
        "PIL.Image",
        "PIL.ImageTk",
        "communication",
        "communication.wifi_connection",
        "control",
        "control.drone_controller",
        "control.preflight",
        "control.safety_manager",
        "gui",
        "gui.video_window",
        "utils",
        "utils.keyboard",
        "utils.telemetry_logger",
        "utils.telemetry_parser",
        "utils.flight_logger",
        "utils.safety_manager",
        "utils.preflight",
        "utils.video_recorder",
        "communication.video_stream",
        "gui.preflight_dialog",
    ]
    saved = {name: sys.modules.get(name) for name in stub_names}
    try:
        for name in stub_names:
            if name not in sys.modules:
                sys.modules[name] = MagicMock()
        spec = importlib.util.spec_from_file_location(
            "kompas_main_window_under_test",
            ROOT / "src" / "gui" / "main_window.py",
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        for name, prev in saved.items():
            if prev is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = prev


class _ImmediateThread:
    """Runs thread target synchronously for deterministic unit tests."""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target = target
        self._args = args
        self._kwargs = kwargs or {}

    def start(self):
        if self._target:
            self._target(*self._args, **self._kwargs)


class FlightConfigValidationTests(unittest.TestCase):
    def _write_config(self, tmp: str, content: str) -> Path:
        path = Path(tmp) / "drone_config.yaml"
        path.write_text(content, encoding="utf-8")
        return path

    def test_default_rotation_degrees_in_defaults(self):
        self.assertEqual(DEFAULT_CONFIG["flight"]["default_rotation_degrees"], 45)

    def test_valid_flight_settings_pass_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_config(
                tmp,
                "flight:\n"
                "  max_speed: 80\n"
                "  default_speed: 65\n"
                "  default_move_distance: 75\n"
                "  default_rotation_degrees: 90\n",
            )
            cfg = load_config(path)
            self.assertEqual(cfg["flight"]["default_speed"], 65)
            self.assertEqual(cfg["flight"]["default_move_distance"], 75)
            self.assertEqual(cfg["flight"]["default_rotation_degrees"], 90)

    def test_invalid_rotation_degrees_rejected(self):
        for bad in (0, -10, 361, 45.5, '"45"'):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as tmp:
                path = self._write_config(tmp, f"flight:\n  default_rotation_degrees: {bad}\n")
                with self.assertRaises(ConfigError):
                    load_config(path)

    def test_invalid_default_move_distance_and_speed_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_config(tmp, "flight:\n  default_move_distance: 10\n")
            with self.assertRaises(ConfigError):
                load_config(path)
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_config(tmp, "flight:\n  max_speed: 40\n  default_speed: 60\n")
            with self.assertRaises(ConfigError):
                load_config(path)


class DroneControllerGUIFlightSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mw_mod = _load_main_window_module()

    def _make_window(self, flight_cfg):
        win = self.mw_mod.DroneControllerGUI.__new__(self.mw_mod.DroneControllerGUI)
        win.config = {"flight": flight_cfg}
        win.controller = MagicMock()
        win.connection = MagicMock()
        win.root = MagicMock()
        win.root.after.side_effect = lambda _delay, fn, *a: fn(*a)
        win.ip_var = MagicMock()
        win.ip_var.get.return_value = "127.0.0.1"
        win.port_var = MagicMock()
        win.port_var.get.return_value = "8889"
        win.speed_var = MagicMock()
        win.speed_label = MagicMock()
        win.log_message = MagicMock()
        win._movement_pending = False
        return win

    def test_move_drone_uses_configured_default_move_distance(self):
        win = self._make_window({"default_move_distance": 65})
        win.controller.move_forward.return_value = True
        with patch.object(self.mw_mod.threading, "Thread", _ImmediateThread):
            win.move_drone("forward")
        win.controller.move_forward.assert_called_once_with(65)

    def test_rotate_drone_uses_configured_default_rotation_degrees(self):
        win = self._make_window({"default_rotation_degrees": 90})
        win.controller.rotate_clockwise.return_value = True
        with patch.object(self.mw_mod.threading, "Thread", _ImmediateThread):
            win.rotate_drone("right")
        win.controller.rotate_clockwise.assert_called_once_with(90)

    def test_connect_drone_applies_default_speed_and_updates_ui(self):
        win = self._make_window({"default_speed": 70})
        win.connection.connect.return_value = True
        win.controller.initialize.return_value = True
        win.controller.set_speed.return_value = True
        with patch.object(self.mw_mod.threading, "Thread", _ImmediateThread):
            win.connect_drone()
        win.controller.set_speed.assert_called_once_with(70)
        win.speed_var.set.assert_called_once_with(70)
        win.speed_label.config.assert_called_once_with(text="70")


if __name__ == "__main__":
    unittest.main()
