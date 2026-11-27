"""Closing the hand into a fist must not click.

The joint distances below follow a recorded session in which an open hand
closed into a fist in about 0.15 s (before pointing to scroll). The thumb
lands on the curled index finger, which looked like a fast index pinch.
"""
import unittest

from gestures import GestureMouse
from test_gestures import Mouse, Pose

OPEN = (0.92, 0.95, 0.97, 0.92)


def frame(fingers, index, middle, scores):
    (left_gap, depth), (right_gap, right_depth) = index, middle
    return Pose(fingers=fingers, left_gap=left_gap, depth=depth, right_gap=right_gap,
                right_depth=right_depth, scores=scores)


class FistGuardTests(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.mouse.can_drag = lambda: False
        self.gesture = GestureMouse(self.mouse, "normal")

    def play(self, frames, start=0.0):
        for i, pose in enumerate(frames):
            self.gesture.update(pose, start + i / 30, assist_enabled=False)
        return [event for event in self.mouse.events if event[0] == "click"]

    def test_closing_an_open_hand_into_a_fist_does_not_click(self):
        frames = [frame(4, (1.37, 0.87), (1.70, 1.16), OPEN)] * 6
        frames += [frame(4, (0.98, 0.69), (1.20, 0.91), (0.89, 0.85, 0.90, 0.85)),
                   frame(0, (0.57, 0.37), (0.73, 0.50), (0.76, 0.67, 0.75, 0.72)),
                   frame(0, (0.51, 0.33), (0.70, 0.48), (0.73, 0.65, 0.74, 0.69)),
                   frame(0, (0.39, 0.24), (0.61, 0.39), (0.66, 0.48, 0.58, 0.52))]
        frames += [frame(0, (0.12, 0.36), (0.32, 0.53), (0.45, 0.34, 0.38, 0.39))] * 30
        frames += [frame(4, (1.33, 0.98), (1.75, 1.10), OPEN)] * 4
        self.assertEqual(self.play(frames), [])

    def test_thumb_settling_onto_the_curled_index_after_the_fist_does_not_click(self):
        # The fingers curl first. The thumb slides onto the index 0.3-0.45 s later.
        frames = [frame(4, (1.70, 1.45), (2.08, 1.48), OPEN)] * 10
        frames += [frame(0, (1.15, 1.32), (1.29, 1.20), (0.72, 0.69, 0.76, 0.72)),
                   frame(0, (0.82, 0.84), (1.06, 1.00), (0.59, 0.45, 0.51, 0.56)),
                   frame(0, (0.84, 0.89), (1.09, 1.00), (0.61, 0.49, 0.54, 0.54)),
                   frame(0, (0.73, 0.73), (1.00, 0.95), (0.48, 0.29, 0.39, 0.45)),
                   frame(0, (0.77, 0.75), (1.03, 0.95), (0.48, 0.33, 0.44, 0.47)),
                   frame(0, (0.74, 0.79), (0.99, 0.95), (0.41, 0.25, 0.34, 0.42)),
                   frame(0, (0.69, 0.68), (0.90, 0.90), (0.30, 0.19, 0.28, 0.42)),
                   frame(0, (0.53, 0.56), (0.72, 0.80), (0.28, 0.20, 0.28, 0.40)),
                   frame(0, (0.52, 0.55), (0.70, 0.80), (0.27, 0.19, 0.28, 0.38)),
                   frame(0, (0.44, 0.53), (0.61, 0.75), (0.27, 0.19, 0.28, 0.41))]
        frames += [frame(0, (0.37, 0.48), (0.52, 0.70), (0.32, 0.22, 0.28, 0.38))] * 10
        frames += [frame(0, (0.29, 0.39), (0.42, 0.62), (0.30, 0.20, 0.28, 0.38))] * 10
        self.assertEqual(self.play(frames), [])

    def test_a_pinch_with_straight_other_fingers_still_clicks(self):
        pinch = (0.84, 0.98, 0.99, 0.96)
        frames = [frame(4, (1.30, 0.95), (1.70, 1.15), OPEN)] * 4
        frames += [frame(3, (0.60, 0.55), (1.30, 1.05), pinch), frame(3, (0.30, 0.25), (1.28, 1.05), pinch),
                   frame(3, (0.20, 0.18), (1.27, 1.04), pinch), frame(3, (0.19, 0.17), (1.27, 1.04), pinch)]
        frames += [frame(4, (1.20, 0.95), (1.65, 1.12), OPEN)] * 4
        self.assertEqual(self.play(frames), [("click", "left")])

    def test_relaxed_other_fingers_are_not_mistaken_for_a_fist(self):
        relaxed = (0.80, 0.80, 0.76, 0.78)
        frames = [frame(3, (1.10, 0.90), (1.40, 1.10), relaxed)] * 4
        frames += [frame(3, (0.60, 0.55), (1.10, 1.00), relaxed), frame(3, (0.30, 0.25), (1.05, 0.98), relaxed),
                   frame(3, (0.20, 0.18), (1.05, 0.98), relaxed), frame(3, (0.19, 0.17), (1.05, 0.98), relaxed)]
        frames += [frame(3, (1.10, 0.90), (1.40, 1.10), relaxed)] * 4
        self.assertEqual(self.play(frames), [("click", "left")])

    def test_right_pinch_with_the_index_kept_straight_still_clicks(self):
        pinch = (0.97, 0.80, 0.97, 0.95)
        frames = [frame(4, (1.40, 1.00), (1.60, 1.10), OPEN)] * 4
        frames += [frame(4, (1.30, 1.00), (0.60, 0.55), pinch), frame(4, (1.28, 1.00), (0.25, 0.20), pinch),
                   frame(4, (1.28, 1.00), (0.14, 0.12), pinch), frame(4, (1.28, 1.00), (0.13, 0.12), pinch)]
        frames += [frame(4, (1.40, 1.00), (1.60, 1.10), OPEN)] * 4
        self.assertEqual(self.play(frames), [("click", "right")])

    def test_fist_shape_history_is_cleared_with_the_hand(self):
        self.play([frame(0, (0.9, 0.9), (1.2, 1.2), (0.3, 0.2, 0.3, 0.4))] * 3)
        self.assertTrue(self.gesture.forming_fist(0, 0.07))
        self.gesture.reset()
        self.assertFalse(self.gesture.forming_fist(0, 0.07))


if __name__ == "__main__":
    unittest.main()
