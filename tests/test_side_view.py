import math
import unittest

from gestures import GestureMouse, Hand
from test_gestures import Mouse


def side_hand(side, closure, yaw, *, mirrored=False, world=True, both=False, pointing=False,
              offset=(0.0, 0.0)):
    """Project a metric, 21-joint hand after rotating it toward a side view."""
    joints = [(0.0, 0.0, 0.0)] * 21
    knuckles = ((-0.031, -0.068), (-0.010, -0.077), (0.013, -0.073), (0.034, -0.061))
    selected = 0 if side == "left" else 1
    for finger, (x, y) in enumerate(knuckles):
        start = 5 + 4 * finger
        joints[start] = (x, y, 0.0)
        folded = finger != 0 if pointing else (finger == selected or (both and finger < 2))
        if folded:
            # The tip curls forward of the palm; its PIP joint is still visible.
            tip_x = -0.018 if both and finger < 2 else x
            joints[start + 1:start + 4] = [
                (x, y - 0.033, -0.013), (x, -0.109, -0.039), (tip_x, -0.100, -0.052)]
        else:
            length = (0.071, 0.079, 0.073, 0.054)[finger]
            joints[start + 1:start + 4] = [
                (x, y - length * fraction, -0.005 * fraction) for fraction in (0.45, 0.76, 1.0)]

    # The two tips are already near each other in the side projection when open.
    # The thumb moves towards the chosen tip mostly along the camera's depth axis.
    tip_x = joints[8 if side == "left" else 12][0]
    thumb = (tip_x - (0.056 - 0.049 * closure), -0.095, -0.052)
    root = (-0.030, -0.026, -0.002)
    for joint, fraction in enumerate((0.0, 0.38, 0.72, 1.0), 1):
        joints[joint] = tuple(a + (b - a) * fraction for a, b in zip(root, thumb))

    sine, cosine = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
    sign = -1 if mirrored else 1
    space = tuple((sign * (cosine*x + sine*z), y, -sine*x + cosine*z) for x, y, z in joints)
    aspect = 4 / 3
    image = tuple((0.5 + x * 2.4 / aspect + offset[0], 0.62 + y * 2.4 + offset[1]) for x, y, z in space)
    return Hand(image, aspect, space if world else None)


class SideViewTests(unittest.TestCase):
    def replay(self, hands, *, drag_target=False, thresholds=None, side_pinches=True):
        mouse = Mouse()
        mouse.can_drag = lambda: drag_target
        gesture = GestureMouse(mouse, "normal", side_pinches=side_pinches)
        if thresholds is not None:
            gesture.thresholds = thresholds
        for frame, hand in enumerate(hands):
            if hand is None:
                gesture.missing(frame / 30)
            else:
                gesture.update(hand, frame / 30, assist_enabled=False)
        return [e for e in mouse.events if e[0] != "move"]

    def test_two_depthwise_squeezes_rearm_without_spreading_in_the_image(self):
        cycle = (0, 0, 0.25, 0.7, 1, 1, 1, 1, 0.5, 0, 0, 0)
        for side in ("left", "right"):
            for angle in (65, 80, -65, -80):
                for mirrored in (False, True):
                    with self.subTest(side=side, angle=angle, mirrored=mirrored):
                        frames = (side_hand(side, c, angle, mirrored=mirrored) for c in cycle * 2)
                        self.assertEqual(self.replay(frames), [("click", side)] * 2)

    def test_rotating_a_rigid_hand_and_reacquiring_a_closed_pair_do_not_click(self):
        for side in ("left", "right"):
            with self.subTest(side=side):
                angles = list(range(0, 87, 3))
                rigid = [side_hand(side, 0, a) for a in angles + list(reversed(angles))]
                self.assertEqual(self.replay(rigid), [])
                closed = side_hand(side, 1, 80)
                self.assertEqual(self.replay([closed] * 12 + [None] * 8 + [closed] * 12), [])

    def test_depth_only_motion_requires_a_visible_unique_pair(self):
        cycle = (0, 0, 0.25, 0.7, 1, 1, 1, 1, 0, 0)
        for side in ("left", "right"):
            with self.subTest(side=side):
                self.assertEqual(self.replay(side_hand(side, c, 80, world=False) for c in cycle), [])
                self.assertEqual(self.replay(side_hand(side, c, 80, both=True) for c in cycle), [])

    def test_sideways_drag_releases_with_the_thumb_hidden_behind_the_index(self):
        samples = [(0, 0), (0, 0), (0.5, 0), (1, 0)]
        samples += [(1, i * 0.006) for i in range(14)]
        samples += [(0, 0.078)] * 6
        hands = [side_hand("left", closure, 80, offset=(x, 0)) for closure, x in samples]
        self.assertEqual(self.replay(hands, drag_target=True), [("down",), ("up",)])

    def test_existing_click_profile_still_requires_one_clear_pair(self):
        for side in ("left", "right"):
            for ambiguous in (False, True):
                with self.subTest(side=side, ambiguous=ambiguous):
                    profile = {"left": (0.59, 0.65), "right": (0.62, 0.68)}
                    cycle = (0, 0, 0.3, 0.7, 1, 1, 1, 1, 0, 0)
                    hands = (side_hand(side, c, 80, both=ambiguous) for c in cycle)
                    self.assertEqual(self.replay(hands, thresholds=profile),
                                     [] if ambiguous else [("click", side)])

    def test_failed_second_depth_sample_cannot_confirm_a_side_click(self):
        for side in ("left", "right"):
            opened = side_hand(side, 0, 80)
            closed = side_hand(side, 1, 80)
            without_depth = side_hand(side, 1, 80, world=False)
            ambiguous = side_hand(side, 1, 80, both=True)
            rival = side_hand("right" if side == "left" else "left", 1, 80)
            for label, unreliable in (("no depth", without_depth), ("ambiguous", ambiguous), ("rival", rival)):
                with self.subTest(side=side, sample=label):
                    self.assertEqual(self.replay([opened, opened, closed, unreliable, opened, opened]), [])

    def test_brief_depth_dropout_during_a_closed_pinch_and_between_clicks(self):
        for side in ("left", "right"):
            with self.subTest(side=side):
                opened = side_hand(side, 0, 80)
                closed = side_hand(side, 1, 80)
                without_depth = side_hand(side, 1, 80, world=False)
                frames = [opened, opened, closed, without_depth, closed, closed,
                          closed, without_depth, closed, opened, opened, None,
                          opened, closed, closed, closed]
                self.assertEqual(self.replay(frames), [("click", side)] * 2)

    def test_depth_spike_does_not_rearm_held_squeeze_across_a_dropped_frame(self):
        for side in ("left", "right"):
            with self.subTest(side=side):
                opened = side_hand(side, 0, 80)
                closed = side_hand(side, 1, 80)
                # The visible hand stays closed. The estimator reports a wide
                # pair once on each side of a missing world-coordinate frame.
                spike = Hand(closed.points, closed.aspect, opened.world)
                without_depth = Hand(closed.points, closed.aspect)
                frames = [opened, closed, closed, closed, spike, without_depth,
                          spike, closed, closed, closed, opened, opened]
                self.assertEqual(self.replay(frames), [("click", side)])

    def test_prolonged_depth_loss_releases_drag_once_and_does_not_regrab(self):
        hands = [side_hand("left", 0, 80)] * 2
        hands += [side_hand("left", 1, 80, offset=(0.006 * i, 0)) for i in range(15)]
        held = hands[-1]
        hands += [Hand(held.points, held.aspect)] * 14 + [held] * 8
        self.assertEqual(self.replay(hands, drag_target=True), [("down",), ("up",)])

    def test_disabling_side_pinches_preserves_front_clicks_and_suppresses_depth_only_clicks(self):
        for side in ("left", "right"):
            for angle, expected in ((0, [("click", side)]), (80, [])):
                with self.subTest(side=side, angle=angle):
                    cycle = (0, 0, 0.25, 0.7, 1, 1, 1, 1, 0, 0)
                    hands = (side_hand(side, c, angle) for c in cycle)
                    self.assertEqual(self.replay(hands, side_pinches=False), expected)

    def test_sideways_pointing_arcs_with_the_thumb_by_the_middle_finger(self):
        for direction in (-1, 1):
            hands = []
            for i in range(32):
                angle = direction * i * math.tau / 30
                hands.append(side_hand("right", min(1, i / 4), 75, pointing=True,
                                       offset=(0.045 * math.cos(angle), 0.041 * math.sin(angle))))
            events = self.replay(hands)
            self.assertTrue(events)
            self.assertTrue(all(event == ("scroll", -direction) for event in events), events)
