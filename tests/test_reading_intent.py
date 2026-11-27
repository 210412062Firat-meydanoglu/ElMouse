from types import SimpleNamespace
import unittest
from unittest.mock import patch

from threading import Event
import time

from reading_intent import HandCheck, ReadingIntent
from gestures import PinchHint


class ReadingIntentTests(unittest.TestCase):
    def setUp(self):
        self.assist = ReadingIntent(object())
        self.target = 1101
        self.hint = PinchHint("left", 3.0)
        self.key = (self.assist.generation, self.target, self.hint)

    def resolve(self, accepted, sample_time, now, target):
        self.assist.offered = self.key
        self.assist.results.put(((self.key, sample_time), accepted, False))
        frame = SimpleNamespace(captured_at=now)
        self.assist.observe(frame)
        return self.assist.consider(target, self.hint, frame)

    def test_confirmation_is_current_and_one_shot(self):
        self.assertTrue(self.resolve(True, 5.0, 5.2, self.target))
        self.assertFalse(self.assist.consider(self.target, self.hint, SimpleNamespace(captured_at=5.3)))

    def test_rejects_other_poses(self):
        self.assertFalse(self.resolve(False, 5.0, 5.2, self.target))

    def test_rejects_delayed_predictions(self):
        self.assertFalse(self.resolve(True, 5.0, 6.0, self.target))

    def test_rejects_response_for_old_application_window(self):
        self.assertFalse(self.resolve(True, 5.0, 5.2, 1102))

    def test_clear_invalidates_in_flight_requests(self):
        self.assist.clear()
        self.assertFalse(self.resolve(True, 5.0, 5.2, self.target))


    def test_model_confirms_pinch_shape_only_and_cannot_choose_a_button(self):
        frame = SimpleNamespace(image=object(), hand=object())
        for label, expected in (("MIDDLE_PINCH", True), ("POINT", False), ("OTHER", False),
                                ("TWO_FINGERS", False)):
            self.assist.model = SimpleNamespace(analyze=lambda jpeg: (label, 12))
            request = ((self.assist.generation, self.target, PinchHint("left", 3.0)), 3.1)
            with patch("reading_intent.hand_jpeg", return_value=b"local-hand") as crop:
                self.assist._query(request, frame)
            crop.assert_called_once_with(frame.image, frame.hand)
            self.assertEqual(self.assist.results.get_nowait(), (request, expected, False))

    def test_model_priming_is_asynchronous_and_only_requested_once(self):
        self.assist.model = SimpleNamespace(warm=lambda _: None)
        with patch("reading_intent.Thread") as thread:
            self.assist.warm()
            self.assist.warm()
            thread.assert_called_once()
            thread.return_value.start.assert_called_once()


class HandCheckTests(unittest.TestCase):
    def checker(self, reply=(False, 40), ready=True, enabled=True):
        def check_hand(jpeg):
            self.release.wait(2)
            if isinstance(reply, Exception):
                raise reply
            self.sent.append(jpeg)
            return reply

        self.sent = []
        self.release = Event()
        self.release.set()
        model = SimpleNamespace(check_hand=check_hand, ready=ready)
        intent = ReadingIntent(model)
        intent.enabled = enabled
        return HandCheck(intent)

    def wait_for(self, check, key, now=1.0):
        for _ in range(200):
            answer = check.answer(key, now)
            if answer is not None or check.pending is None:
                return answer
            time.sleep(0.005)
        self.fail("no answer")

    def test_the_model_sees_the_hand_crop_and_its_answer_is_kept(self):
        check = self.checker((False, 40))
        self.release.clear()  # the model is still thinking about q1
        with patch("reading_intent.hand_jpeg", return_value=b"crop") as crop:
            self.assertTrue(check.ask("q1", "image", "hand", 1.0))
            self.assertFalse(check.ask("q2", "image", "hand", 1.0))  # one question at a time
            self.release.set()
            self.assertIs(self.wait_for(check, "q1"), False)
        crop.assert_called_once_with("image", "hand")
        self.assertEqual(self.sent, [b"crop"])
        self.assertEqual(check.rejected_at, 1.0)
        self.assertIsNone(check.pending)
        self.assertIsNone(check.answer("other", 1.1))

    def test_a_hand_answer_is_not_reported_as_a_rejection(self):
        check = self.checker((True, 40))
        with patch("reading_intent.hand_jpeg", return_value=b"crop"):
            check.ask("q1", "image", "hand", 1.0)
            self.assertIs(self.wait_for(check, "q1"), True)
        self.assertIsNone(check.rejected_at)

    def test_no_question_while_switched_off_or_loading(self):
        self.assertFalse(self.checker(enabled=False).ask("q", "image", "hand", 1.0))
        self.assertFalse(self.checker(ready=False).ask("q", "image", "hand", 1.0))

    def test_a_failing_model_is_left_alone_for_a_while(self):
        check = self.checker(RuntimeError("down"))
        with patch("reading_intent.hand_jpeg", return_value=b"crop"):
            check.ask("q1", "image", "hand", 1.0)
            self.assertIsNone(self.wait_for(check, "q1"))
            self.assertFalse(check.ask("q2", "image", "hand", 2.0))
            self.assertTrue(check.ask("q3", "image", "hand", 1.0 + HandCheck.FAILURE_PAUSE + 0.1))

    def test_old_answers_are_dropped(self):
        check = self.checker()
        for index in range(40):
            check.results.put((index, True))
        check.answer(0, 1.0)
        self.assertLessEqual(len(check.answers), 16)
        self.assertIs(check.answer(39, 1.0), True)


if __name__ == "__main__":
    unittest.main()
