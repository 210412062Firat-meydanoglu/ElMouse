"""Smooth dragging, hold-to-select text and window moves that do not pile up."""
import ctypes
from ctypes import wintypes
import statistics
import sys
import unittest
from unittest.mock import patch

from gestures import GestureMouse
from test_gestures import Mouse, Pose


def drive(gesture, mouse, frames, delays, start):
    """Deliver frames after their delays and tick the pointer every 8.5 ms."""
    arrivals = [captured + delay for (captured, _), delay in zip(frames, delays)]
    tick, index, first = start, 0, len(mouse.events)
    while tick < arrivals[-1] + 0.3:
        while index < len(frames) and arrivals[index] <= tick:
            captured, pose = frames[index]
            gesture.update(pose, captured)
            index += 1
        gesture.advance_pointer(tick)
        tick += 0.0085
    return [event for event in mouse.events[first:] if event[0] == "move"]


class DragSmoothnessTests(unittest.TestCase):
    def start_drag(self, gesture):
        gesture.update(Pose(), 0)
        for i in range(1, 10):
            gesture.update(Pose(8, palm=(0.5 + 0.008 * i, 0.5)), i / 30)
        self.assertTrue(gesture.dragging)

    def run_hand(self, drag):
        mouse = Mouse()
        gesture = GestureMouse(mouse, "normal")
        if drag:
            self.start_drag(gesture)
        # A hand moving at constant speed; frames arrive in bursts of two
        # (65 and 32 ms after capture), as Media Foundation delivers them.
        frames = [(0.4 + k / 30, Pose(8 if drag else None, palm=(0.572 + 0.15 * k / 30, 0.5))) for k in range(45)]
        delays = [0.065 if k % 2 == 0 else 0.032 for k in range(45)]
        moves = drive(gesture, mouse, frames, delays, 0.4)
        steps = [b[1] - a[1] for a, b in zip(moves, moves[1:])]
        steady = steps[len(steps) // 4: 3 * len(steps) // 4]
        return statistics.pstdev(steady) / statistics.mean(steady), moves[-1][1], gesture.target[0]

    def test_a_dragged_pointer_moves_at_a_steady_speed_despite_bursty_frames(self):
        dragged, _, _ = self.run_hand(drag=True)
        free, _, _ = self.run_hand(drag=False)
        self.assertLess(dragged, 0.15)
        self.assertLess(dragged, free / 3)  # the free pointer keeps its eased feel

    def test_a_dragged_pointer_reaches_the_hand_after_it_stops(self):
        _, last, target = self.run_hand(drag=True)
        self.assertAlmostEqual(last, target, delta=0.001)


class PageMouse(Mouse):
    """Page content: a pinch clicks at once; press() holds the button for selecting."""

    def __init__(self, accept=True, double_click_time=0.5):
        super().__init__()
        self.accept = accept
        self.double_click_time = double_click_time

    def can_drag(self):
        return False

    def press(self):
        self.events.append(("press", *self.cursor))
        return self.accept


class TextSelectionTests(unittest.TestCase):
    def run_pinch(self, mouse, finger=8, still_until=0.75, move_from=None, wobble=None):
        """Pinch at 0.05 s, hold until still_until, move the hand, then open it."""
        gesture = GestureMouse(mouse, "normal")
        gesture.update(Pose(), 0.0)
        t, palm = 0.05, 0.5
        move_from = still_until if move_from is None else move_from
        while t < move_from + 0.35:
            if wobble and wobble[0] <= t < wobble[1]:
                palm = 0.53
            elif t >= move_from:
                palm = min(0.62, palm + 0.012)
            gesture.update(Pose(finger, palm=(palm, 0.5)), t)
            t += 1 / 30
        for _ in range(3):
            gesture.update(Pose(palm=(palm, 0.5)), t)
            t += 1 / 30
        return gesture, [event for event in mouse.events if event[0] != "move"]

    def test_hold_still_then_move_selects_from_the_click_point(self):
        mouse = PageMouse()
        _, events = self.run_pinch(mouse)
        self.assertEqual(events, [("click", "left"), ("press", 0.5, 0.5), ("up",)])
        press = mouse.events.index(("press", 0.5, 0.5))
        self.assertTrue(any(event[0] == "move" for event in mouse.events[press:]))

    def test_a_quick_click_never_selects(self):
        mouse = PageMouse()
        _, events = self.run_pinch(mouse, still_until=0.2)
        self.assertEqual(events, [("click", "left")])

    def test_moving_during_the_hold_never_selects(self):
        mouse = PageMouse()
        _, events = self.run_pinch(mouse, still_until=0.9, wobble=(0.3, 0.9))
        self.assertEqual(events, [("click", "left")])

    def test_a_right_pinch_never_selects(self):
        mouse = PageMouse()
        _, events = self.run_pinch(mouse, finger=12)
        self.assertEqual(events, [("click", "right")])

    def test_a_refused_press_is_not_retried(self):
        mouse = PageMouse(accept=False)
        _, events = self.run_pinch(mouse)
        self.assertEqual(events, [("click", "left"), ("press", 0.5, 0.5)])

    def test_the_press_never_completes_a_double_click(self):
        # With a 0.8 s double-click time, moving at 0.75 s is still too early.
        early = PageMouse(double_click_time=0.8)
        _, events = self.run_pinch(early, still_until=0.75)
        self.assertEqual(events, [("click", "left")])
        late = PageMouse(double_click_time=0.8)
        _, events = self.run_pinch(late, still_until=1.0)
        self.assertEqual([event[0] for event in events], ["click", "press", "up"])

    def test_a_drag_target_keeps_its_own_drag(self):
        mouse = Mouse()  # a caption: drags without a click, as before
        _, events = self.run_pinch(mouse)
        self.assertEqual(events, [("down",), ("up",)])


class FakeUser:
    """A window that applies asynchronous moves only when told to."""

    def __init__(self, applies=True):
        self.window = [100, 100]
        self.queue = []
        self.sent = []
        self.applies = applies

    def GetCursorPos(self, out):
        point = ctypes.cast(out, ctypes.POINTER(wintypes.POINT)).contents
        point.x, point.y = 400, 300
        return True

    def GetWindowRect(self, hwnd, out):
        rect = ctypes.cast(out, ctypes.POINTER(wintypes.RECT)).contents
        rect.left, rect.top, rect.right, rect.bottom = *self.window, self.window[0] + 300, self.window[1] + 200
        return True

    def SetWindowPos(self, hwnd, after, x, y, cx, cy, flags):
        self.sent.append((x, y))
        self.queue.append((x, y))
        return True

    def process(self):
        if self.queue:
            x, y = self.queue.pop(0)
            if self.applies:
                self.window = [x, y]


@unittest.skipUnless(sys.platform == "win32", "Windows window moves")
class WindowMoveTests(unittest.TestCase):
    def mouse(self, user):
        from mouse_win import WindowsMouse

        mouse = WindowsMouse.__new__(WindowsMouse)
        mouse.user = user
        mouse.drag_window, mouse.restore_fraction, mouse.drag_offset = 7, None, (10, 10)
        mouse.window_goal = mouse.window_sent = mouse.window_before = None
        mouse.window_sent_at = 0.0
        mouse.own_drag = mouse.native_down = False
        mouse.last_left = mouse.press_started = None
        return mouse

    def test_a_slow_window_gets_the_newest_position_instead_of_a_queue(self):
        user = FakeUser()
        mouse = self.mouse(user)
        for x in range(200, 260, 10):  # six pointer updates before the window reacts
            mouse._move_window(x, 300)
        self.assertEqual(user.sent, [(190, 290)])
        user.process()
        mouse._move_window(270, 300)
        self.assertEqual(user.sent, [(190, 290), (260, 290)])

    def test_the_last_position_arrives_after_the_pointer_stops(self):
        user = FakeUser()
        mouse = self.mouse(user)
        mouse._move_window(200, 300)
        mouse._move_window(240, 300)
        user.process()
        mouse.settle()
        user.process()
        self.assertEqual(user.window, [230, 290])

    def test_releasing_sends_the_final_position_at_once(self):
        user = FakeUser()
        mouse = self.mouse(user)
        mouse._move_window(200, 300)
        mouse._move_window(240, 300)  # still waiting for the first move
        mouse.left_up()
        self.assertEqual(user.sent[-1], (230, 290))
        self.assertIsNone(mouse.drag_window)

    def test_a_press_for_selecting_happens_only_over_text(self):
        from mouse_win import CursorInfo

        class CursorUser(FakeUser):
            IBEAM, ARROW = 0x10005, 0x10003

            def __init__(self, shape):
                super().__init__()
                self.shape, self.inputs = shape, []

            def GetCursorInfo(self, out):
                info = ctypes.cast(out, ctypes.POINTER(CursorInfo)).contents
                info.flags, info.cursor = 1, self.shape
                return True

            def LoadCursorW(self, instance, name):
                return {32513: self.IBEAM, 32512: self.ARROW}[name.value]

            def SendInput(self, count, inputs, size):
                self.inputs.extend(inputs[i].mouse.flags for i in range(count))
                return count

        for shape, expected in ((CursorUser.IBEAM, True), (CursorUser.ARROW, False)):
            user = CursorUser(shape)
            mouse = self.mouse(user)
            mouse.route_pointer = lambda **_: False
            self.assertIs(mouse.press(), expected)
            self.assertEqual(user.inputs, [mouse.LEFT_DOWN] if expected else [])
            self.assertIs(mouse.native_down, expected)

    def test_a_window_that_ignores_moves_still_gets_updates(self):
        from mouse_win import WindowsMouse

        user = FakeUser(applies=False)
        mouse = self.mouse(user)
        # Clock reads: time of the first send, two checks, time of the second send.
        with patch("mouse_win.time.perf_counter", side_effect=[1.0, 1.01, 1.0 + WindowsMouse.WINDOW_MOVE_WAIT + 0.01, 2.0]):
            mouse._move_window(200, 300)
            user.process()
            mouse._move_window(220, 300)  # waits: the window has not moved
            mouse._move_window(240, 300)  # waited long enough: send anyway
        self.assertEqual(user.sent, [(190, 290), (230, 290)])


if __name__ == "__main__":
    unittest.main()
