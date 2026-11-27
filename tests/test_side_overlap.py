"""Side-view pinches whose estimated 3D gap stays high at contact.

The values follow a recorded session: with the hand turned sideways the thumb
and middle fingertip covered each other in the image (gap 0.06-0.13) while the
estimated 3D gap stayed at 0.60-0.71. Seven of seventeen right clicks were lost.
"""
import unittest

from gestures import GestureMouse
from test_gestures import Mouse, Pose

OPEN = (0.93, 0.93, 0.95, 0.93)
PRESS = (0.93, 0.84, 0.95, 0.95)


def frame(index, middle, scores, fingers=4):
    (left_gap, depth), (right_gap, right_depth) = index, middle
    return Pose(fingers=fingers, left_gap=left_gap, depth=depth, right_gap=right_gap,
                right_depth=right_depth, scores=scores)


class SideOverlapTests(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.mouse.can_drag = lambda: False
        self.gesture = GestureMouse(self.mouse, "normal")

    def play(self, frames):
        for i, pose in enumerate(frames):
            self.gesture.update(pose, i / 30, assist_enabled=False)
        return [event for event in self.mouse.events if event[0] == "click"]

    def test_covered_tips_with_high_estimated_depth_click_once(self):
        frames = [frame((1.28, 1.08), (0.69, 1.00), OPEN)] * 8
        frames += [frame((1.10, 0.84), (0.32, 0.62), PRESS), frame((1.06, 0.84), (0.07, 0.63), PRESS)]
        frames += [frame((1.07, 0.86), (0.07, 0.64), PRESS)] * 8
        frames += [frame((1.23, 1.04), (0.48, 0.88), OPEN), frame((1.26, 1.12), (0.54, 1.02), OPEN)]
        frames += [frame((1.28, 1.10), (0.69, 1.01), OPEN)] * 6
        self.assertEqual(self.play(frames), [("click", "right")])

    def test_estimated_depth_up_to_the_limit_still_clicks(self):
        frames = [frame((1.16, 0.95), (1.05, 1.05), OPEN)] * 8
        frames += [frame((1.14, 0.94), (0.40, 0.80), PRESS), frame((1.13, 0.93), (0.07, 0.71), PRESS)]
        frames += [frame((1.13, 0.93), (0.07, 0.71), PRESS)] * 6
        frames += [frame((1.16, 0.95), (1.05, 1.05), OPEN)] * 6
        self.assertEqual(self.play(frames), [("click", "right")])

    def test_slow_drift_onto_the_thumb_is_not_a_click(self):
        frames = [frame((1.10, 0.90), (0.30, 0.68), OPEN)] * 8
        frames += [frame((1.10, 0.90), (0.30 - i * 0.02, 0.66), OPEN) for i in range(1, 12)]
        frames += [frame((1.10, 0.90), (0.08, 0.66), OPEN)] * 8
        self.assertEqual(self.play(frames), [])

    def test_covered_tips_need_the_other_pair_clearly_apart(self):
        frames = [frame((0.80, 0.75), (0.70, 1.00), OPEN)] * 8
        frames += [frame((0.55, 0.70), (0.30, 0.66), PRESS), frame((0.45, 0.68), (0.07, 0.64), PRESS)]
        frames += [frame((0.45, 0.68), (0.07, 0.64), PRESS)] * 8
        frames += [frame((0.80, 0.75), (0.70, 1.00), OPEN)] * 6
        self.assertEqual(self.play(frames), [])

    def test_covered_tips_are_not_a_click_when_the_depth_clearly_disagrees(self):
        # The image shows the middle tip covered, but the 3D estimate puts the
        # thumb far from it and close to the index finger instead.
        frames = [frame((1.16, 0.60), (1.05, 1.10), OPEN)] * 8
        frames += [frame((1.14, 0.57), (0.40, 1.00), PRESS), frame((1.13, 0.55), (0.07, 0.95), PRESS)]
        frames += [frame((1.13, 0.55), (0.07, 0.95), PRESS)] * 6
        frames += [frame((1.16, 0.60), (1.05, 1.10), OPEN)] * 6
        self.assertEqual(self.play(frames), [])

    def test_covered_tips_with_an_uninformative_depth_estimate_click(self):
        # Recorded side presses: both pairs about 1.0 apart in 3D, the middle
        # tip covered in the image and the index tip far away.
        frames = [frame((1.05, 1.02), (0.62, 1.05), OPEN, fingers=4)] * 8
        frames += [frame((1.05, 1.02), (0.40, 1.03), PRESS), frame((1.05, 1.02), (0.13, 1.02), PRESS)]
        frames += [frame((1.05, 1.02), (0.12, 1.02), PRESS)] * 6
        frames += [frame((1.05, 1.02), (0.62, 1.05), OPEN, fingers=4)] * 6
        self.assertEqual(self.play(frames), [("click", "right")])

    def test_covered_tips_need_a_selective_approach(self):
        # Both pairs move together (the hand turns), so the image is not enough.
        frames = [frame((1.45, 1.02), (0.62, 1.05), OPEN)] * 8
        frames += [frame((1.20, 1.02), (0.40, 1.03), PRESS), frame((0.95, 1.02), (0.13, 1.02), PRESS)]
        frames += [frame((0.95, 1.02), (0.12, 1.02), PRESS)] * 6
        frames += [frame((1.45, 1.02), (0.62, 1.05), OPEN)] * 6
        self.assertEqual(self.play(frames), [])


if __name__ == "__main__":
    unittest.main()
