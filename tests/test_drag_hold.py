"""A window drag must survive a loosening hold and depth jumps.

While a window moved, the user's thumb-index gap wandered up to about 0.45 and
the estimated 3D gap jumped to 0.68. The old release rules dropped 6 of 9
drags in a recording; each was regrabbed 0.24-0.37 s later, so the window
stuttered.
"""
import unittest

from gestures import GestureMouse
from test_gestures import Mouse, Pose

STRAIGHT = (0.89, 0.96, 0.97, 0.95)


def hold(gap, depth, x):
    return Pose(fingers=3, left_gap=gap, depth=depth, right_gap=1.40, right_depth=1.20,
                palm=(x, 0.5), scores=STRAIGHT)


class DragHoldTests(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.gesture = GestureMouse(self.mouse, "normal")

    def play(self, frames):
        for i, pose in enumerate(frames):
            self.gesture.update(pose, i / 30, assist_enabled=False)
        return [event[0] for event in self.mouse.events if event[0] != "move"]

    def grab(self):
        frames = [hold(1.30, 1.00, 0.50)] * 4
        frames += [hold(0.20, 0.25, 0.50 + 0.008 * i) for i in range(1, 12)]
        return frames

    def test_a_loosening_hold_and_depth_jumps_keep_the_window(self):
        frames = self.grab()
        x = 0.59
        for gap, depth in ((0.31, 0.24), (0.36, 0.36), (0.18, 0.27), (0.35, 0.30), (0.37, 0.36),
                           (0.41, 0.30), (0.28, 0.30), (0.39, 0.48), (0.34, 0.68), (0.32, 0.59),
                           (0.40, 0.50), (0.43, 0.54), (0.48, 0.64), (0.36, 0.53), (0.22, 0.37)):
            x += 0.006
            frames.append(hold(gap, depth, x))
        self.assertEqual(self.play(frames), ["down"])
        self.assertTrue(self.gesture.dragging)

    def test_a_single_frame_spike_does_not_drop_the_window(self):
        frames = self.grab() + [hold(0.20, 0.30, 0.60), hold(0.94, 0.80, 0.61), hold(0.34, 0.32, 0.62),
                                hold(0.21, 0.28, 0.63)]
        self.assertEqual(self.play(frames), ["down"])

    def test_opening_the_fingers_still_drops_the_window(self):
        frames = self.grab() + [hold(0.54, 0.44, 0.60), hold(0.57, 0.47, 0.60), hold(0.60, 0.47, 0.60),
                                hold(1.20, 0.90, 0.60)]
        self.assertEqual(self.play(frames), ["down", "up"])
        self.assertFalse(self.gesture.dragging)


if __name__ == "__main__":
    unittest.main()
