"""Copy (thumb on the bent ring finger) and paste (thumb on the bent little finger) poses.

The synthetic hand follows the measurements of a user's photos of the two
poses: the thumb tip touches the folded fingertip (0.06-0.12 palm sizes in
the image, 0.09-0.21 in depth) and the other three fingers are straight. In
a recorded test the user mostly touched the tip briefly, like a click, often
with the finger bent at its knuckle only.
"""
import ctypes
import math
import sys
import unittest
from unittest.mock import Mock

from gestures import GestureMouse, Hand
from test_gestures import Mouse

KNUCKLES = ((-0.031, -0.068), (-0.010, -0.077), (0.013, -0.073), (0.034, -0.061))
LENGTHS = (0.071, 0.079, 0.073, 0.054)


def pose_hand(folded=None, thumb_on=None, palm=(0.5, 0.62), thumb_gap=0.006, knuckle=None, thumb_shift=(0.0, 0.0)):
    """A front-facing right hand; `folded` finger (0-3) curls into the palm.

    `knuckle` bends that finger 55 degrees at its knuckle only, the finger
    itself staying straight. With thumb_on set, the thumb tip rests on that
    finger's tip (thumb_gap metres in front of it, moved by thumb_shift);
    otherwise the thumb points out to the side.
    """
    joints = [(0.0, 0.0, 0.0)] * 21
    for finger, (x, y) in enumerate(KNUCKLES):
        start = 5 + 4 * finger
        joints[start] = (x, y, 0.0)
        length = LENGTHS[finger]
        if finger == folded:
            joints[start + 1:start + 4] = [(x, y - 0.030, -0.012), (x, y - 0.022, -0.032), (x, y - 0.004, -0.030)]
        elif finger == knuckle:
            c, s = math.cos(math.radians(55)), math.sin(math.radians(55))
            joints[start + 1:start + 4] = [(x, y - length * f * c, -length * f * s) for f in (0.45, 0.76, 1.0)]
        else:
            joints[start + 1:start + 4] = [(x, y - length * f, 0.0) for f in (0.45, 0.76, 1.0)]
    if thumb_on is None:
        tip = (-0.075, -0.045, -0.005)
    else:
        target = joints[8 + 4 * thumb_on]
        tip = (target[0] + thumb_shift[0], target[1] + thumb_shift[1], target[2] - thumb_gap)
    root = (-0.022, -0.018, 0.0)
    for joint, fraction in enumerate((0.0, 0.40, 0.72, 1.0), 1):
        joints[joint] = tuple(a + (b - a) * fraction for a, b in zip(root, tip))
    aspect = 4 / 3
    image = tuple((palm[0] + x * 2.4 / aspect, palm[1] + y * 2.4) for x, y, _ in joints)
    return Hand(image, aspect, tuple(joints))


class ShortcutMouse(Mouse):
    def __init__(self):
        super().__init__()
        self.shortcuts = []

    def shortcut(self, name):
        self.shortcuts.append(name)


class ShortcutPoseTests(unittest.TestCase):
    def play(self, hands, shortcuts=True, start=0.0):
        mouse = ShortcutMouse()
        mouse.can_drag = lambda: False
        gesture = GestureMouse(mouse, "normal", shortcuts=shortcuts)
        for i, hand in enumerate(hands):
            gesture.update(hand, start + i / 30, assist_enabled=False)
        return mouse, gesture

    def test_the_model_matches_the_photos(self):
        for finger, tip in ((2, 16), (3, 20)):
            hand = pose_hand(folded=finger, thumb_on=finger)
            scale = hand.palm_size
            self.assertLessEqual(hand.distance(4, tip) / scale, 0.12)
            states = hand.finger_states(scale)
            self.assertFalse(states[finger])
            self.assertTrue(all(states[k] for k in range(4) if k != finger))

    def test_holding_each_pose_sends_its_shortcut_once(self):
        for finger, name in ((2, "copy"), (3, "paste")):
            with self.subTest(name=name):
                hands = [pose_hand()] * 5 + [pose_hand(folded=finger, thumb_on=finger)] * 36  # 1.2 s
                mouse, gesture = self.play(hands)
                self.assertEqual(mouse.shortcuts, [name])
                self.assertEqual(gesture.mode, "Kopyalandı" if name == "copy" else "Yapıştırıldı")
                self.assertEqual([e for e in mouse.events if e[0] != "move"], [])  # no click

    def test_a_short_touch_like_a_click_sends_the_shortcut(self):
        # Recorded touches lasted 0.13-0.33 s (5-11 frames).
        for finger, name in ((2, "copy"), (3, "paste")):
            with self.subTest(name=name):
                hands = [pose_hand()] * 5 + [pose_hand(folded=finger, thumb_on=finger)] * 5 + [pose_hand()] * 10
                mouse, _ = self.play(hands)
                self.assertEqual(mouse.shortcuts, [name])

    def test_a_passing_contact_sends_nothing(self):
        hands = [pose_hand()] * 5 + [pose_hand(folded=2, thumb_on=2)] * 3 + [pose_hand()] * 10  # 0.07 s
        mouse, _ = self.play(hands)
        self.assertEqual(mouse.shortcuts, [])

    def test_a_finger_bent_at_its_knuckle_only_counts(self):
        # In the recording the little finger often stayed straight and only
        # tilted toward the palm; its tip was 1.3-1.6 palm sizes from the wrist.
        hand = pose_hand(knuckle=3, thumb_on=3)
        scale = hand.palm_size
        self.assertTrue(hand.finger_states(scale)[3])  # it still looks extended
        self.assertGreater(hand.distance(0, 20) / scale, 1.30)
        mouse, _ = self.play([pose_hand()] * 5 + [hand] * 8)
        self.assertEqual(mouse.shortcuts, ["paste"])

    def test_a_hovering_thumb_does_not_send_again(self):
        copy, open_hand = pose_hand(folded=2, thumb_on=2), pose_hand()
        hover = pose_hand(folded=2, thumb_on=2, thumb_shift=(-0.032, 0.0))  # 0.45 palm sizes off the tip
        mouse, gesture = self.play([open_hand] * 5 + [copy] * 6 + [hover] * 12 + [copy] * 6)
        self.assertEqual(mouse.shortcuts, ["copy"])
        mouse, _ = self.play([open_hand] * 5 + [copy] * 6 + [open_hand] * 12 + [copy] * 6)
        self.assertEqual(mouse.shortcuts, ["copy", "copy"])

    def test_a_moving_hand_never_completes_the_hold(self):
        hands = [pose_hand()] * 5
        hands += [pose_hand(folded=3, thumb_on=3, palm=(0.3 + 0.012 * i, 0.62)) for i in range(36)]
        mouse, _ = self.play(hands)
        self.assertEqual(mouse.shortcuts, [])

    def test_releasing_the_pose_allows_the_next_one(self):
        copy, paste, open_hand = pose_hand(folded=2, thumb_on=2), pose_hand(folded=3, thumb_on=3), pose_hand()
        hands = [open_hand] * 5 + [copy] * 15 + [open_hand] * 12 + [copy] * 15 + [paste] * 15
        mouse, _ = self.play(hands)
        self.assertEqual(mouse.shortcuts, ["copy", "copy", "paste"])

    def test_a_folded_finger_without_the_thumb_on_it_is_no_pose(self):
        hands = [pose_hand()] * 5 + [pose_hand(folded=2)] * 30 + [pose_hand(folded=3)] * 30
        mouse, _ = self.play(hands)
        self.assertEqual(mouse.shortcuts, [])

    def test_the_thumb_must_touch_in_depth_as_well(self):
        # 6 cm in front of the tip: 0.84 palm sizes in depth.
        hands = [pose_hand()] * 5 + [pose_hand(folded=2, thumb_on=2, thumb_gap=0.060)] * 30
        mouse, _ = self.play(hands)
        self.assertEqual(mouse.shortcuts, [])

    def test_the_pointer_waits_while_a_pose_is_held(self):
        hands = [pose_hand(palm=(0.5, 0.62))] * 10
        hands += [pose_hand(folded=3, thumb_on=3, palm=(0.5 + 0.002 * i, 0.62)) for i in range(20)]
        mouse, _ = self.play(hands)
        moves_during_pose = [e for e in mouse.events[-20:] if e[0] == "move"]
        self.assertEqual(moves_during_pose, [])
        self.assertEqual(mouse.shortcuts, ["paste"])

    def test_shortcuts_can_be_switched_off(self):
        hands = [pose_hand()] * 5 + [pose_hand(folded=2, thumb_on=2)] * 30
        mouse, _ = self.play(hands, shortcuts=False)
        self.assertEqual(mouse.shortcuts, [])


@unittest.skipUnless(sys.platform == "win32", "Windows keyboard input")
class ShortcutKeyTests(unittest.TestCase):
    def make(self, accepted=None):
        from mouse_win import WindowsMouse

        mouse = WindowsMouse(lambda **kwargs: False)
        sent = []

        def send_input(count, inputs, size):
            self.assertEqual(size, 40)
            sent.extend((inputs[i].kind, inputs[i].keyboard.vk, inputs[i].keyboard.flags) for i in range(count))
            return count if accepted is None else accepted

        mouse.user = Mock(wraps=mouse.user)
        mouse.user.SendInput = send_input
        mouse.user.MapVirtualKeyW = lambda key, kind: 0
        return mouse, sent

    def test_copy_and_paste_press_and_release_ctrl_around_the_letter(self):
        for name, letter in (("copy", 0x43), ("paste", 0x56)):
            with self.subTest(name=name):
                mouse, sent = self.make()
                mouse.shortcut(name)
                self.assertEqual(sent, [(1, 0x11, 0), (1, letter, 0), (1, letter, 2), (1, 0x11, 2)])

    def test_a_refused_shortcut_releases_the_keys_and_reports_it(self):
        mouse, sent = self.make(accepted=2)
        with self.assertRaises(OSError):
            mouse.shortcut("paste")
        self.assertEqual(sent[-2:], [(1, 0x56, 2), (1, 0x11, 2)])

    def test_the_input_structure_keeps_its_size(self):
        from mouse_win import Input

        self.assertEqual(ctypes.sizeof(Input), 40)


if __name__ == "__main__":
    unittest.main()
