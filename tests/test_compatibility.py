"""Behaviour that differs between PCs: display scale, slow processors, several cameras, remembered choices."""
from contextlib import nullcontext
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from calibration import load_settings, save_json
import vision
from vision import Camera


class DisplayScaleTests(unittest.TestCase):
    def test_the_dashboard_is_drawn_at_the_display_scale(self):
        from ui import Dashboard, HEIGHT, View, WIDTH

        for scale in (1.0, 1.25, 1.5, 2.0):
            with self.subTest(scale=scale):
                bitmap = Dashboard(scale).render(View(camera_message="Kamera görüntüsü bekleniyor…"))
                height, width = bitmap.shape[:2]
                self.assertEqual(width % 4, 0)  # 24-bit bitmap rows need 4-byte alignment
                self.assertAlmostEqual(width / WIDTH, scale, delta=0.01)
                self.assertAlmostEqual(height / HEIGHT, scale, delta=0.01)

    def test_render_scale_follows_the_display_but_not_beyond_the_window(self):
        from window_win import PreviewWindow

        window = PreviewWindow.__new__(PreviewWindow)
        window.width, window.height, window.hwnd = 1032, 698, 1
        for client, dpi_scale, expected in (((1032, 698), 1.0, 1.0), ((1548, 1047), 1.5, 1.5),
                                            ((1032, 698), 1.5, 1.0), ((2580, 1745), 1.5, 1.5),
                                            ((800, 540), 2.0, 1.0), ((1290, 873), 1.25, 1.25)):
            with self.subTest(client=client, dpi_scale=dpi_scale):
                def rect(hwnd, out, size=client):
                    out._obj.right, out._obj.bottom = size
                    return True
                window.rect = rect
                window.dpi_scale = dpi_scale
                self.assertEqual(window.render_scale(), expected)


class SlowHintTests(unittest.TestCase):
    def test_hints(self):
        from elmouse import slow_hint
        from i18n import Texts

        self.assertIsNone(slow_hint(30, 9))
        self.assertIn("Kamera yavaş", slow_hint(14, 9))
        self.assertIn("İşlemci", slow_hint(14, 45))  # a slow tracker also lowers the frame rate
        self.assertIsNone(slow_hint(0, 9))
        english = Texts("en")
        self.assertIn("Slow camera · 14 FPS", slow_hint(14, 9, english))
        self.assertIn("Hand tracking 45 ms", slow_hint(14, 45, english))
        self.assertIsNone(slow_hint(30, 9, english))


class SettingsTests(unittest.TestCase):
    def test_choices_round_trip_and_bad_values_are_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ElMouse" / "settings-v1.json"
            self.assertEqual(load_settings(path), {})
            save_json(path, {"camera": 1, "free_drag": False, "sensitivity": "fast", "reverse_scroll": True})
            self.assertEqual(load_settings(path), {"camera": 1, "free_drag": False, "sensitivity": "fast",
                                                   "reverse_scroll": True})
            path.write_text(json.dumps({"camera": "1", "free_drag": 1, "sensitivity": "turbo", "x": 2}),
                            encoding="utf-8")
            self.assertEqual(load_settings(path), {})
            path.write_text("{not json", encoding="utf-8")
            self.assertEqual(load_settings(path), {})

    def test_window_choices_of_the_new_interface_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings-v1.json"
            choices = {"camera": 0, "free_drag": True, "sensitivity": "normal", "reverse_scroll": False,
                       "language": "en", "mini_camera": "top-left", "sound": False, "shortcuts": False}
            save_json(path, choices)
            self.assertEqual(load_settings(path), choices)
            # Unknown languages and corners, and wrong types, fall back to the defaults.
            save_json(path, {"language": "de", "mini_camera": "bottom-left", "sound": "yes", "shortcuts": 0})
            self.assertEqual(load_settings(path), {})
            # Settings written by version 1.0.0 still load as they were.
            save_json(path, {"camera": 2, "free_drag": False, "sensitivity": "slow", "reverse_scroll": True})
            self.assertEqual(load_settings(path), {"camera": 2, "free_drag": False, "sensitivity": "slow",
                                                   "reverse_scroll": True})


class SlowTrackerTests(unittest.TestCase):
    def run_frames(self, count, work):
        """Frames come every 33 ms; each hand detection takes `work` seconds of fake time."""
        camera = Camera(0, Path("model.task"), mirror=False)
        frame = np.zeros((6, 8, 3), np.uint8)
        state = {"index": -1, "now": 50.0, "queue": 0.0}
        published, analyzed = [], []

        def read():
            state["index"] += 1
            if state["index"] >= count:
                camera.stop.set()
                return False, None
            return True, frame.copy()

        def sample(_prop):
            return 1000 + 33.3 * state["index"]

        def detect(_tracker, _image, _ms):
            analyzed.append(state["index"])
            state["now"] += work
            return ("hand", state["index"])

        def now():
            # Reading a frame never takes less than its turn: 33 ms after the previous one,
            # or at once when the tracker fell behind and frames are queued.
            capture = 50.0 + 0.0333 * state["index"]
            state["now"] = max(state["now"], capture)
            return state["now"]

        fake_time = SimpleNamespace(perf_counter=lambda: state["now"], monotonic=lambda: state["now"])
        device = Mock()
        device.read.side_effect = read
        device.get.side_effect = sample
        with patch("vision.landmarker", return_value=nullcontext()), \
                patch.object(Camera, "_open", return_value=device), \
                patch("vision.detect", side_effect=detect), \
                patch("vision.clock", side_effect=now), \
                patch("vision.time", fake_time):
            camera._run()
        self.assertIsNone(camera.error)
        return analyzed, camera.skipped

    def test_a_slow_tracker_skips_stale_frames_but_never_two_in_a_row(self):
        analyzed, skipped = self.run_frames(60, work=0.060)
        self.assertGreater(skipped, 5)
        missing = sorted(set(range(60)) - set(analyzed))
        self.assertFalse(any(b - a == 1 for a, b in zip(missing, missing[1:])))

    def test_a_fast_tracker_never_skips(self):
        analyzed, skipped = self.run_frames(60, work=0.010)
        self.assertEqual(skipped, 0)
        self.assertEqual(analyzed, list(range(60)))


@unittest.skipUnless(sys.platform == "win32", "Media Foundation")
class CameraListTests(unittest.TestCase):
    def test_camera_names_never_raise(self):
        from threading import Thread

        result = []
        thread = Thread(target=lambda: result.append(vision.camera_names()))
        thread.start()
        thread.join(10)
        self.assertEqual(len(result), 1)
        self.assertIsInstance(result[0], list)
        self.assertTrue(all(isinstance(name, str) and name for name in result[0]))


if __name__ == "__main__":
    unittest.main()
