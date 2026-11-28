"""Version 1.1.1: small fixes found in an external review."""
from pathlib import Path
from queue import SimpleQueue
import sys
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from alerts import HandWatch

ICON = Path(__file__).resolve().parents[1] / "assets" / "ElMouse.ico"


def hand_at(x, y):
    return SimpleNamespace(points=[(x + 0.01 * (i % 5), y + 0.01 * (i // 5)) for i in range(21)])


class FrameRateTests(unittest.TestCase):
    def test_frames_stamped_alike_never_divide_by_zero(self):
        from elmouse import frame_rate

        self.assertEqual(frame_rate([]), 0)
        self.assertEqual(frame_rate([5.0]), 0)
        self.assertEqual(frame_rate([5.0, 5.0, 5.0]), 0)
        self.assertAlmostEqual(frame_rate([0.0, 1 / 30, 2 / 30, 3 / 30]), 30.0)


class ResumeSoundTests(unittest.TestCase):
    def test_starting_control_just_after_the_hand_went_down_makes_no_lost_sound(self):
        watch, now, step, sounds = HandWatch(), 0.0, 1 / 30, []
        while now < 1.0:  # paused, hand in view
            watch.update(now, False, hand_at(0.5, 0.5))
            now += step
        while now < 1.2:  # hand lowered, still paused
            watch.update(now, False, None)
            now += step
        watch.pause()  # F8: control starts
        while now < 3.0:
            sound = watch.update(now, True, None)
            if sound:
                sounds.append(sound)
            now += step
        self.assertEqual(sounds, [])
        self.assertEqual(watch.state, "none")  # shown as "waiting for a hand", not as a loss

    def test_a_hand_lost_after_starting_is_still_announced(self):
        watch, now, step, sounds = HandWatch(), 0.0, 1 / 30, []
        watch.pause()
        for seconds, hand in ((1.0, hand_at(0.5, 0.5)), (1.0, None)):
            end = now + seconds
            while now < end:
                sound = watch.update(now, True, hand)
                if sound:
                    sounds.append(sound)
                now += step
        self.assertEqual(sounds, ["lost"])


class WindowDragReleaseTests(unittest.TestCase):
    def test_a_failed_last_window_move_still_lets_go_of_the_window(self):
        from mouse_win import WindowsMouse

        mouse = WindowsMouse(lambda **kwargs: False)
        mouse.own_drag, mouse.native_down, mouse.drag_window = False, False, 7
        with patch.object(mouse, "_push_window", side_effect=OSError("Windows pencereyi taşıyamadı.")):
            with self.assertRaises(OSError):
                mouse.left_up()
        self.assertIsNone(mouse.drag_window)


class ModelRestartTests(unittest.TestCase):
    def test_a_restarting_model_is_not_ready_before_it_answers(self):
        from lfm import EmbeddedLFM

        model = EmbeddedLFM(Path("nowhere"))
        model.directory = Path(".")
        model.client, model.process = "old client", Mock(poll=Mock(return_value=1))  # the server crashed
        seen = []

        def start(gpu):
            model.process = Mock(poll=Mock(return_value=None))  # the new server runs ...
            seen.append(model.ready)  # ... but has not answered yet
            return "new client"

        with patch.object(model, "_start", side_effect=start):
            self.assertEqual(model._connect(), "new client")
        self.assertEqual(seen, [False])
        self.assertTrue(model.ready)


@unittest.skipUnless(sys.platform == "win32", "Segoe UI fonts")
class NoIconFontTests(unittest.TestCase):
    def test_controls_leave_no_gap_for_icons_that_cannot_be_drawn(self):
        from i18n import Texts
        from ui import Dashboard

        board = Dashboard(1.0, Texts("en"))
        board.has_icons = False
        plain = board.chip(100, 100, "Brio 100 (1/2)")
        with_icon = board.chip(100, 100, "Brio 100 (1/2)", icon="switch")
        self.assertEqual(plain, with_icon)
        self.assertEqual(board._chip_sprite("Brio 100 (1/2)", icon="switch")[1],
                         board._chip_sprite("Brio 100 (1/2)")[1])


@unittest.skipUnless(sys.platform == "win32", "Windows windows")
class WindowCleanupTests(unittest.TestCase):
    def test_closing_releases_the_brush_and_icons_and_can_be_repeated(self):
        from window_win import PreviewWindow

        window = PreviewWindow("ElMouse test", 240, 150, SimpleQueue(), icon=ICON)
        self.assertTrue(window.custom_brush)
        self.assertTrue(window.icons)
        window.close()
        window.close()
        self.assertIsNone(window.custom_brush)
        self.assertIsNone(window.icons)
        self.assertTrue(window.closed)


if __name__ == "__main__":
    unittest.main()
