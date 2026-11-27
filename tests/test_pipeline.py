from contextlib import nullcontext
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

import vision
from vision import Camera


class OpenCvPoolTests(unittest.TestCase):
    def test_the_spinning_opencv_pool_is_kept_small(self):
        # The default pool has one spinning worker per logical CPU.
        self.assertEqual(cv2.getNumThreads(), vision.OPENCV_THREADS)
        self.assertLessEqual(vision.OPENCV_THREADS, 4)


class CameraIdleTests(unittest.TestCase):
    def run_camera(self, idle_pattern):
        """Run the capture loop over len(idle_pattern) synthetic frames."""
        camera = Camera(0, Path("model.task"), mirror=True)
        frame = np.zeros((6, 8, 3), np.uint8)
        frame[:, 0] = 255  # left column white, so mirroring is visible
        published, reads = [], iter(range(len(idle_pattern) + 1))

        def read():
            index = next(reads)
            if index:
                published.append(camera.latest)
            if index == len(idle_pattern):
                camera.stop.set()
                return False, None
            camera.idle = idle_pattern[index]
            return True, frame.copy()

        device = Mock()
        device.read.side_effect = read
        device.get.side_effect = lambda _prop: 1000 + 33.3 * len(published)
        detect = Mock(side_effect=lambda _tracker, image, _ms: ("hand", image.shape))
        with patch("vision.landmarker", return_value=nullcontext()), \
                patch.object(Camera, "_open", return_value=device), \
                patch("vision.detect", detect):
            camera._run()
        self.assertIsNone(camera.error)
        device.release.assert_called_once()
        return published, detect

    def test_an_idle_camera_keeps_publishing_mirrored_frames_without_the_hand_model(self):
        published, detect = self.run_camera((False, True, True, False))
        self.assertEqual(detect.call_count, 2)
        self.assertEqual([frame.hand is not None for frame in published], [True, False, False, True])
        for frame in published:
            self.assertEqual(frame.image[0, -1, 0], 255)  # mirrored in every state
        # Idle frames keep the last measured tracking time for the status line.
        self.assertEqual(published[1].inference_ms, published[0].inference_ms)
        self.assertGreater(published[0].inference_ms, 0)

    def test_media_pipe_timestamps_keep_increasing_across_idle_frames(self):
        _, detect = self.run_camera((False, True, False, True, False))
        stamps = [call.args[2] for call in detect.call_args_list]
        self.assertEqual(len(stamps), 3)
        self.assertEqual(stamps, sorted(set(stamps)))


class SparseSearchTests(unittest.TestCase):
    def run_frames(self, visible, relaxed=False):
        """visible[i]: whether frame i shows a hand. Returns published frames and analyzed indexes."""
        camera = Camera(0, Path("model.task"), mirror=False)
        camera.relaxed = relaxed
        frame = np.zeros((6, 8, 3), np.uint8)
        state = {"index": -1, "now": 50.0}
        published, analyzed = [], []

        def read():
            if state["index"] >= 0:
                published.append(camera.latest)
            state["index"] += 1
            state["now"] += 1 / 30  # frames arrive at 30 FPS
            if state["index"] == len(visible):
                camera.stop.set()
                return False, None
            return True, frame.copy()

        def detect(_tracker, _image, _ms):
            analyzed.append(state["index"])
            return ("hand", state["index"]) if visible[state["index"]] else None

        device = Mock()
        device.read.side_effect = read
        device.get.side_effect = lambda _prop: 1000 + 33.3 * (state["index"] + 1)  # 30 FPS sample times
        with patch("vision.landmarker", return_value=nullcontext()), \
                patch.object(Camera, "_open", return_value=device), \
                patch("vision.detect", side_effect=detect), \
                patch("vision.clock", side_effect=lambda: state["now"]):
            camera._run()
        self.assertIsNone(camera.error)
        return published, analyzed

    def test_without_a_hand_every_second_frame_is_searched_until_one_appears(self):
        published, analyzed = self.run_frames([False] * 11 + [True] * 6)
        self.assertEqual(analyzed, [0, 2, 4, 6, 8, 10, 12, 13, 14, 15, 16])
        self.assertEqual([frame.hand is not None for frame in published], [False] * 12 + [True] * 5)

    def test_a_lost_hand_is_searched_in_every_frame_for_a_second(self):
        published, analyzed = self.run_frames([True, True, True] + [False] * 40)
        self.assertEqual(analyzed[:33], list(range(33)))  # hand last seen in frame 2
        later = [index for index in analyzed if index >= 36]
        self.assertEqual(later, list(range(36, 43, 2)))
        self.assertFalse(any(frame.hand for frame in published[3:]))

    def test_paused_preview_tracks_at_half_rate_and_keeps_the_last_hand(self):
        published, analyzed = self.run_frames([True] * 8, relaxed=True)
        self.assertEqual(analyzed, [0, 2, 4, 6])
        self.assertEqual([frame.hand[1] for frame in published], [0, 0, 2, 2, 4, 4, 6, 6])


if __name__ == "__main__":
    unittest.main()
