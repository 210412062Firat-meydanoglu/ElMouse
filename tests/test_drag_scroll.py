import math
import unittest

from gestures import GestureMouse
from test_gestures import Mouse, Pose


class DragAndScrollTests(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.g = GestureMouse(self.mouse, "normal")

    def begin_drag(self):
        self.g.update(Pose(), 0)
        for i in range(1, 10):
            self.g.update(Pose(8, palm=(0.5 + 0.008 * i, 0.5)), i / 30)
        self.assertTrue(self.g.dragging)

    def test_transient_opening_and_lost_frames_do_not_drop_window(self):
        self.begin_drag()
        for t, gap in ((0.34, 0.64), (0.38, 0.26), (0.42, 0.26)):
            self.g.update(Pose(left_gap=gap, palm=(0.53 + t * 0.2, 0.5)), t)
        self.g.missing(0.50)
        self.g.missing(0.64)
        cursor = self.mouse.cursor
        self.g.advance_pointer(0.66)
        self.assertEqual(self.mouse.cursor, cursor)
        self.g.update(Pose(8, palm=(0.67, 0.5)), 0.68)
        self.assertGreater(self.mouse.cursor[0], cursor[0])
        self.g.update(Pose(palm=(0.67, 0.5)), 0.72)
        self.g.update(Pose(palm=(0.67, 0.5)), 0.79)
        self.assertEqual([e for e in self.mouse.events if e[0] != "move"], [("down",), ("up",)])

    def test_loss_or_pause_releases_drag_once(self):
        for pause in (True, False):
            self.setUp()
            self.begin_drag()
            if pause:
                self.g.reset()
            else:
                self.g.missing(0.70)
            self.g.reset()
            self.assertEqual([e for e in self.mouse.events if e[0] != "move"], [("down",), ("up",)])

    def test_drag_refused_on_document_never_drifts_or_turns_into_a_tap(self):
        self.mouse.left_down = lambda: False
        self.g.update(Pose(), 0)
        for i in range(1, 23):
            self.g.update(Pose(8, palm=(0.5 + 0.008 * i, 0.5)), i / 30)
        self.g.update(Pose(), 0.8)
        self.assertEqual(self.mouse.events, [])

    def test_rotating_with_fingertip_overlap_and_pose_flicker(self):
        for sign in (-1, 1):
            for fps in (12, 25, 50):
                with self.subTest(sign=sign, fps=fps):
                    self.setUp()
                    for i in range(2 * fps):
                        t = i / fps
                        angle = sign * math.tau * t
                        tip = (0.5 + 0.038 * math.cos(angle) / Pose.aspect, 0.43 + 0.027 * math.sin(angle))
                        pose = Pose(fingers=1, tip=tip)
                        if t > 0.30:
                            pose.left_gap, pose.depth = 0.20, 0.24
                            if i % 4 == 0:
                                pose.fingers, pose.strength = 2, 2
                        if i == fps:
                            self.g.missing(t)
                        else:
                            self.g.update(pose, t)
                    self.assertGreaterEqual(len(self.mouse.events), 2)
                    self.assertTrue(all(e == ("scroll", -sign) for e in self.mouse.events))
                    self.assertEqual(self.g.scroll_owner, "circle")

    def test_v_swipes_never_arm_a_wheel_or_model_request(self):
        for enabled in (True, False):
            self.setUp()
            for i in range(40):
                pose = Pose(fingers=2, scores=(0.97, 0.96, 0.72, 0.71),
                            palm=(0.5, 0.4 + 0.08 * math.sin(i / 4)))
                self.g.update(pose, i / 30, assist_enabled=enabled)
                self.assertIsNone(self.g.pending_intent)
                self.assertIsNone(self.g.scroll_owner)
            self.assertTrue(all(e[0] == "move" for e in self.mouse.events))

    def test_reversing_scroll_cannot_rearm_a_held_right_click(self):
        self.g.update(Pose(), 0)
        for i in range(1, 18):
            self.g.update(Pose(12, palm=(0.5, 0.5 + i * 0.009)), i / 30)
        self.assertEqual(self.mouse.events, [("click", "right")])
        self.g.reverse_scroll()
        for i in range(18, 26):
            self.g.update(Pose(12, palm=(0.5, 0.5 + i * 0.009)), i / 30)
        self.assertEqual(self.mouse.events, [("click", "right")])

    def test_raising_middle_finger_during_an_arc_suspends_the_wheel(self):
        for start, fingers in enumerate((1, 2, 1)):
            before = len(self.mouse.events)
            for i in range(30):
                angle = math.tau * i / 30
                tip = (0.5 + 0.044 * math.cos(angle), 0.45 + 0.044 * math.sin(angle))
                self.g.update(Pose(fingers=fingers, tip=tip), start + i / 30)
            self.assertEqual(len(self.mouse.events) > before, fingers == 1)
        self.assertTrue(all(e == ("scroll", -1) for e in self.mouse.events))
