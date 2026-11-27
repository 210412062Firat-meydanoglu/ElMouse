"""Side-view clicks and free-drag presses, with values from recorded sessions.

Each frame lists (2D gap, estimated 3D gap) for the thumb-index pair and the
thumb-middle pair, in palm sizes, as measured in the recordings.
"""
import unittest

from gestures import GestureMouse
from test_gestures import Mouse, Pose
from test_side_overlap import OPEN, PRESS, frame


class SideRecallTests(unittest.TestCase):
    def play(self, frames, **options):
        mouse = Mouse()
        mouse.can_drag = lambda: False
        gesture = GestureMouse(mouse, "normal", **options)
        for i, pose in enumerate(frames):
            gesture.update(pose, i / 30, assist_enabled=False)
        return [event for event in mouse.events if event[0] == "click"]

    # Session 2, side left clicks: the tips covered each other in the image
    # (0.10) while the 3D estimate stayed at 0.82-0.87 for this pair against
    # 1.21-1.27 for the other. Neither the overlap rule (3D <= 0.72) nor the
    # covered rule (3D tie within 0.30) accepted these, and 14 of 27 were lost.
    FIRST = [frame((0.83, 1.10), (1.43, 1.47), OPEN)] * 8 + [
        frame((0.67, 1.01), (1.37, 1.41), OPEN), frame((0.22, 0.82), (1.23, 1.25), PRESS),
        frame((0.10, 0.82), (1.15, 1.21), PRESS), frame((0.11, 0.87), (1.14, 1.24), PRESS),
        frame((0.21, 0.83), (1.25, 1.27), PRESS), frame((0.35, 0.86), (1.34, 1.30), OPEN),
        frame((0.44, 0.92), (1.39, 1.38), OPEN)] + [frame((0.49, 0.91), (1.42, 1.36), OPEN)] * 2
    # The next click of the same series reopened only to 0.49 while the
    # thumb's path narrowed the other pair from 1.42 to 1.23 in the image.
    SECOND = [frame((0.44, 0.86), (1.39, 1.32), OPEN), frame((0.15, 0.82), (1.26, 1.24), PRESS),
              frame((0.11, 0.85), (1.23, 1.24), PRESS), frame((0.13, 0.84), (1.25, 1.26), PRESS),
              frame((0.25, 0.82), (1.36, 1.31), PRESS), frame((0.40, 0.83), (1.48, 1.36), OPEN)] + [
        frame((0.49, 0.91), (1.42, 1.36), OPEN)] * 4

    def test_covered_side_click_with_depth_favoring_the_pair(self):
        self.assertEqual(self.play(self.FIRST), [("click", "left")])

    def test_quick_repeated_side_clicks_with_a_partial_reopening(self):
        self.assertEqual(self.play(self.FIRST + self.SECOND), [("click", "left")] * 2)

    def test_side_rules_stay_off_without_side_pinches(self):
        self.assertEqual(self.play(self.FIRST + self.SECOND, side_pinches=False), [])

    def test_depth_favoring_the_other_pair_is_still_no_covered_click(self):
        # Same image, but the 3D estimate puts the thumb next to the middle tip.
        swapped = [frame((g1, 1.25), (g2, 0.80), scores) for g1, g2, scores in
                   ((0.83, 1.43, OPEN), (0.67, 1.37, OPEN), (0.22, 1.23, PRESS), (0.10, 1.15, PRESS),
                    (0.11, 1.14, PRESS), (0.21, 1.25, PRESS), (0.49, 1.42, OPEN), (0.49, 1.42, OPEN))]
        self.assertEqual(self.play([swapped[0]] * 8 + swapped[1:]), [])

    def test_side_right_click_confirmed_while_the_index_gap_dips(self):
        # Session 4: on the confirming frame the index pair narrowed to 0.45 in
        # the image (the index lies next to the middle finger in a side view).
        frames = [frame((1.19, 1.32), (0.70, 1.41), OPEN), frame((1.22, 1.37), (0.69, 1.45), OPEN)] * 4
        frames += [frame((1.20, 1.31), (0.48, 1.32), OPEN), frame((1.21, 1.29), (0.57, 1.33), OPEN),
                   frame((1.01, 1.28), (0.15, 1.25), PRESS), frame((0.45, 1.09), (0.21, 1.20), PRESS),
                   frame((1.00, 1.32), (0.15, 1.28), PRESS), frame((0.70, 1.17), (0.20, 1.21), PRESS)]
        frames += [frame((1.10, 1.35), (0.15, 1.32), PRESS)] * 3
        frames += [frame((1.19, 1.32), (0.70, 1.41), OPEN)] * 4
        self.assertEqual(self.play(frames), [("click", "right")])

    def test_one_uncertain_frame_before_contact_keeps_the_click(self):
        # Session 2: an overlapping side press read 0.75 in 3D for one frame.
        # Three fingers were extended in this side view.
        values = [((0.35, 0.82), (1.49, 1.37), OPEN), ((0.38, 0.81), (1.49, 1.36), OPEN)] * 4
        values += [((0.25, 0.78), (1.40, 1.30), OPEN), ((0.13, 0.69), (1.30, 1.18), PRESS),
                   ((0.13, 0.75), (1.31, 1.23), PRESS), ((0.15, 0.70), (1.34, 1.22), PRESS),
                   ((0.27, 0.73), (1.40, 1.29), PRESS), ((0.37, 0.78), (1.49, 1.35), OPEN)]
        values += [((0.49, 0.84), (1.49, 1.39), OPEN)] * 4
        frames = [frame(index, middle, scores, fingers=3) for index, middle, scores in values]
        self.assertEqual(self.play(frames), [("click", "left")])
        # Dropping the press on its first frame without contact lost this click.
        original = GestureMouse.NEAR_MISS_TIME
        try:
            GestureMouse.NEAR_MISS_TIME = 0.0
            self.assertEqual(self.play(frames), [])
        finally:
            GestureMouse.NEAR_MISS_TIME = original


class FreeDragDeadZoneTests(unittest.TestCase):
    def simulate(self, palms):
        mouse = Mouse()
        mouse.direct_press_available = lambda: True
        gesture = GestureMouse(mouse, "normal")
        poses = [Pose(palm=(0.5, 0.5))] * 2 + [Pose(8, palm=palm) for palm in palms]
        poses += [Pose(palm=palms[-1])] * 4
        for i, pose in enumerate(poses):
            gesture.update(pose, i / 30, assist_enabled=False)
            gesture.advance_pointer(i / 30 + 0.016)
        return mouse.events

    def test_click_jitter_does_not_drag_while_the_button_is_down(self):
        # The palm drifted up to 0.21 palm sizes in 95 % of recorded clicks.
        drift = [(0.5 + 0.003 * i, 0.5 + 0.002 * i) for i in range(8)]  # 0.21 palm sizes
        events = self.simulate(drift)
        self.assertEqual([e for e in events if e[0] != "move"], [("down",), ("up",)])
        down, up = events.index(("down",)), events.index(("up",))
        self.assertFalse([e for e in events[down:up] if e[0] == "move"])

    def test_a_deliberate_move_drags_from_the_press_point(self):
        path = [(0.5 + 0.012 * i, 0.5) for i in range(12)]  # 1.0 palm sizes
        events = self.simulate(path)
        self.assertEqual([e for e in events if e[0] != "move"], [("down",), ("up",)])
        down, up = events.index(("down",)), events.index(("up",))
        moves = [e[1:] for e in events[down:up] if e[0] == "move"]
        self.assertTrue(moves)
        # No catch-up jump: the first step stays near where the button went down.
        self.assertLess(abs(moves[0][0] - 0.5), 0.01)
        self.assertGreater(moves[-1][0], 0.53)


if __name__ == "__main__":
    unittest.main()
