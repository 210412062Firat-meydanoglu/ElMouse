import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from vision import detect, hand_jpeg


class VisionInputTests(unittest.TestCase):
    def test_malformed_hand_is_treated_as_a_missing_detection(self):
        tracker = Mock()
        frame = np.zeros((24, 24, 3), dtype=np.uint8)
        good = SimpleNamespace(x=0.5, y=0.5)
        for points in ([good] * 20, [good] * 20 + [SimpleNamespace(x=float("nan"), y=0.5)]):
            tracker.detect_for_video.return_value = SimpleNamespace(
                hand_landmarks=[points], hand_world_landmarks=[])
            self.assertIsNone(detect(tracker, frame, 100))

    def test_fully_offscreen_hand_cannot_crop_unrelated_pixels(self):
        hand = SimpleNamespace(points=[(-0.68, 0.4), (-0.62, 0.5)])
        with self.assertRaises(ValueError):
            hand_jpeg(np.zeros((100, 100, 3), dtype=np.uint8), hand)


@unittest.skipUnless(sys.platform == "win32", "Windows mouse and model runtime")
class WindowsRuntimeTests(unittest.TestCase):
    def test_partial_click_retries_only_its_missing_release(self):
        from mouse_win import WindowsMouse

        for name, flag in (("left", WindowsMouse.LEFT_UP), ("right", WindowsMouse.RIGHT_UP)):
            with self.subTest(name=name):
                mouse = WindowsMouse(lambda **kwargs: False)
                mouse._send = Mock(side_effect=[1, 0, 1])
                with self.assertRaises(OSError):
                    mouse.click(name)
                self.assertEqual(mouse.pending_up, flag)
                self.assertTrue(mouse.retry_release())
                self.assertIsNone(mouse.pending_up)
                self.assertEqual(mouse._send.call_args.args, ((flag, 0, 0),))
                self.assertTrue(mouse.retry_release())
                self.assertEqual(mouse._send.call_count, 3)

    def test_position_round_trip_on_monitor_left_of_primary(self):
        from mouse_win import WindowsMouse

        mouse = WindowsMouse.__new__(WindowsMouse)
        mouse.drag_window = None
        mouse.user = Mock()
        mouse.user.GetSystemMetrics.side_effect = {76: -1920, 77: -180, 78: 3840, 79: 1260}.__getitem__
        def read_position(out):
            point = ctypes.cast(out, ctypes.POINTER(wintypes.POINT)).contents
            point.x, point.y = -730, -20
            return True
        mouse.user.GetCursorPos.side_effect = read_position
        mouse.move(*mouse.position())
        mouse.user.SetCursorPos.assert_called_once_with(-730, -20)

    def test_probe_grip_distinguishes_toolbar_from_drag_handle_without_queuing_input(self):
        from mouse_win import WindowsMouse
        from window_win import PreviewWindow

        window = PreviewWindow.__new__(PreviewWindow)
        window.hwnd = 123
        window.grip = (10, 10, 300, 60)
        window.gesture_events = Mock()
        positions = iter(((41, 310), (45, 25)))
        def read_position(out):
            point = ctypes.cast(out, ctypes.POINTER(wintypes.POINT)).contents
            point.x, point.y = next(positions)
            return True
        window.pointer = read_position
        window.window_from_point = lambda point: window.hwnd
        window.to_client = lambda hwnd, point: True
        window._coordinates = lambda hwnd, x, y: (x, y)
        mouse = WindowsMouse(window.route_pointer)
        mouse._surface_at_pointer = lambda: None
        self.assertFalse(mouse.can_drag())
        self.assertTrue(mouse.can_drag())
        window.gesture_events.put.assert_not_called()

    def test_a_second_instance_is_detected_until_the_first_one_ends(self):
        from elmouse import claim_single_instance

        name = f"Local\\ElMouse.Test.{id(self)}"
        first = claim_single_instance(name)
        self.assertTrue(first)
        self.assertIsNone(claim_single_instance(name))
        close = ctypes.WinDLL("kernel32").CloseHandle
        close.argtypes = [wintypes.HANDLE]
        close(first)
        again = claim_single_instance(name)
        self.assertTrue(again)
        close(again)

    def test_the_model_is_searched_only_in_the_program_folder_and_its_parent(self):
        import tempfile
        from lfm import EmbeddedLFM

        def install(folder):
            folder.mkdir(parents=True)
            for name in ("llama-server.exe", "LFM3-VL-2B-Q8_0.gguf", "mmproj-LFM3-VL-2B-F16.gguf"):
                (folder / name).write_bytes(b"")

        with tempfile.TemporaryDirectory() as temp:
            program = Path(temp) / "a" / "b" / "ElMouse"
            program.mkdir(parents=True)
            install(Path(temp) / "a" / "LFM3")  # two levels up: never started
            self.assertIsNone(EmbeddedLFM(program).directory)
            install(program.parent / "LFM3")  # next to the program folder
            self.assertEqual(EmbeddedLFM(program).directory, program.parent / "LFM3")
            install(program / "LFM3")  # inside it: preferred
            self.assertEqual(EmbeddedLFM(program).directory, program / "LFM3")

    def test_model_startup_exception_releases_the_child(self):
        from lfm import EmbeddedLFM

        model = EmbeddedLFM(Path.cwd())
        model.directory = Path.cwd()
        with patch("lfm.Popen") as launch, patch("lfm.socket.socket") as socket, \
                patch("lfm.LocalLFM._request", side_effect=ValueError("invalid reply")):
            socket.return_value.__enter__.return_value.getsockname.return_value = ("127.0.0.1", 12345)
            child = launch.return_value
            child.poll.return_value = None
            with self.assertRaises(ValueError):
                model._start(gpu=True)
            child.terminate.assert_called_once()
            child.wait.assert_called_once()
            self.assertIsNone(model.process)
