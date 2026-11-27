from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from lfm import LABELS, LocalLFM, ServerStatusError, label_grammar, parse_label
from reading_intent import ReadingIntent
from vision import Camera


class CameraBackendTests(unittest.TestCase):
    def open_with(self, backend="auto", opened=(True,)):
        states = iter(opened)
        with patch("vision.cv2.VideoCapture") as capture:
            device = capture.return_value
            device.isOpened.side_effect = lambda: next(states)
            device.read.return_value = (True, np.zeros((4, 4, 3), np.uint8))
            Camera(0, Path("model.task"), True, backend)._open()
        return [call.args[1] for call in capture.call_args_list]

    def test_auto_tries_media_foundation_before_directshow(self):
        self.assertEqual(self.open_with(), [cv2.CAP_MSMF])
        self.assertEqual(self.open_with(opened=(False, True)), [cv2.CAP_MSMF, cv2.CAP_DSHOW])

    def test_explicit_backend_is_the_only_one_tried(self):
        self.assertEqual(self.open_with("dshow"), [cv2.CAP_DSHOW])
        with self.assertRaises(OSError):
            self.open_with("msmf", opened=(False,))

    def test_media_foundation_without_a_first_frame_falls_back_to_directshow(self):
        replies = {cv2.CAP_MSMF: (False, None), cv2.CAP_DSHOW: (True, np.zeros((4, 4, 3), np.uint8))}
        camera = Camera(0, Path("model.task"), True)
        devices, shown = [], []

        def device_for(_index, backend):
            device = Mock()
            device.isOpened.return_value = True

            def read():
                shown.append(camera.status)
                return replies[backend]

            device.read.side_effect = read
            devices.append(device)
            return device

        with patch("vision.cv2.VideoCapture", side_effect=device_for), \
                patch.dict(Camera.FIRST_FRAME_WAIT, {cv2.CAP_MSMF: 0.05}):
            opened = camera._open()
        self.assertIs(opened, devices[1])
        devices[0].release.assert_called_once()
        devices[1].release.assert_not_called()
        self.assertEqual(camera.backend, "DirectShow")
        self.assertIn("Media Foundation", shown[0])
        self.assertIn("DirectShow", shown[-1])
        self.assertNotIn("açılıyor", camera.status)


class FrameClockTests(unittest.TestCase):
    # Arrival gaps measured with Media Foundation at 30 FPS on a Brio 100.
    BURSTS = (56, 18, 30, 21, 44, 64, 18, 45, 19, 46, 18, 28, 18, 49, 63, 17)

    def test_driver_pause_or_invalid_timestamp_recovers_on_current_clock(self):
        from vision import FrameClock

        stamp = FrameClock()
        self.assertEqual(stamp(10, 1), 10)
        self.assertEqual(stamp(12, 1.033), 12)  # camera clock stood still between reads
        for i, invalid in enumerate((float("nan"), float("inf"), float("-inf"))):
            now = 12.2 + i
            self.assertEqual(stamp(now, invalid), now)
            self.assertAlmostEqual(stamp(now + 0.033, 2 + i), now + 0.033)

    def test_bursty_media_foundation_frames_get_steady_timestamps(self):
        from vision import FrameClock

        stamp, arrived, sample, out = FrameClock(), 100.0, 5.0, []
        for gap in (0,) + self.BURSTS:
            arrived += gap / 1000
            sample += 1 / 30 if out else 0
            # Arrivals drift around the samples; the stamps must not.
            out.append((stamp(arrived, sample), arrived))
        steady = [b[0] - a[0] for a, b in zip(out[4:], out[5:])]
        self.assertTrue(all(abs(gap - 1 / 30) < 0.002 for gap in steady), steady)
        self.assertTrue(all(stamped <= arrived + 1e-9 for stamped, arrived in out))
        self.assertTrue(all(b[0] > a[0] for a, b in zip(out, out[1:])))

    def test_frames_without_sample_times_keep_their_arrival_time(self):
        from vision import FrameClock

        stamp = FrameClock()
        self.assertEqual([stamp(t, 0.0) for t in (1.0, 1.06, 1.12)], [1.0, 1.06, 1.12])

    def test_a_restarted_stream_falls_back_to_the_arrival_time(self):
        from vision import FrameClock

        stamp = FrameClock()
        for i in range(5):
            stamp(10 + i / 30 + 0.02, 3 + i / 30)
        self.assertEqual(stamp(11.0, 0.5), 11.0)  # sample time jumped backwards

    def test_a_slow_camera_clock_cannot_push_stamps_behind_the_frames(self):
        from vision import FrameClock

        stamp, worst = FrameClock(), 0.0
        for i in range(30 * 600):  # ten minutes, camera clock 0.1 % slow
            arrived = 50 + i / 30 + 0.025
            stamped = stamp(arrived, i / 30 * 0.999 + 1 / 30)
            worst = max(worst, arrived - stamped)
            self.assertLessEqual(stamped, arrived + 1e-9)
        self.assertLess(worst, 0.06)

    @unittest.skipUnless(sys.platform == "win32", "Windows power throttling")
    def test_windows_accepts_the_power_throttling_opt_out(self):
        from mouse_win import keep_full_speed

        self.assertTrue(keep_full_speed())

    def test_tracking_loop_uses_a_high_resolution_sleep(self):
        from tracking import Tracking

        with patch("tracking.load_profile", return_value={}):
            tracking = Tracking(SimpleNamespace(), SimpleNamespace(), "normal")
        with patch("tracking.time.sleep") as sleep:
            self.assertFalse(tracking._wait())
        sleep.assert_called_once_with(Tracking.PERIOD)
        self.assertLess(Tracking.PERIOD, 0.0156)
        tracking.stop.set()
        self.assertTrue(tracking._wait())


class ModelAnswerTests(unittest.TestCase):
    def test_negated_or_uncertain_prose_cannot_approve_a_mouse_action(self):
        from lfm import HAND_LABELS

        for content in ("There is no hand.", "Possibly a hand?", "The answer is not HAND"):
            self.assertIsNone(parse_label(content, HAND_LABELS))
        self.assertIsNone(parse_label("This is not an INDEX_PINCH", LABELS))

    def test_label_parsing_accepts_one_clear_label_only(self):
        for content, expected in (("INDEX_PINCH", "INDEX_PINCH"), (" other.\n", "OTHER"),
                                  ("Label: MIDDLE_PINCH", "MIDDLE_PINCH"),
                                  ("<think>maybe POINT</think>TWO_FINGERS", "TWO_FINGERS"),
                                  ("POINT or OTHER", None), ("pinch", None)):
            with self.subTest(content=content):
                self.assertEqual(parse_label(content, LABELS), expected)

    def test_grammar_lists_every_label(self):
        grammar = label_grammar(LABELS)
        self.assertTrue(grammar.startswith("root ::= "))
        for label in LABELS:
            self.assertIn(f'"{label}"', grammar)

    def reply(self, content):
        return {"choices": [{"message": {"content": content}}]}

    def test_grammar_is_sent_and_dropped_once_when_a_server_rejects_it(self):
        client = LocalLFM("http://127.0.0.1:1234/v1", "LFM3-VL-2B", token="")
        with patch.object(LocalLFM, "_request", side_effect=[ServerStatusError(400), self.reply("POINT"),
                                                             self.reply("OTHER")]) as request:
            self.assertEqual(client.analyze(b"jpeg")[0], "POINT")
            self.assertEqual(client.analyze(b"jpeg")[0], "OTHER")
        bodies = [call.args[1] for call in request.call_args_list]
        self.assertIn("grammar", bodies[0])
        self.assertNotIn("grammar", bodies[1])
        self.assertNotIn("grammar", bodies[2])
        self.assertFalse(client.grammar)

    def test_other_server_errors_are_not_hidden_by_the_grammar_fallback(self):
        client = LocalLFM("http://127.0.0.1:1234/v1", "LFM3-VL-2B", token="")
        with patch.object(LocalLFM, "_request", side_effect=ServerStatusError(500)):
            with self.assertRaises(RuntimeError):
                client.analyze(b"jpeg")
        self.assertTrue(client.grammar)

    def test_the_hand_check_can_only_answer_hand_or_no_hand(self):
        from lfm import HAND_LABELS, HAND_PROMPT

        client = LocalLFM("http://127.0.0.1:1234/v1", "LFM3-VL-2B", token="")
        with patch.object(LocalLFM, "_request", side_effect=[self.reply("NO_HAND"), self.reply("HAND")]) as request:
            self.assertFalse(client.check_hand(b"jpeg")[0])
            self.assertTrue(client.check_hand(b"jpeg")[0])
        body = request.call_args_list[0].args[1]
        self.assertEqual(body["grammar"], label_grammar(HAND_LABELS))
        self.assertEqual(body["messages"][0]["content"][1]["text"], HAND_PROMPT)
        self.assertEqual(parse_label("The answer is NO_HAND.", HAND_LABELS), "NO_HAND")

    def test_the_embedded_model_is_ready_only_while_its_server_runs(self):
        from lfm import EmbeddedLFM

        model = EmbeddedLFM(Path("."), Path("nowhere"))
        self.assertFalse(model.ready)
        model.client = object()
        model.process = SimpleNamespace(poll=lambda: None)
        self.assertTrue(model.ready)
        model.process = SimpleNamespace(poll=lambda: 1)
        self.assertFalse(model.ready)


@unittest.skipUnless(sys.platform == "win32", "Windows job objects")
class ChildJobTests(unittest.TestCase):
    def test_closing_the_job_ends_the_model_process(self):
        from lfm import _ChildJob

        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(lambda: child.poll() is None and child.kill())
        job = _ChildJob()
        self.assertTrue(job.assign(child))
        self.assertIsNone(child.poll())
        job.close()
        self.assertIsNotNone(child.wait(timeout=5))

    def test_a_mocked_process_is_ignored(self):
        from lfm import _ChildJob

        job = _ChildJob()
        self.addCleanup(job.close)
        self.assertFalse(job.assign(Mock()))


@unittest.skipUnless(sys.platform == "win32", "Segoe UI fonts")
class DashboardTextTests(unittest.TestCase):
    def test_long_messages_stay_inside_the_model_panel(self):
        from ui import Dashboard

        dashboard = Dashboard()
        font = dashboard.font(14)
        message = "Yerel LFM3 çalıştırılamadı: " + "C:\\Uzun\\Klasör\\" * 30 + " ve daha fazla açıklama " * 6
        rows = dashboard.wrap(message, 284, 14, limit=2)
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[-1].endswith("…"))
        self.assertTrue(all(font.getlength(row) <= 284 for row in rows))
        self.assertEqual(dashboard.wrap("Kısa mesaj", 284, 14, limit=2), ["Kısa mesaj"])

    def test_only_the_bars_around_the_picture_are_painted(self):
        from ctypes import wintypes
        from window_win import PreviewWindow

        rect = wintypes.RECT(0, 0, 1200, 698)
        bars = PreviewWindow.margins(rect, 84, 0, 1032, 698)
        self.assertEqual([(b.left, b.top, b.right, b.bottom) for b in bars], [(0, 0, 84, 698), (1116, 0, 1200, 698)])
        tall = PreviewWindow.margins(wintypes.RECT(0, 0, 1032, 800), 0, 51, 1032, 698)
        self.assertEqual([(b.left, b.top, b.right, b.bottom) for b in tall], [(0, 0, 1032, 51), (0, 749, 1032, 800)])
        self.assertEqual(PreviewWindow.margins(wintypes.RECT(0, 0, 1032, 698), 0, 0, 1032, 698), [])

    def test_status_line_with_the_camera_backend_ends_before_the_key_hints(self):
        from elmouse import slow_hint
        from i18n import Texts
        from ui import Dashboard

        for language in ("tr", "en"):
            with self.subTest(language=language):
                texts = Texts(language)
                dashboard = Dashboard(texts=texts)
                longest = "  ·  ".join(("30 FPS", "Media Foundation", texts("tracking_ms", ms="100")))
                self.assertLessEqual(dashboard.measure(longest, 12.5), dashboard.status_room(False))
                # Warnings take the whole line and are never cut short.
                for hint in (slow_hint(9, 100, texts), slow_hint(9, 9, texts)):
                    self.assertLessEqual(dashboard.measure(hint, 12.5), dashboard.status_room(True))


@unittest.skipUnless(sys.platform == "win32", "Windows dialogs")
class PackagedDiagnosticsTests(unittest.TestCase):
    def test_results_use_a_dialog_when_the_program_has_no_console(self):
        import elmouse

        with patch.object(sys, "stdout", None), patch.object(sys, "frozen", True, create=True), \
                patch("ctypes.windll.user32.MessageBoxW") as dialog:
            elmouse.report("Kamera 0 (Media Foundation): 1920×1080, 30 FPS")
        dialog.assert_called_once()
        self.assertIn("30 FPS", dialog.call_args.args[1])
        self.assertEqual(dialog.call_args.args[3], 0x40)

    def test_option_errors_are_reported_once_and_exit_with_code_two(self):
        import elmouse

        parser = elmouse.Parser(prog="ElMouse.exe")
        parser.add_argument("--camera", type=int)
        with patch.object(elmouse, "report") as report, self.assertRaises(SystemExit) as stopped:
            parser.parse_args(["--camera", "x"])
        self.assertEqual(stopped.exception.code, 2)
        report.assert_called_once()
        self.assertTrue(report.call_args.kwargs["error"])
        self.assertIn("--camera", report.call_args.args[0])


class Steps:
    """Drive Tracking._run deterministically: one action per loop iteration."""

    def __init__(self, actions):
        self.actions = list(actions)

    def __call__(self):
        if not self.actions:
            return True
        self.actions.pop(0)()
        return False


class TrackingLoopTests(unittest.TestCase):
    def test_refused_native_release_retries_while_paused(self):
        tracking, mouse, _, gestures = self.make()
        mouse.pending_up = 4
        def release():
            mouse.pending_up = None
            return True
        mouse.retry_release = Mock(side_effect=release)
        tracking._wait = Steps([lambda: None, lambda: None])
        tracking._run()
        mouse.retry_release.assert_called_once()
        gestures.update.assert_not_called()
        self.assertFalse(tracking.active)

    def make(self):
        from tracking import Tracking

        mouse = SimpleNamespace(F8=0x77, F9=0x78, pressed=lambda key: False, over_own_window=lambda: False,
                                target=None)
        mouse.foreground_target = lambda: mouse.target
        camera = SimpleNamespace(error=None, latest=None)
        with patch("tracking.load_profile", return_value={}):
            tracking = Tracking(camera, mouse, "normal")
        gestures = Mock(dragging=False, pending_intent=None, mode="Avuçla yönlendir", LOST_TIMEOUT=0.2)
        tracking.gestures = gestures
        tracking.gate = SimpleNamespace(admit=lambda *args, **kwargs: True, reset=lambda: None, verifier=None)
        tracking.active = True
        return tracking, mouse, camera, gestures

    def show(self, camera, mouse, target):
        def act():
            mouse.target = target
            camera.latest = SimpleNamespace(hand=object(), image=None, captured_at=time.perf_counter())
        return act

    def test_retitled_tab_keeps_gesture_state_but_a_new_window_resets_it(self):
        tracking, mouse, camera, gestures = self.make()
        tracking._wait = Steps([self.show(camera, mouse, (11, "Belge")),
                                self.show(camera, mouse, (11, "Belge · Bölüm 2")),
                                self.show(camera, mouse, (11, "(1) Belge · Bölüm 2")),
                                self.show(camera, mouse, (12, "Başka pencere"))])
        tracking._run()
        self.assertEqual(gestures.update.call_count, 4)
        self.assertEqual(gestures.target_changed.call_count, 2)

    def test_unexpected_gesture_error_pauses_and_releases_instead_of_killing_the_thread(self):
        tracking, mouse, camera, gestures = self.make()
        gestures.update.side_effect = ValueError("bozuk kare")
        tracking._wait = Steps([self.show(camera, mouse, (11, "Belge")), lambda: None])
        tracking._run()
        self.assertFalse(tracking.active)
        self.assertIn("bozuk kare", tracking.error)
        self.assertGreaterEqual(gestures.reset.call_count, 2)  # on the error and on exit

    def test_refused_button_release_still_clears_the_drag(self):
        tracking, mouse, camera, gestures = self.make()
        gestures.reset.side_effect = [OSError("Windows sol tuşu bırakamadı."), None]
        tracking._release()
        self.assertFalse(gestures.dragging)
        self.assertEqual(gestures.reset.call_count, 2)


class ModelPrimingTests(unittest.TestCase):
    def test_failed_priming_is_retried_on_the_next_start(self):
        calls = []

        def warm(_jpeg):
            calls.append(1)
            raise RuntimeError("Yerel LFM3 modeli başlatılamadı.")

        assist = ReadingIntent(SimpleNamespace(warm=warm))
        with patch("reading_intent.Thread") as thread:
            thread.side_effect = lambda target, args, daemon: SimpleNamespace(start=lambda: target(*args))
            assist.warm()
            assist.warm()
        self.assertEqual(len(calls), 2)
        self.assertFalse(assist.warm_requested)


if __name__ == "__main__":
    unittest.main()
