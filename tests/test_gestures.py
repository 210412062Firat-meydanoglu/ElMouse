import math
import unittest

from gestures import GestureMouse, Hand


class Mouse:
    def __init__(self):
        self.events = []
        self.cursor = (0.5, 0.5)

    def position(self):
        return self.cursor

    def move(self, *position):
        self.cursor = position
        self.events.append(("move", *position))

    def click(self, button, double=False):
        self.events.append(("click", button))
        if double:
            self.doubles = getattr(self, "doubles", 0) + 1

    def left_down(self, double=False):
        self.events.append(("down",))
        if double:
            self.doubles = getattr(self, "doubles", 0) + 1
        return True

    def can_drag(self):
        return True

    def left_up(self):
        self.events.append(("up",))

    def scroll(self, direction):
        self.events.append(("scroll", direction))


class Pose:
    def palm_is_oblique(self):
        return False

    palm_size = 0.16
    aspect = 4 / 3

    def __init__(self, close=None, fingers=3, palm=(0.5, 0.5), tip=None, strength=None,
                 left_gap=None, depth=None, right_gap=None, right_depth=None, scores=None):
        self.palm = palm
        self.points = [palm] * 21
        self.points[8] = palm if tip is None else tip
        self.fingers = fingers
        self.close = close
        self.strength = (2 if fingers == 2 else 0) if strength is None else strength
        self.left_gap = left_gap
        self.depth = depth
        self.right_gap = right_gap
        self.right_depth = right_depth
        self.scores = scores

    def distance(self, _, tip):
        if tip == 8 and self.left_gap is not None:
            return self.left_gap * self.palm_size
        if tip == 12 and self.right_gap is not None:
            return self.right_gap * self.palm_size
        return 0.040 if self.close == tip else 0.09

    def pinch_distances_3d(self):
        return self.depth, self.right_depth

    def finger_states(self, _scale):
        return tuple(index < self.fingers for index in range(4))

    def finger_straightness(self):
        return self.scores

    index_scroll_pose = staticmethod(Hand.index_scroll_pose)


class GestureTests(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.gesture = GestureMouse(self.mouse, "normal")

    def apply(self, poses):
        for moment, pose in poses:
            self.gesture.update(pose, moment)

    def test_taps_freeze_the_pointer(self):
        open_hand, left, right = Pose(), Pose(8, palm=(0.55, 0.5)), Pose(12, palm=(0.45, 0.5))
        self.apply([(0.00, open_hand), (0.10, left), (0.14, left), (0.19, open_hand),
                    (0.22, right), (0.27, right), (0.31, open_hand)])
        self.assertEqual(self.mouse.events, [("click", "left"), ("click", "right")])

    def test_short_noise_and_pinched_reacquisition_are_ignored(self):
        open_hand, left = Pose(), Pose(8)
        self.apply([(0.00, open_hand), (0.04, left), (0.06, open_hand), (0.40, left),
                    (0.50, left), (0.59, open_hand)])
        self.assertEqual(self.mouse.events, [])

    def test_drag_releases_on_loss_and_on_reset(self):
        for use_reset in (True, False):
            self.setUp()
            self.apply([(0.00, Pose())] + [(i / 100, Pose(8)) for i in range(5, 49, 4)])
            self.gesture.update(Pose(8, palm=(0.55, 0.5)), 0.50)
            if use_reset:
                self.gesture.reset()
            else:
                self.gesture.missing(0.57)
                self.assertTrue(self.gesture.dragging)
                self.gesture.missing(0.75)
                self.assertTrue(self.gesture.dragging)
                self.gesture.missing(0.86)
            self.assertEqual([e for e in self.mouse.events if e[0] != "move"], [("down",), ("up",)])

    def test_drag_moves_with_palm_and_releases(self):
        # A dragged pointer follows the hand's path GestureMouse.DRAG_DELAY behind.
        self.apply([(0.00, Pose())] + [(i / 100, Pose(8)) for i in range(5, 49, 4)] +
                   [(0.50, Pose(8, palm=(0.58, 0.48))), (0.62, Pose(8, palm=(0.58, 0.48))),
                    (0.67, Pose()), (0.73, Pose())])
        self.assertTrue(any(e[0] == "move" for e in self.mouse.events))
        self.assertEqual([e[0] for e in self.mouse.events if e[0] != "move"], ["down", "up"])

    def test_moving_held_middle_pinch_emits_only_one_right_click(self):
        self.apply([(0.00, Pose())] + [(i / 100, Pose(12)) for i in range(5, 49, 4)] +
                   [(0.50, Pose(12, palm=(0.45, 0.425))), (0.55, Pose())])
        self.assertEqual(self.mouse.events, [("click", "right")])
        self.assertEqual(self.mouse.cursor, (0.5, 0.5))

    def test_opening_hand_reanchors_after_repositioning(self):
        self.apply([(0.00, Pose()), (0.04, Pose(palm=(0.55, 0.50)))])
        held = self.mouse.cursor
        self.assertGreater(held[0], 0.5)
        self.apply([(0.08, Pose(fingers=0, palm=(0.65, 0.50))),
                    (0.12, Pose(fingers=0, palm=(0.30, 0.50))),
                    (0.16, Pose(palm=(0.30, 0.5)))])
        self.assertEqual(self.mouse.cursor, held)
        self.apply([(0.20, Pose(palm=(0.34, 0.5)))])
        self.assertGreater(self.mouse.cursor[0], held[0])

    def test_sensitivity_and_small_jitter(self):
        travel = []
        for name in ("slow", "normal", "fast"):
            self.setUp()
            self.gesture.set_sensitivity(name)
            self.apply([(0, Pose()), (0.04, Pose(palm=(0.501, 0.500))),
                        (0.08, Pose(palm=(0.499, 0.500)))])
            self.assertEqual(self.mouse.events, [])
            self.apply([(0.12, Pose(palm=(0.54, 0.5)))])
            travel.append(self.mouse.cursor[0])
        self.assertLess(travel[0], travel[1])
        self.assertLess(travel[1], travel[2])

    def test_moving_single_index_ignores_transient_thumb_overlap(self):
        self.apply([(0.00, Pose(fingers=1, tip=(0.5, 0.4))),
                    (0.04, Pose(fingers=1, tip=(0.54, 0.4))),
                    (0.08, Pose(8, fingers=1)), (0.12, Pose(8, fingers=1)),
                    (0.16, Pose(fingers=1, tip=(0.54, 0.4)))])
        self.assertEqual(self.mouse.cursor, (0.5, 0.5))
        self.assertEqual(self.mouse.events, [])

    def test_index_lock_immediately_cancels_pending_cursor_interpolation(self):
        self.apply([(0.00, Pose()), (0.04, Pose(palm=(0.56, 0.50)))])
        before = self.mouse.cursor
        self.mouse.events.clear()
        for frame in range(1, 10):
            now = 0.04 + frame * 0.033
            self.gesture.update(Pose(fingers=1, tip=(0.5, 0.4 + frame * 0.01)), now)
            self.gesture.advance_pointer(now + 0.01)
        self.assertEqual(self.mouse.cursor, before)
        self.assertEqual(self.mouse.events, [])

    def test_spatial_finger_shape_keeps_lock_with_ambiguous_projection(self):
        scores = (0.94, 0.67, 0.71, 0.68)
        self.apply([(0.00, Pose(fingers=2, strength=0, scores=scores)),
                    (0.04, Pose(fingers=2, strength=0, scores=scores, tip=(0.56, 0.45)))])
        self.assertIsNotNone(self.gesture.index_pose_at)
        self.assertEqual(self.mouse.events, [])

    def test_relaxed_index_pinch_survives_all_fingers_briefly_looking_folded(self):
        self.apply([(0.00, Pose(fingers=1)), (0.04, Pose(fingers=0, left_gap=0.35, depth=0.30)),
                    (0.07, Pose(fingers=0, left_gap=0.42, depth=0.31)), (0.10, Pose(fingers=1))])
        self.assertEqual(self.mouse.events, [("click", "left")])

    def test_one_frame_tap_requires_strong_depth_evidence(self):
        for depth, expected in ((0.24, [("click", "left")]), (None, []), (0.9, [])):
            with self.subTest(depth=depth):
                self.setUp()
                self.apply([(0.00, Pose(fingers=1)), (0.035, Pose(8, fingers=0, depth=depth)),
                            (0.067, Pose(fingers=1))])
                self.assertEqual(self.mouse.events, expected)

    def test_middle_tap_arms_independently_of_a_thumb_close_to_the_index(self):
        self.apply([(0.00, Pose(fingers=1, left_gap=0.34, depth=0.46)),
                    (0.04, Pose(fingers=0, left_gap=0.27, depth=0.41, right_gap=0.26, right_depth=0.24)),
                    (0.07, Pose(fingers=0, right_gap=0.35, right_depth=0.72, left_gap=0.34, depth=0.46))])
        self.assertEqual(self.mouse.events, [("click", "right")])

    def test_folded_middle_finger_near_thumb_does_not_steal_circle_mode(self):
        scores = (0.98, 0.79, 0.77, 0.71)
        resting = Pose(fingers=2, strength=1, scores=scores, right_gap=0.36, right_depth=0.36)
        self.apply([(0.00, Pose())] + [(i / 30, resting) for i in range(1, 12)])
        self.assertIsNone(self.gesture.pinch)
        self.assertIsNotNone(self.gesture.index_pose_at)
        self.assertEqual(self.mouse.events, [])

        pressing = Pose(fingers=2, strength=1, scores=scores, right_gap=0.20, right_depth=0.25)
        self.apply([(0.40, pressing), (0.43, Pose(fingers=1))])
        self.assertEqual(self.mouse.events, [("click", "right")])

    def test_light_index_tap_arms_while_middle_stays_close(self):
        opening = Pose(fingers=1, right_gap=0.31, right_depth=0.49)
        closing = Pose(fingers=0, left_gap=0.43, depth=0.26, right_gap=0.28, right_depth=0.49)
        self.apply([(0.00, opening), (0.05, closing), (0.083, closing), (0.116, opening)])
        self.assertEqual(self.mouse.events, [("click", "left")])

    def test_slow_index_approach_is_not_mistaken_for_the_middle_finger(self):
        self.apply([(0.00, Pose(fingers=1, right_gap=0.35, right_depth=0.48)),
                    (0.12, Pose(fingers=1, left_gap=0.44, depth=0.52)),
                    (0.24, Pose(fingers=1, left_gap=0.43, depth=0.50)),
                    (0.33, Pose(fingers=1, left_gap=0.19, depth=0.39, right_gap=0.21, right_depth=0.50)),
                    (0.40, Pose(fingers=1, left_gap=0.18, depth=0.28, right_gap=0.20, right_depth=0.39)),
                    (0.47, Pose(fingers=1))])
        self.assertEqual(self.mouse.events, [("click", "left")])

    def test_two_nearly_equal_contacts_do_not_guess_a_button(self):
        close = Pose(fingers=2, left_gap=0.27, depth=0.30, right_gap=0.27, right_depth=0.30)
        self.apply([(0.00, Pose()), (0.05, close), (0.083, close), (0.116, Pose())])
        self.assertEqual(self.mouse.events, [])

    def test_a_lost_frame_does_not_arm_an_already_closed_pinch(self):
        self.gesture.update(Pose(fingers=1), 0.0)
        self.gesture.missing(0.04)
        contact = Pose(8, fingers=0, depth=0.24)
        self.apply([(0.07, contact), (0.10, contact), (0.14, Pose(fingers=1))])
        self.assertFalse(any(event[0] == "click" for event in self.mouse.events))

    def test_pointer_interpolates_between_frames_and_freezes_for_a_tap(self):
        self.apply([(0.00, Pose()), (0.04, Pose(palm=(0.56, 0.50)))])
        first = self.mouse.cursor
        self.gesture.advance_pointer(0.05)
        self.assertLess(first[0], self.mouse.cursor[0])
        self.gesture.update(Pose(8), 0.06)
        held = self.mouse.cursor
        self.gesture.advance_pointer(0.07)
        self.assertEqual(self.mouse.cursor, held)

    def trace_circle(self, direction, turns=1, start=0.0, initial_angle=0.0, radius=0.045, scroll_enabled=True):
        samples = round(30 * turns)
        for index in range(samples + 1):
            angle = initial_angle + direction * math.tau * index / 30
            tip = (0.50 + radius * math.cos(angle) / Pose.aspect, 0.44 + radius * math.sin(angle))
            self.gesture.update(Pose(fingers=1, tip=tip), start + index / 40, scroll_enabled)

    def test_clockwise_and_counterclockwise_scroll_without_any_cursor_movement(self):
        for direction in (-1, 1):
            with self.subTest(direction=direction):
                self.setUp()
                self.trace_circle(direction, turns=2, initial_angle=1.0)
                self.assertGreaterEqual(len(self.mouse.events), 4)
                self.assertTrue(all(e == ("scroll", -direction) for e in self.mouse.events))
                self.assertEqual(self.mouse.cursor, (0.5, 0.5))

    def test_circle_reverses_during_same_pose(self):
        self.trace_circle(1)
        before = len(self.mouse.events)
        self.trace_circle(-1, start=0.775)
        self.assertGreater(before, 0)
        self.assertGreater(len(self.mouse.events), before)
        self.assertTrue(all(e == ("scroll", -1) for e in self.mouse.events[:before]))
        self.assertTrue(all(e == ("scroll", 1) for e in self.mouse.events[before:]))

    def test_incomplete_circle_small_tremor_and_own_window_do_not_scroll(self):
        for turns, radius, enabled in ((0.10, 0.05, True), (1, 0.009, True), (1, 0.05, False)):
            with self.subTest(turns=turns, radius=radius, enabled=enabled):
                self.setUp()
                self.trace_circle(1, turns, radius=radius, scroll_enabled=enabled)
                self.assertFalse(self.gesture.circle.active)
                self.assertFalse(any(event[0] == "scroll" for event in self.mouse.events))

    def test_pausing_a_circle_keeps_cursor_locked_until_palm_opens(self):
        self.trace_circle(1)
        steps = list(self.mouse.events)
        self.assertTrue(steps)
        rest = (0.50 + 0.045 / Pose.aspect, 0.44)
        self.apply([(0.775 + i / 40, Pose(fingers=1, tip=rest)) for i in range(12)])
        anchor = self.mouse.cursor
        self.apply([(1.08, Pose(fingers=1, tip=(rest[0] + 0.06, rest[1])))])
        self.assertFalse(self.gesture.circle.active)
        self.assertEqual(self.mouse.cursor, anchor)
        self.apply([(1.12, Pose(fingers=4, palm=(0.35, 0.5)))])
        self.assertEqual(self.mouse.cursor, anchor)
        self.apply([(1.16, Pose(fingers=4, palm=(0.41, 0.5)))])
        self.assertGreater(self.mouse.cursor[0], anchor[0])
        self.assertEqual([e for e in self.mouse.events if e[0] == "scroll"], steps)


    def test_open_palm_translation_remains_pointer_control(self):
        self.apply([(0.00, Pose(fingers=4)),
                    (0.04, Pose(fingers=4, palm=(0.55, 0.53))),
                    (0.08, Pose(fingers=4, palm=(0.58, 0.58)))])
        self.assertGreater(self.mouse.cursor[0], 0.5)
        self.assertTrue(all(event[0] == "move" for event in self.mouse.events))

    def test_certain_pose_over_own_window_remains_pointer_control(self):
        self.gesture.update(Pose(fingers=2), 0.0, scroll_enabled=False)
        self.gesture.update(Pose(fingers=2, palm=(0.54, 0.42)), 0.09, scroll_enabled=False)
        self.gesture.update(Pose(fingers=2, palm=(0.56, 0.38)), 0.13, scroll_enabled=False)
        self.assertEqual([event[0] for event in self.mouse.events], ["move", "move"])


    def test_perspective_overlap_of_four_grouped_fingers_does_not_click(self):
        self.apply([(0.00, Pose(fingers=4)), (0.04, Pose(8, fingers=4)),
                    (0.08, Pose(8, fingers=4)), (0.12, Pose(fingers=4))])
        self.assertTrue(all(event[0] == "move" for event in self.mouse.events))

    def test_open_palm_turn_with_one_finger_occluded_is_not_a_tap(self):
        self.apply([(0.00, Pose(fingers=4)), (0.04, Pose(fingers=3, left_gap=0.15, depth=0.07)),
                    (0.08, Pose(fingers=4))])
        self.assertFalse(any(event[0] == "click" for event in self.mouse.events))

    def test_one_blurry_frame_of_turning_an_open_palm_is_not_a_tap(self):
        self.apply([(0.00, Pose(fingers=4)), (0.033, Pose(fingers=4, left_gap=0.12, depth=0.23)),
                    (0.066, Pose(fingers=2, left_gap=0.22, depth=0.20)), (0.099, Pose(fingers=4))])
        self.assertFalse(any(event[0] == "click" for event in self.mouse.events))


if __name__ == "__main__":
    unittest.main()
