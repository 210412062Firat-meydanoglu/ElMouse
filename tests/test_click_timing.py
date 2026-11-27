import math
import unittest

from gestures import GestureMouse
from test_gestures import Mouse, Pose
from test_natural_input import pinch_pose


class ClickTimingTests(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.mouse.can_drag = lambda: False
        self.g = GestureMouse(self.mouse, "normal")

    def test_page_click_before_release(self):
        for side in ("left", "right"):
            with self.subTest(side=side):
                self.setUp()
                self.g.update(pinch_pose(side, 0.90, 0.86), 0)
                for frame in range(1, 4):
                    self.g.update(pinch_pose(side, 0.32, 0.37), frame / 30)
                self.assertEqual(self.mouse.events, [("click", side)])
                self.g.target_changed()  # opening a menu can change the hit window
                for i in range(4, 22):
                    self.g.update(pinch_pose(side, 0.34, 0.37), i / 30)
                self.g.update(pinch_pose(side, 0.90, 0.86), 0.75)
                self.assertEqual(self.mouse.events, [("click", side)])

    def test_missing_frame_during_squeeze_and_rapid_second_click(self):
        for side in ("left", "right"):
            with self.subTest(side=side):
                self.setUp()
                opened = pinch_pose(side, 0.90, 0.86)
                closed = pinch_pose(side, 0.41, 0.45)
                for i, hand in enumerate((opened, closed, None, closed, opened, closed, closed, opened)):
                    if hand is None:
                        self.g.missing(i / 30)
                    else:
                        self.g.update(hand, i / 30)
                self.assertEqual(self.mouse.events, [("click", side)] * 2)

    def test_quick_light_squeeze_without_model(self):
        for side in ("left", "right"):
            with self.subTest(side=side):
                self.setUp()
                for i, (gap, depth) in enumerate(((0.94, 0.93), (0.74, 0.75), (0.55, 0.58),
                                                  (0.54, 0.58), (0.55, 0.58), (0.85, 0.80))):
                    self.g.update(pinch_pose(side, gap, depth), i / 30, assist_enabled=False)
                self.assertEqual(self.mouse.events, [("click", side)])

    def test_overlap_before_first_wheel_step(self):
        for side in ("left", "right"):
            for sign in (1, -1):
                with self.subTest(side=side, sign=sign):
                    self.setUp()
                    self.g.update(Pose(fingers=3), 0)
                    for i in range(34):
                        a = sign * math.tau * i / 36
                        p = Pose(fingers=1, tip=(0.52 + 0.04 * math.cos(a), 0.46 + 0.035 * math.sin(a)),
                                 scores=(0.97, 0.69, 0.71, 0.69))
                        if 1 <= i <= 4:
                            if side == "left":
                                p.left_gap, p.depth = 0.22, 0.32
                            else:
                                p.right_gap, p.right_depth = 0.22, 0.32
                        self.g.update(p, (i + 1) / 30)
                    self.assertTrue(self.mouse.events)
                    self.assertTrue(all(e == ("scroll", -sign) for e in self.mouse.events), self.mouse.events)
