import math
import unittest

from gestures import GestureMouse
from test_gestures import Mouse, Pose
from test_natural_input import pinch_pose


class PinchTransitionTests(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.mouse.can_drag = lambda: False
        self.gesture = GestureMouse(self.mouse, "normal")

    def sample(self, side, observations):
        for index, (gap, depth) in enumerate(observations):
            hand = pinch_pose(side, gap, depth)
            hand.fingers = 3
            self.gesture.update(hand, index / 30)

    def test_projection_glitch_during_one_squeeze_does_not_double_click(self):
        for side in ("left", "right"):
            with self.subTest(side=side):
                self.setUp()
                self.sample(side, [(0.90, 0.84), (0.25, 0.28), (0.25, 0.28),
                                   (0.72, 0.31), (0.25, 0.28), (0.25, 0.28), (0.90, 0.84)])
                self.assertEqual(self.mouse.events, [("click", side)])

    def test_two_compact_squeezes_with_a_short_release(self):
        for side in ("left", "right"):
            with self.subTest(side=side):
                self.setUp()
                self.sample(side, [(0.90, 0.86), (0.25, 0.28), (0.25, 0.28),
                                   (0.44, 0.48), (0.44, 0.48),
                                   (0.25, 0.28), (0.25, 0.28), (0.90, 0.86)])
                self.assertEqual(self.mouse.events, [("click", side)] * 2)

    def test_one_ambiguous_frame_while_entering_arc_does_not_commit_a_click(self):
        for side in ("left", "right"):
            for sign in (-1, 1):
                with self.subTest(side=side, sign=sign):
                    self.setUp()
                    self.gesture.update(Pose(fingers=3), 0)
                    for i in range(31):
                        angle = sign * math.tau * i / 30
                        hand = pinch_pose(side, 0.25, 0.29)
                        hand.points[8] = (0.50 + 0.04 * math.cos(angle),
                                          0.45 + 0.037 * math.sin(angle))
                        hand.fingers = 3 if i == 0 else 1
                        hand.scores = None if i == 0 else (0.97, 0.68, 0.69, 0.67)
                        self.gesture.update(hand, (i + 1) / 30)
                    self.assertTrue(self.mouse.events)
                    self.assertTrue(all(e == ("scroll", -sign) for e in self.mouse.events),
                                    self.mouse.events)
