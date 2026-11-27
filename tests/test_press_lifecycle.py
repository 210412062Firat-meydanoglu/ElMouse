import unittest

from gestures import GestureMouse
from test_gestures import Mouse, Pose
from test_side_overlap import OPEN, PRESS, frame


def left(gap, depth, x=0.5):
    return Pose(fingers=3, left_gap=gap, depth=depth, right_gap=1.1,
                right_depth=1.0, palm=(x, 0.5))


class PressLifecycleTests(unittest.TestCase):
    def simulate(self, observations, *, draggable=False, side_pinches=True, direct=False):
        mouse = Mouse()
        mouse.can_drag = lambda: draggable
        mouse.direct_press_available = lambda: direct
        gesture = GestureMouse(mouse, "normal", side_pinches=side_pinches)
        for index, pose in enumerate(observations):
            if pose is None:
                gesture.missing(index / 30)
            else:
                gesture.update(pose, index / 30, assist_enabled=False)
        return gesture, [event for event in mouse.events if event[0] != "move"]

    def test_light_drag_stays_down_until_the_gap_actually_increases(self):
        poses = [left(0.94, 0.92)] * 3
        poses += [left(0.54, 0.56, 0.5 + i * 0.004) for i in range(24)]
        gesture, events = self.simulate(poses, draggable=True)
        self.assertEqual(events, [("down",)])
        self.assertTrue(gesture.dragging)
        gesture, events = self.simulate(poses + [left(0.78, 0.73, 0.596)] * 5, draggable=True)
        self.assertEqual(events, [("down",), ("up",)])

    def test_uncertain_second_sample_cannot_freeze_the_pointer(self):
        samples = [left(0.95, 0.92), left(0.32, 0.30)]
        samples += [left(0.39, 0.66, 0.5 + i * 0.005) for i in range(20)]
        gesture, events = self.simulate(samples)
        self.assertIsNone(gesture.pinch)
        self.assertGreater(gesture.mouse.cursor[0], 0.54)
        self.assertEqual(events, [])

    def test_missing_observation_breaks_release_evidence(self):
        opened, closed, spike = left(0.91, 0.84), left(0.25, 0.28), left(0.44, 0.49)
        _, events = self.simulate([opened, closed, closed, spike, None, spike, closed, closed, opened])
        self.assertEqual(events, [("click", "left")])

    def test_covered_and_overlap_candidates_require_unique_pair_on_confirmation(self):
        opened = frame((1.10, 0.98), (0.94, 1.00), OPEN)
        for depth in (0.70, 1.00):
            with self.subTest(depth=depth):
                contact = frame((1.05, 1.03), (0.12, depth), PRESS)
                both_close = frame((0.11, 0.31), (0.12, depth), PRESS)
                _, events = self.simulate([opened, opened, contact, both_close, opened])
                self.assertEqual(events, [])
                _, disabled = self.simulate([opened, contact, contact, opened], side_pinches=False)
                self.assertEqual(disabled, [])

    def test_two_quick_taps_on_draggable_target_remain_two_clicks(self):
        for side in ("left", "right"):
            with self.subTest(side=side):
                opened = frame((1.05, 1.0), (1.03, 1.04), OPEN)
                pairs = ((0.22, 0.25), (1.03, 1.04))
                closed = frame(*(pairs if side == "left" else reversed(pairs)), PRESS)
                _, events = self.simulate([opened, closed, closed, opened, closed, closed, opened],
                                          draggable=True)
                self.assertEqual(events, [("click", side), ("click", side)])

    def test_two_quick_free_drag_taps_make_a_double_click_without_moving(self):
        opened = left(0.90, 0.86)
        closed = left(0.24, 0.29)
        jitter = left(0.24, 0.29, x=0.501)
        gesture, events = self.simulate([opened, closed, jitter, opened, closed, jitter, opened], direct=True)
        # The first tap is a native press and release; the second waits for
        # its release and then goes out as the second click of a double.
        self.assertEqual(events, [("down",), ("up",), ("click", "left")])
        self.assertEqual(gesture.mouse.doubles, 1)
        self.assertEqual(gesture.mouse.events, events)
        self.assertEqual(gesture.mode, "Çift tık")
