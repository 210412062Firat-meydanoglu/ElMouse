"""Straightening the index out of a fist must not scroll by itself.

The tip of a finger that straightens swings along an arc around its knuckle.
In a recorded session that arc alone produced a wheel step 0.08 s after the
scroll pose appeared, although no circle was drawn.
"""
import math
import unittest

from gestures import GestureMouse
from test_gestures import Mouse, Pose

FIST = (0.36, 0.26, 0.34, 0.35)
POINT = (0.98, 0.40, 0.50, 0.54)


def pose(tip, scores, fingers):
    return Pose(fingers=fingers, tip=tip, scores=scores)


class ScrollEntryTests(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.gesture = GestureMouse(self.mouse, "normal")
        self.now = 0.0

    def play(self, frames, fps=30):
        for frame in frames:
            self.gesture.update(frame, self.now)
            self.now += 1 / fps

    def scrolls(self):
        return [event for event in self.mouse.events if event[0] == "scroll"]

    def unfold(self):
        # Fist held, then the index straightens: its tip sweeps up and around.
        frames = [pose((0.62, 0.55), FIST, 0)] * 10
        sweep = [(0.62, 0.53), (0.60, 0.48), (0.585, 0.43), (0.59, 0.39), (0.61, 0.36), (0.635, 0.35)]
        straightness = (0.55, 0.74, 0.90, 0.96, 0.98, 0.98)
        for tip, index in zip(sweep, straightness):
            frames.append(pose(tip, (index,) + FIST[1:], 1 if index >= 0.9 else 0))
        frames += [pose((0.64, 0.35), POINT, 1)] * 3
        return frames

    def test_straightening_the_index_out_of_a_fist_does_not_scroll(self):
        self.play(self.unfold())
        self.assertEqual(self.scrolls(), [])

    def test_a_circle_drawn_after_straightening_still_scrolls(self):
        self.play(self.unfold())
        centre, radius = (0.64, 0.40), 0.045
        circle = []
        for i in range(46):
            angle = -math.pi / 2 + math.tau * i / 30
            circle.append(pose((centre[0] + radius * math.cos(angle) / Pose.aspect,
                                centre[1] + radius * math.sin(angle)), POINT, 1))
        self.play(circle)
        self.assertTrue(self.scrolls())
        self.assertTrue(all(event == ("scroll", -1) for event in self.scrolls()), self.scrolls())

    def test_index_unfolding_window_expires(self):
        self.play([pose((0.6, 0.5), FIST, 0)] * 3)
        self.assertTrue(self.gesture.index_unfolding(self.now))
        self.assertFalse(self.gesture.index_unfolding(self.now + GestureMouse.UNFOLD_WINDOW + 0.05))


if __name__ == "__main__":
    unittest.main()
