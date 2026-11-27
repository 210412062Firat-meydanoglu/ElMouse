from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from calibration import Calibration, load_profile, save_profile
from gestures import GestureMouse
from test_gestures import Mouse
from test_natural_input import pinch_pose


class CalibrationTests(unittest.TestCase):
    def test_personal_profile_from_guided_session(self):
        calibration = Calibration(0)
        opened = pinch_pose("left", 0.9, 0.86)
        left = pinch_pose("left", 0.605, 0.665)
        right = pinch_pose("right", 0.61, 0.68)
        now = 0

        def hold(pose):
            nonlocal now
            for _ in range(10):
                now += 1/30
                if calibration.observe(pose, now):
                    return True
            return False

        hold(opened)
        hold(right)  # Wrong finger for the left-click stage.
        hold(None)
        self.assertEqual(calibration.stage, 1)
        hold(left)
        hold(left)  # A sustained light pinch is not an open palm.
        self.assertEqual(calibration.stage, 2)
        hold(opened)
        hold(right)
        self.assertTrue(hold(opened))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "clicks.json"
            save_profile(path, calibration.thresholds)
            profile = load_profile(path)
            self.assertEqual(profile, calibration.thresholds)
            path.write_text('{"right": [6, 0.7]}', encoding="utf-8")
            self.assertEqual(load_profile(path), {})
        for side, pose in (("left", left), ("right", right)):
            for calibrated in (False, True):
                with self.subTest(side=side, calibrated=calibrated):
                    mouse = Mouse()
                    mouse.can_drag = lambda: False
                    gesture = GestureMouse(mouse, "normal")
                    gesture.thresholds = profile if calibrated else {}
                    for i, sample in enumerate((opened, pose, pose, pose, opened)):
                        gesture.update(sample, i / 30, assist_enabled=False)
                    self.assertEqual(mouse.events, [("click", side)] if calibrated else [])
