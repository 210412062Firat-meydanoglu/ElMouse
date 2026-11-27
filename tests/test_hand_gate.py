"""A background object detected as a hand must not take over the pointer."""
from types import SimpleNamespace
import unittest

from tracking import HandGate


def hand(size, palm=(0.6, 0.5)):
    return SimpleNamespace(palm_size=size, palm=palm)


class FakeVerifier:
    """Answers each question after `delay` seconds with the next reply.

    A reply of None stands for a failed request: no answer, no longer waiting,
    and like HandCheck no further questions for a while. Questions without a
    reply stay unanswered.
    """

    def __init__(self, replies=(), delay=0.1, usable=True):
        self.replies, self.delay, self.usable = list(replies), delay, usable
        self.asked = []

    def ask(self, key, image, hand, now):
        if not self.usable:
            return False
        self.asked.append((key, now))
        return True

    def _state(self, key, now):
        for index, (asked, when) in enumerate(self.asked):
            if asked == key:
                if index >= len(self.replies) or now - when < self.delay:
                    return "waiting", None
                if self.replies[index] is None:
                    self.usable = False  # failure pause
                return "done", self.replies[index]
        return "unknown", None

    def answer(self, key, now):
        self.now = now
        return self._state(key, now)[1]

    def waiting(self, key):
        return self._state(key, self.now)[0] == "waiting"


class HandGateTests(unittest.TestCase):
    def feed(self, gate, size, start, seconds, fps=30):
        results = []
        for i in range(round(seconds * fps)):
            t = start + i / fps
            results.append((t, gate.admit(None if size is None else hand(size), t)))
        return results

    def use(self, gate, start=0.0):
        # The user's hand: palm about 0.22, in view for ten seconds.
        self.feed(gate, 0.22, start, 10)
        self.feed(gate, None, start + 10, 1)

    def test_a_new_hand_waits_a_moment_before_it_moves_the_pointer(self):
        gate = HandGate()
        results = self.feed(gate, 0.22, 0.0, 0.5)
        first = next(t for t, ok in results if ok)
        self.assertGreaterEqual(first, HandGate.ACQUIRE - 1e-9)
        self.assertLess(first, HandGate.ACQUIRE + 0.05)

    def test_flickering_detections_never_take_over(self):
        gate = HandGate()
        admitted = []
        for i in range(300):  # one detected frame in four, as a flickering false hand
            t = i / 30
            admitted.append(gate.admit(hand(0.11) if i % 4 == 0 else None, t))
        self.assertFalse(any(admitted))

    def test_a_brief_dropout_does_not_delay_the_hand_again(self):
        gate = HandGate()
        self.feed(gate, 0.22, 0.0, 1)
        self.feed(gate, None, 1.0, 0.1)  # shorter than ABSENCE
        self.assertTrue(gate.admit(hand(0.22), 1.12))

    def test_a_held_drag_keeps_the_same_hand_through_a_brief_loss(self):
        for palm, delay, expected in (
            ((0.61, 0.5), 0.26, True),
            ((0.20, 0.5), 0.26, False),
            ((0.61, 0.5), 0.36, False),
        ):
            with self.subTest(palm=palm, delay=delay):
                gate = HandGate()
                self.feed(gate, 0.22, 0.0, 1)
                last = gate.last_seen
                self.assertFalse(gate.admit(None, last + 0.23, holding_drag=True))
                self.assertEqual(gate.admit(hand(0.22, palm), last + delay, holding_drag=True), expected)

    def test_a_much_smaller_newcomer_is_ignored_after_the_user_hand(self):
        gate = HandGate()
        self.use(gate)
        results = self.feed(gate, 0.11, 11.0, 3)  # the pillow
        self.assertFalse(any(ok for _, ok in results))
        results = self.feed(gate, 0.20, 14.0, 0.5)  # the user's hand returns
        self.assertTrue(any(ok for _, ok in results))

    def test_a_hand_in_use_may_move_farther_away(self):
        gate = HandGate()
        self.use(gate)
        self.feed(gate, 0.22, 11.0, 1)
        sizes = [0.22 - 0.01 * i for i in range(13)]  # backs off to 0.10 while in use
        self.assertTrue(all(gate.admit(hand(size), 12.0 + i / 30) for i, size in enumerate(sizes)))

    def test_without_history_a_small_hand_is_accepted(self):
        gate = HandGate()
        results = self.feed(gate, 0.10, 0.0, 0.5)
        self.assertTrue(any(ok for _, ok in results))

    def test_the_size_reference_expires(self):
        gate = HandGate()
        self.use(gate)
        later = 11.0 + HandGate.MEMORY + 1
        results = self.feed(gate, 0.11, later, 0.5)
        self.assertTrue(any(ok for _, ok in results))

    def test_the_tracker_hopping_to_another_object_starts_a_new_check(self):
        gate = HandGate()
        self.feed(gate, 0.22, 0.0, 1)
        # The palm moves 0.40 in one frame: about 1.8 palm sizes.
        self.assertFalse(gate.admit(hand(0.22, (0.2, 0.5)), 1.0))
        results = [(1.0 + i / 30, gate.admit(hand(0.22, (0.2, 0.5)), 1.0 + i / 30)) for i in range(1, 15)]
        first = next(t for t, ok in results if ok)
        self.assertAlmostEqual(first - 1.0, HandGate.ACQUIRE, delta=0.04)

    def test_fast_real_hand_motion_is_not_a_hop(self):
        gate = HandGate()
        self.feed(gate, 0.22, 0.0, 1)
        # 0.57 palm sizes per frame was the fastest motion in the recordings.
        step = 0.57 * 0.22
        palms = [(0.6 - step * (i + 1), 0.5) for i in range(4)]
        self.assertTrue(all(gate.admit(hand(0.22, palm), 1.0 + i / 30) for i, palm in enumerate(palms)))


class HandGateModelTests(unittest.TestCase):
    """The local model double-checks a newcomer during the short wait."""

    def run_gate(self, verifier, seconds=1.5, size=0.22, start=0.0):
        gate = HandGate(verifier)
        results = []
        for i in range(round(seconds * 30)):
            t = start + i / 30
            results.append((t, gate.admit(hand(size), t, image="frame")))
        return gate, results

    @staticmethod
    def first(results):
        return next((t for t, ok in results if ok), None)

    def test_a_confirmed_hand_is_admitted_after_the_usual_wait(self):
        verifier = FakeVerifier([True], delay=0.12)
        _, results = self.run_gate(verifier)
        self.assertAlmostEqual(self.first(results), HandGate.ACQUIRE, delta=0.04)
        self.assertEqual(len(verifier.asked), 1)
        self.assertEqual(verifier.asked[0][1], 0.0)  # asked on the first frame

    def test_model_can_reacquire_the_same_hand_at_a_greater_distance(self):
        gate = HandGate(FakeVerifier([True, True]))
        for i in range(240):
            self.assertIsInstance(gate.admit(hand(0.22), i / 30, "frame"), bool)
        for i in range(10):
            gate.admit(None, 8 + i / 30)
        admitted = [gate.admit(hand(0.10), 8.4 + i / 30, "frame") for i in range(25)]
        self.assertTrue(admitted[-1])

    def test_interrupted_candidate_cannot_lend_its_answer_to_the_next_object(self):
        verifier = FakeVerifier([True, False], delay=0.05)
        gate = HandGate(verifier)
        for i in range(4):
            self.assertFalse(gate.admit(hand(0.22), i/30, "frame"))
        gate.admit(None, 4/30)
        for i in range(5, 26):
            self.assertFalse(gate.admit(hand(0.22), i/30, "frame"))
        self.assertEqual(len(verifier.asked), 2)

    def test_an_object_the_model_rejects_never_moves_the_pointer(self):
        verifier = FakeVerifier([False, False, False], delay=0.1)
        _, results = self.run_gate(verifier, seconds=3.0)
        self.assertIsNone(self.first(results))
        # Asked again about once per RECHECK, not on every frame.
        self.assertEqual(len(verifier.asked), 3)

    def test_a_real_hand_the_model_misjudged_is_admitted_after_a_recheck(self):
        verifier = FakeVerifier([False, True], delay=0.1)
        _, results = self.run_gate(verifier, seconds=2.0)
        first = self.first(results)
        self.assertGreater(first, HandGate.RECHECK)
        self.assertLess(first, HandGate.RECHECK + HandGate.ACQUIRE + 0.1)

    def test_a_slow_model_never_delays_a_new_hand(self):
        # Answers took 0.21-0.35 s in a recorded session (GPU waking up).
        verifier = FakeVerifier([True], delay=0.35)
        _, results = self.run_gate(verifier)
        self.assertAlmostEqual(self.first(results), HandGate.ACQUIRE, delta=0.04)

    def test_without_a_usable_model_the_joints_decide_as_before(self):
        verifier = FakeVerifier(usable=False)
        _, results = self.run_gate(verifier)
        self.assertAlmostEqual(self.first(results), HandGate.ACQUIRE, delta=0.04)

    def test_a_rejection_just_after_the_wait_takes_the_object_back_for_good(self):
        verifier = FakeVerifier([False, False, False], delay=0.35)
        _, results = self.run_gate(verifier, seconds=3.0)
        admitted = [t for t, ok in results if ok]
        self.assertTrue(admitted)
        # Only the short stretch until the late answer, never again at a recheck.
        self.assertLess(max(admitted), HandGate.ACQUIRE + 0.2)
        self.assertEqual(len(verifier.asked), 3)

    def test_a_rejection_long_after_the_wait_does_not_take_a_hand_in_use(self):
        verifier = FakeVerifier([False], delay=HandGate.REVOKE_WINDOW + 0.2)
        _, results = self.run_gate(verifier, seconds=2.0)
        first = self.first(results)
        self.assertAlmostEqual(first, HandGate.ACQUIRE, delta=0.04)
        self.assertTrue(all(ok for t, ok in results if t >= first))

    def test_a_failed_question_leaves_the_decision_to_the_joints(self):
        verifier = FakeVerifier([None], delay=0.1)
        _, results = self.run_gate(verifier)
        self.assertAlmostEqual(self.first(results), HandGate.ACQUIRE, delta=0.04)

    def test_a_failed_recheck_after_a_rejection_does_not_lock_the_hand_out(self):
        verifier = FakeVerifier([False, None], delay=0.1)
        gate, results = self.run_gate(verifier, seconds=2.5)
        first = self.first(results)
        self.assertIsNotNone(first)
        self.assertGreater(first, HandGate.RECHECK)

    def test_switching_the_model_off_lifts_an_earlier_rejection(self):
        verifier = FakeVerifier([False], delay=0.1)
        gate, results = self.run_gate(verifier, seconds=0.6)
        self.assertIsNone(self.first(results))
        verifier.usable = False
        later = [(t, gate.admit(hand(0.22), t, image="frame")) for t in (0.6 + i / 30 for i in range(45))]
        self.assertIsNotNone(self.first(later))

    def test_each_new_appearance_is_checked_again(self):
        verifier = FakeVerifier([True, True], delay=0.05)
        gate, _ = self.run_gate(verifier, seconds=1.0)
        for i in range(12):  # 0.4 s out of view
            gate.admit(None, 1.0 + i / 30)
        for i in range(10):
            gate.admit(hand(0.22), 1.4 + i / 30, image="frame")
        self.assertEqual(len(verifier.asked), 2)
        self.assertNotEqual(verifier.asked[0][0], verifier.asked[1][0])


if __name__ == "__main__":
    unittest.main()
