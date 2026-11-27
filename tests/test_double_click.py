"""Double clicks from two pinches, and releasing a drag by opening the hand wide.

In a recording a user pinched twice on a window title 12 times to maximize it.
The presses came 0.73-1.26 s apart (Windows wants 0.5 s) and within 2-13 px,
so none became a double click.
"""
import ctypes
from ctypes import wintypes
import sys
import unittest
from unittest.mock import patch

from gestures import GestureMouse
from test_gestures import Mouse, Pose


def tap(gesture, start, finger=8, palm=(0.5, 0.5), hold=0.2):
    """Open hand (from the previous frame on), a pinch held for `hold` seconds, open hand again."""
    t = getattr(gesture, "test_clock", start)
    while t < start:  # the camera keeps seeing the open hand between taps
        gesture.update(Pose(palm=palm), t)
        t += 1 / 30
    gesture.update(Pose(palm=palm), t)
    t += 1 / 30
    while t < start + 1 / 30 + hold:
        gesture.update(Pose(finger, palm=palm), t)
        t += 1 / 30
    for _ in range(3):
        gesture.update(Pose(palm=palm), t)
        t += 1 / 30
    gesture.test_clock = t
    return t


class DoubleTapTests(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.mouse.can_drag = lambda: False
        self.gesture = GestureMouse(self.mouse, "normal")

    def clicks(self):
        return [event for event in self.mouse.events if event[0] != "move"]

    def test_a_second_left_tap_within_the_window_is_a_double_click(self):
        tap(self.gesture, 0.0)
        tap(self.gesture, 1.0)  # 1.0 s from press to press, like the recording
        self.assertEqual(self.clicks(), [("click", "left"), ("click", "left")])
        self.assertEqual(getattr(self.mouse, "doubles", 0), 1)

    def test_taps_further_apart_stay_single_clicks(self):
        tap(self.gesture, 0.0)
        tap(self.gesture, 1.6)
        self.assertEqual(getattr(self.mouse, "doubles", 0), 0)

    def test_a_third_tap_starts_a_new_pair(self):
        for start in (0.0, 0.8, 1.6, 2.4):
            tap(self.gesture, start)
        self.assertEqual(len(self.clicks()), 4)
        self.assertEqual(self.mouse.doubles, 2)

    def test_a_right_click_between_left_taps_cancels_the_double(self):
        tap(self.gesture, 0.0)
        tap(self.gesture, 0.6, finger=12)
        tap(self.gesture, 1.1)
        self.assertEqual(getattr(self.mouse, "doubles", 0), 0)

    def test_a_double_tap_on_a_title_clicks_at_once_instead_of_dragging(self):
        self.mouse.can_drag = lambda: True  # a window title
        tap(self.gesture, 0.0)  # a tap on a title clicks on release
        tap(self.gesture, 0.9, hold=0.5)
        self.assertEqual(self.clicks(), [("click", "left"), ("click", "left")])
        self.assertEqual(self.mouse.doubles, 1)

    def test_free_drag_second_tap_is_a_double_and_a_drag_cancels_it(self):
        self.mouse.direct_press_available = lambda: True
        tap(self.gesture, 0.0)
        tap(self.gesture, 1.0)
        self.assertEqual(self.mouse.doubles, 1)
        # The first tap presses at once; the second is sent on release.
        self.assertEqual(self.clicks(), [("down",), ("up",), ("click", "left")])
        # Press, drag the hand clearly, release; then a tap: no double.
        gesture = GestureMouse(Mouse(), "normal")
        gesture.mouse.direct_press_available = lambda: True
        gesture.update(Pose(), 0.0)
        t = 1 / 30
        for i in range(12):
            gesture.update(Pose(8, palm=(0.5 + 0.012 * i, 0.5)), t)
            t += 1 / 30
        for _ in range(3):
            gesture.update(Pose(palm=(0.632, 0.5)), t)
            t += 1 / 30
        gesture.test_clock = t
        tap(gesture, t + 0.1, palm=(0.632, 0.5))
        self.assertEqual(getattr(gesture.mouse, "doubles", 0), 0)

    def test_the_time_runs_from_the_first_release(self):
        # A recorded pair: 1.57 s from press to press, 1.18 s from release.
        tap(self.gesture, 0.0, hold=0.4)
        tap(self.gesture, 1.5)
        self.assertEqual(getattr(self.mouse, "doubles", 0), 1)

    def test_a_long_first_press_is_not_half_of_a_double(self):
        tap(self.gesture, 0.0, hold=1.0)
        tap(self.gesture, 1.4)
        self.assertEqual(getattr(self.mouse, "doubles", 0), 0)


def wait(gesture, until, palm, step=(0.0, 0.0)):
    """Open hand from `palm` until the given time, moving by `step` each frame."""
    t = gesture.test_clock
    while t < until:
        gesture.update(Pose(palm=palm), t)
        palm = (palm[0] + step[0], palm[1] + step[1])
        t += 1 / 30
    gesture.test_clock = t
    return palm


class ParkedPointerTests(unittest.TestCase):
    """After a left tap the pointer waits on its point for a second tap."""

    def setUp(self):
        self.mouse = Mouse()
        self.mouse.can_drag = lambda: False
        self.mouse.direct_press_available = lambda: True
        self.gesture = GestureMouse(self.mouse, "normal")

    def moves_between(self, start, end):
        return [e for e in self.mouse.events[start:end] if e[0] == "move"]

    def test_a_drifting_hand_keeps_the_pointer_on_the_first_tap(self):
        tap(self.gesture, 0.0)
        before = len(self.mouse.events)
        # The palm drifts 0.1 palm sizes, as between recorded double clicks.
        wait(self.gesture, 0.6, palm=(0.512, 0.5))
        self.assertEqual(self.moves_between(before, None), [])
        tap(self.gesture, 0.7, palm=(0.512, 0.5))
        self.assertEqual(self.mouse.doubles, 1)
        self.assertEqual(self.moves_between(before, None), [])

    def test_moving_on_cancels_the_double_and_frees_the_pointer(self):
        tap(self.gesture, 0.0)
        before = len(self.mouse.events)
        # 0.6 palm sizes in 0.4 s: on to another target.
        palm = wait(self.gesture, 0.75, palm=(0.5, 0.5), step=(0.006, 0.0))
        self.assertNotEqual(self.moves_between(before, None), [])
        tap(self.gesture, 0.85, palm=palm)
        self.assertEqual(getattr(self.mouse, "doubles", 0), 0)
        self.assertEqual([e for e in self.mouse.events if e[0] != "move"], [("down",), ("up",)] * 2)

    def test_the_pointer_moves_again_after_the_double_click_time(self):
        tap(self.gesture, 0.0)
        wait(self.gesture, 1.7, palm=(0.5, 0.5))
        before = len(self.mouse.events)
        wait(self.gesture, 2.0, palm=(0.5, 0.5), step=(0.0015, 0.0))  # a small move, after the window
        self.assertNotEqual(self.moves_between(before, None), [])

    def test_a_click_then_a_drag_at_the_same_spot_presses_normally(self):
        tap(self.gesture, 0.0)
        t = self.gesture.test_clock
        self.gesture.update(Pose(palm=(0.5, 0.5)), t)
        t += 1 / 30
        for i in range(15):  # pinch again and pull the hand away
            self.gesture.update(Pose(8, palm=(0.5 + 0.006 * i, 0.5)), t)
            t += 1 / 30
        self.assertEqual(getattr(self.mouse, "doubles", 0), 0)
        self.assertEqual([e for e in self.mouse.events if e[0] != "move"], [("down",), ("up",), ("down",)])
        self.assertTrue(self.gesture.dragging)
        self.assertEqual(self.gesture.mode, "Sürükle")

    def test_a_click_then_a_long_hold_presses_normally(self):
        tap(self.gesture, 0.0)
        tap(self.gesture, 0.6, hold=1.1)
        self.assertEqual(getattr(self.mouse, "doubles", 0), 0)
        self.assertEqual([e for e in self.mouse.events if e[0] != "move"], [("down",), ("up",)] * 2)


class WideOpenReleaseTests(unittest.TestCase):
    def test_two_wide_open_frames_end_a_drag(self):
        mouse = Mouse()
        gesture = GestureMouse(mouse, "normal")
        gesture.update(Pose(), 0.0)
        t = 1 / 30
        for i in range(14):  # a caption drag
            gesture.update(Pose(8, palm=(0.5 + 0.01 * i, 0.5)), t)
            t += 1 / 30
        self.assertTrue(gesture.dragging)
        for _ in range(2):  # the hand opened wide for 67 ms
            gesture.update(Pose(left_gap=1.30, depth=1.02, right_gap=1.42, right_depth=1.19, palm=(0.63, 0.5)), t)
            t += 1 / 30
        self.assertFalse(gesture.dragging)
        self.assertEqual([e for e in mouse.events if e[0] != "move"], [("down",), ("up",)])

    def test_a_loosened_grip_still_holds_a_drag(self):
        mouse = Mouse()
        gesture = GestureMouse(mouse, "normal")
        gesture.update(Pose(), 0.0)
        t = 1 / 30
        for i in range(14):
            gesture.update(Pose(8, palm=(0.5 + 0.01 * i, 0.5)), t)
            t += 1 / 30
        for _ in range(4):  # the hold loosens while moving, as recorded
            gesture.update(Pose(left_gap=0.45, depth=0.40, right_gap=1.2, right_depth=1.0, palm=(0.63, 0.5)), t)
            t += 1 / 30
        self.assertTrue(gesture.dragging)


@unittest.skipUnless(sys.platform == "win32", "Windows input timestamps")
class DoubleClickStampTests(unittest.TestCase):
    def make(self, cursor):
        from mouse_win import WindowsMouse

        mouse = WindowsMouse(lambda **kwargs: False)
        mouse.sent = []
        mouse.cursor = list(cursor)

        def send(*events):
            mouse.sent.extend(events)
            return len(events)

        mouse._send = send
        mouse._cursor = lambda: tuple(mouse.cursor)
        mouse.user = type("User", (), {})()
        mouse.user.SetCursorPos = lambda x, y: mouse.cursor.__setitem__(slice(None), [x, y]) or True
        mouse.user.WindowFromPoint = lambda point: None
        mouse.double_click_ms = 500
        return mouse

    def test_second_click_goes_to_the_first_point_and_is_dated_after_it(self):
        mouse = self.make((800, 300))
        with patch("mouse_win.input_tick", side_effect=[10_000, 10_950]):
            mouse.click("left")
            mouse.cursor[:] = [806, 309]  # the hand drifted a few pixels
            mouse.click("left", double=True)
        stamps = [event[2] for event in mouse.sent]
        self.assertEqual(stamps, [10_000, 10_000, 10_030, 10_030])
        self.assertEqual(mouse.cursor, [800, 300])

    def test_a_far_second_click_is_a_plain_click(self):
        mouse = self.make((800, 300))
        with patch("mouse_win.input_tick", side_effect=[10_000, 10_950]):
            mouse.click("left")
            mouse.cursor[:] = [840, 300]  # 40 px away: another target
            mouse.click("left", double=True)
        self.assertEqual([event[2] for event in mouse.sent], [10_000, 10_000, 10_950, 10_950])
        self.assertEqual(mouse.cursor, [840, 300])

    def test_a_long_free_drag_tap_is_released_on_paper_soon_after_the_press(self):
        mouse = self.make((500, 500))
        mouse.free_drag = True
        mouse.over_own_window = lambda: False
        with patch("mouse_win.input_tick", side_effect=[20_000, 20_700, 21_500]):
            mouse.left_down()          # held 0.7 s without moving
            mouse.left_up()
            mouse.left_down(double=True)
        stamps = [event[2] for event in mouse.sent]
        self.assertEqual(stamps, [20_000, 20_080, 20_110])

    def test_a_press_that_moved_is_no_click_for_a_double(self):
        mouse = self.make((500, 500))
        mouse.free_drag = True
        with patch("mouse_win.input_tick", side_effect=[20_000, 21_000, 21_400]):
            mouse.left_down()
            mouse.cursor[:] = [700, 520]  # a drag
            mouse.left_up()
            mouse.cursor[:] = [700, 520]
            mouse.left_down(double=True)
        self.assertEqual([event[2] for event in mouse.sent], [20_000, 21_000, 21_400])


if __name__ == "__main__":
    unittest.main()
