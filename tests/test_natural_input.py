import math
import random
import unittest

from gestures import GestureMouse, PinchHint
from test_gestures import Mouse, Pose


def pinch_pose(side, gap, depth):
    gaps = dict(left_gap=0.90, depth=0.86, right_gap=0.90, right_depth=0.86)
    near, far = ("left_gap", "depth") if side == "left" else ("right_gap", "right_depth")
    gaps.update({near: gap, far: depth})
    return Pose(fingers=4, **gaps)


class NaturalInputTests(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.g = GestureMouse(self.mouse, "normal")

    def test_light_squeeze_from_open_palm_at_different_frame_rates(self):
        for side in ("left", "right"):
            for fps in (15, 24, 30, 60):
                with self.subTest(side=side, fps=fps):
                    self.setUp()
                    for i, (gap, depth) in enumerate(((0.90, 0.86), (0.72, 0.71), (0.55, 0.60),
                                                      (0.48, 0.53), (0.47, 0.52), (0.64, 0.63),
                                                      (0.78, 0.79), (0.90, 0.86))):
                        self.g.update(pinch_pose(side, gap, depth), i / fps)
                    self.assertEqual(self.mouse.events, [("click", side)])

    def test_lingering_pinch_still_clicks_once(self):
        for side in ("left", "right"):
            self.setUp()
            self.g.update(pinch_pose(side, 0.9, 0.86), 0)
            for i in range(1, 24):
                self.g.update(pinch_pose(side, 0.41, 0.37), i / 30)
            self.g.update(pinch_pose(side, 0.8, 0.78), 0.81)
            self.assertEqual(self.mouse.events, [("click", side)])

    def test_compact_rest_pose_can_arm_and_release_without_spreading_fingers(self):
        for side in ("left", "right"):
            self.setUp()
            for frame, (gap, depth) in enumerate(((0.44, 0.49), (0.43, 0.49), (0.44, 0.50),
                                                  (0.43, 0.50), (0.26, 0.29), (0.24, 0.28),
                                                  (0.40, 0.45), (0.43, 0.49))):
                pose = pinch_pose(side, gap, depth)
                pose.fingers = 3
                self.g.update(pose, frame / 30)
            self.assertEqual(self.mouse.events, [("click", side)])

    def test_rotating_a_flat_palm_narrows_both_gaps_without_clicking(self):
        for i,(index,middle,depth,other) in enumerate((
                (1.06,1.26,0.83,0.99), (0.92,1.05,0.73,0.84), (0.78,0.87,0.64,0.72),
                (0.49,0.62,0.56,0.74), (0.35,0.25,0.49,0.60), (0.36,0.22,0.49,0.60),
                (0.42,0.36,0.73,0.97), (0.61,0.58,0.72,0.93))):
            self.g.update(Pose(fingers=4, left_gap=index, right_gap=middle, depth=depth,
                               right_depth=other, scores=(0.97, 0.98, 0.99, 0.99)), i/30)
        self.assertFalse(any(e[0] != "move" for e in self.mouse.events))

    def test_model_confirmation_needs_a_live_approach_then_release(self):
        for side in ("left", "right"):
            for interruption in ("none", "released", "lost", "switched"):
                with self.subTest(side=side, interruption=interruption):
                    self.setUp()
                    opened = pinch_pose(side, 0.90, 0.88)
                    weak = pinch_pose(side, 0.55, 0.61)
                    self.g.update(opened, 0)
                    self.g.update(weak, 0.06)
                    hint = self.g.pending_intent
                    self.assertIsInstance(hint, PinchHint)
                    self.g.update(weak, 0.12)
                    if interruption == "lost":
                        self.g.missing(0.14)
                    elif interruption == "released":
                        self.g.update(opened, 0.14)
                    elif interruption == "switched":
                        self.g.target_changed()
                    self.assertEqual(self.g.confirm_intent(hint, 0.14), interruption == "none")
                    self.assertEqual(self.mouse.events, [])
                    self.g.update(opened, 0.18)
                    self.assertEqual(self.mouse.events, [("click", side)] if interruption == "none" else [])

    def test_rough_partial_ellipses_in_both_directions_and_at_different_sizes(self):
        for sign in (-1, 1):
            for fps in (15, 30, 60):
                for scale in (0.10, 0.22):
                    with self.subTest(sign=sign, fps=fps, scale=scale):
                        self.setUp()
                        rng = random.Random(15)
                        for i in range(round(0.49 * fps) + 1):
                            angle = sign * math.radians(135) * i / round(0.49 * fps) + 0.42
                            x = 0.50 + scale * (0.36 * math.cos(angle) + rng.uniform(-0.005, 0.005)) / Pose.aspect
                            y = 0.43 + scale * (0.27 * math.sin(angle) + rng.uniform(-0.005, 0.005))
                            p = Pose(fingers=1, tip=(x, y))
                            p.palm_size = scale
                            self.g.update(p, i / fps)
                        self.assertTrue(self.mouse.events)
                        self.assertTrue(all(e == ("scroll", -sign) for e in self.mouse.events))

    def test_straight_strokes_corners_and_retracing_do_not_scroll(self):
        for mode in ("stroke", "corner", "backtrack", "tremor"):
            self.setUp()
            rng = random.Random(18)
            for i in range(48):
                x, y = 0.4, 0.4
                if mode == "corner":
                    x += min(i, 20) * 0.003
                    y += max(0, i - 20) * 0.003
                elif mode == "backtrack":
                    x += (20 - abs(20 - i)) * 0.003
                elif mode == "stroke":
                    x += i * 0.003
                    y += i * 0.002
                x += rng.uniform(-0.0007, 0.0007)
                y += rng.uniform(-0.0007, 0.0007)
                self.g.update(Pose(fingers=1, tip=(x, y)), i / 30)
            self.assertEqual(self.mouse.events, [], mode)
