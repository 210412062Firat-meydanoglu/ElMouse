"""Version 1.2: reading mode, starting with Windows, the notification area icon and the version."""
import ctypes
import math
from pathlib import Path
from queue import SimpleQueue
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from gestures import GestureMouse
from i18n import Texts
from test_gestures import Mouse, Pose

ICON = Path(__file__).resolve().parents[1] / "assets" / "ElMouse.ico"


class ReadingModeEngineTests(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.gesture = GestureMouse(self.mouse, "normal")
        self.gesture.reading = True

    def apply(self, poses, clicks_enabled=False):
        for moment, pose in poses:
            self.gesture.update(pose, moment, True, True, clicks_enabled)

    def taps(self):
        open_hand, left, right = Pose(), Pose(8, palm=(0.55, 0.5)), Pose(12, palm=(0.45, 0.5))
        return [(0.00, open_hand), (0.10, left), (0.14, left), (0.19, open_hand),
                (0.22, right), (0.27, right), (0.31, open_hand)]

    def test_pinches_neither_click_nor_drag(self):
        self.apply(self.taps())
        self.apply([(0.40, Pose())] + [(0.40 + i / 100, Pose(8)) for i in range(5, 49, 4)] +
                   [(0.90, Pose(8, palm=(0.58, 0.48))), (1.02, Pose(8, palm=(0.58, 0.48))), (1.07, Pose())])
        self.assertEqual([event for event in self.mouse.events if event[0] != "move"], [])
        self.assertIsNone(self.gesture.pinch)
        self.assertFalse(self.gesture.dragging)

    def test_the_pointer_still_follows_the_palm(self):
        self.apply([(0.00, Pose()), (0.04, Pose(palm=(0.56, 0.50))), (0.08, Pose(palm=(0.60, 0.50)))])
        self.assertGreater(self.mouse.cursor[0], 0.5)

    def test_scrolling_still_works(self):
        for index in range(61):
            angle = 1.0 + math.tau * index / 30
            tip = (0.50 + 0.045 * math.cos(angle) / Pose.aspect, 0.44 + 0.045 * math.sin(angle))
            self.gesture.update(Pose(fingers=1, tip=tip), index / 40, True, True, False)
        scrolls = [event for event in self.mouse.events if event[0] == "scroll"]
        self.assertGreaterEqual(len(scrolls), 4)
        self.assertTrue(all(event == ("scroll", -1) for event in scrolls))

    def test_on_elmouse_s_own_windows_a_pinch_clicks_as_usual(self):
        self.apply(self.taps(), clicks_enabled=True)
        self.assertEqual(self.mouse.events, [("click", "left"), ("click", "right")])

    def test_copy_and_paste_poses_are_off(self):
        self.assertIsNone(self.gesture._shortcut_pose(SimpleNamespace(world=[(0, 0, 0)] * 21), (True,) * 4,
                                                       (1.0,) * 4, (0.9, 0.9), 0.16))

    def test_outside_reading_mode_nothing_changes(self):
        self.gesture.reading = False
        self.apply(self.taps(), clicks_enabled=True)
        self.assertEqual(self.mouse.events, [("click", "left"), ("click", "right")])


class ReadingModeTrackingTests(unittest.TestCase):
    def make(self, own=False, catch=False):
        from tracking import Tracking

        mouse = SimpleNamespace(over_own_window=lambda: own, over_catch=lambda: catch)
        with patch("tracking.load_profile", return_value={}):
            return Tracking(SimpleNamespace(), mouse, "normal")

    def test_commands_turn_reading_mode_on_and_off(self):
        tracking = self.make()
        tracking.commands.put("reading-on")
        tracking._commands()
        self.assertTrue(tracking.gestures.reading)
        tracking.commands.put("reading-on")  # twice is harmless
        tracking.commands.put("reading-off")
        tracking._commands()
        self.assertFalse(tracking.gestures.reading)

    def test_where_a_pinch_may_click(self):
        for reading, own, catch, allowed in ((False, False, False, True), (True, False, False, False),
                                             (True, True, False, True), (True, False, True, True)):
            with self.subTest(reading=reading, own=own, catch=catch):
                tracking = self.make(own, catch)
                tracking.gestures.reading = reading
                self.assertEqual(tracking._clicks_allowed(own), allowed)

    def test_f8_while_the_camera_failed_asks_for_the_camera_again(self):
        from unittest.mock import Mock

        from test_robustness import Steps
        from tracking import Tracking

        for error, retry, active in (("Kamera 0 açılamadı.", True, False), (None, False, True)):
            with self.subTest(error=error):
                mouse = SimpleNamespace(F8=0x77, F9=0x78, pressed=lambda key: False)
                camera = SimpleNamespace(error=error, latest=None)
                with patch("tracking.load_profile", return_value={}):
                    tracking = Tracking(camera, mouse, "normal")
                tracking.gestures = Mock(dragging=False, pending_intent=None, mode="", LOST_TIMEOUT=0.2)
                tracking._wait = Steps([lambda: None, lambda: tracking.commands.put("toggle")])
                tracking._run()
                self.assertEqual(tracking.camera_retry, retry)
                self.assertEqual(tracking.active, active)

    def test_a_mouse_without_the_mini_window_check_still_works(self):
        from tracking import Tracking

        with patch("tracking.load_profile", return_value={}):
            tracking = Tracking(SimpleNamespace(), SimpleNamespace(), "normal")
        tracking.gestures.reading = True
        self.assertFalse(tracking._clicks_allowed(False))


class SettingsTests(unittest.TestCase):
    def test_reading_mode_is_remembered(self):
        import tempfile

        from calibration import load_settings, save_json

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings-v1.json"
            save_json(path, {"reading": True})
            self.assertEqual(load_settings(path), {"reading": True})
            save_json(path, {"reading": "yes"})
            self.assertEqual(load_settings(path), {})


class AutostartTests(unittest.TestCase):
    # Test keys only: the tests never touch the real Run or StartupApproved values.
    KEY = r"Software\ElMouseTest\Run"
    APPROVED = r"Software\ElMouseTest\StartupApproved\Run"
    PROGRAM = r"C:\Programs\ElMouse\ElMouse.exe"

    def tearDown(self):
        import winreg

        for key in (self.KEY, self.APPROVED, r"Software\ElMouseTest\StartupApproved", r"Software\ElMouseTest"):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
            except OSError:
                pass

    def state(self, program=None):
        import autostart

        return autostart.enabled(self.KEY, program=program or self.PROGRAM, approved_key=self.APPROVED)

    def switch(self, on):
        import autostart

        return autostart.set_enabled(on, self.KEY, program=self.PROGRAM, approved_key=self.APPROVED)

    def mark(self, first_byte):
        """What Task Manager → Startup apps writes when the entry is switched off (3) or on (2)."""
        import winreg

        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, self.APPROVED, 0, winreg.KEY_SET_VALUE) as handle:
            winreg.SetValueEx(handle, "ElMouse", 0, winreg.REG_BINARY, bytes([first_byte]) + bytes(11))

    def marked(self):
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.APPROVED) as handle:
                winreg.QueryValueEx(handle, "ElMouse")
        except OSError:
            return False
        return True

    @unittest.skipUnless(sys.platform == "win32", "Windows registry")
    def test_turning_it_on_and_off_writes_and_removes_one_value(self):
        self.assertFalse(self.state())
        self.assertTrue(self.switch(True))
        self.assertTrue(self.state())
        # A copy in another folder does not count as started with Windows.
        self.assertFalse(self.state(r"D:\Other\ElMouse.exe"))
        self.assertFalse(self.switch(False))
        self.assertFalse(self.switch(False))  # already off

    @unittest.skipUnless(sys.platform == "win32", "Windows registry")
    def test_switched_off_in_task_manager_shows_as_off_until_turned_on_again(self):
        self.assertTrue(self.switch(True))
        self.mark(3)  # Task Manager: Disable
        self.assertFalse(self.state())
        self.mark(2)  # Task Manager: Enable
        self.assertTrue(self.state())
        self.mark(7)
        self.assertFalse(self.state())
        # Turning it on in ElMouse removes the mark, so Windows starts it again.
        self.assertTrue(self.switch(True))
        self.assertFalse(self.marked())
        # Turning it off leaves nothing behind.
        self.mark(3)
        self.assertFalse(self.switch(False))
        self.assertFalse(self.marked())

    def test_the_command_starts_the_program_minimized(self):
        import autostart

        self.assertEqual(autostart.command(r"C:\A B\ElMouse.exe"), '"C:\\A B\\ElMouse.exe" --minimized')
        self.assertFalse(autostart.available())  # only the packaged program registers itself


class VersionTests(unittest.TestCase):
    def test_version_and_project_page(self):
        from version import PROJECT_URL, VERSION

        self.assertRegex(VERSION, r"^\d+\.\d+\.\d+$")
        self.assertTrue(PROJECT_URL.startswith("https://github.com/"))
        changelog = (Path(__file__).resolve().parents[1] / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## {VERSION} ", changelog)  # the release notes describe this version


class TrayMenuTests(unittest.TestCase):
    def test_menu_entries_and_choices(self):
        from elmouse import tray_menu, tray_tip

        texts = Texts("en")
        shown = []

        class Tray:
            def __init__(self, choice):
                self.choice = choice

            def menu(self, items):
                shown.append(items)
                return self.choice

        for choice, command in ((1, "show"), (2, "toggle"), (3, "reading"), (9, "exit"), (0, None)):
            self.assertEqual(tray_menu(Tray(choice), texts, False, True), command)
        items = shown[0]
        self.assertEqual(items[2][1], "Start\tF8")
        self.assertEqual(items[3], (3, "Reading mode", True))
        self.assertEqual(tray_tip(texts, True, False), "ElMouse · Active")
        self.assertEqual(tray_tip(Texts("tr"), False, True), "ElMouse · Duraklatıldı · Okuma modu")


@unittest.skipUnless(sys.platform == "win32", "Windows windows")
class WindowTests(unittest.TestCase):
    def test_a_pinch_on_the_mini_window_is_caught_only_when_asked(self):
        from window_win import PreviewWindow

        window = PreviewWindow("ElMouse test", 240, 150, SimpleQueue())
        self.addCleanup(window.close)

        def pointer(out):
            out._obj.x, out._obj.y = 5000, 20
            return True

        window.pointer = pointer
        window.window_from_point = lambda point: 0  # another window under the pointer
        self.assertFalse(window.route_pointer(click=True))  # nobody asked: the click goes to that window
        window.catch_point = lambda x, y: (x, y) == (5000, 20)
        self.assertTrue(window.route_pointer(probe_catch=True))
        self.assertFalse(window.route_pointer())  # scrolling there is never caught
        self.assertTrue(window.route_pointer(click=True))
        self.assertTrue(window.route_pointer(press=True))  # a right click too
        window.pump()
        self.assertEqual(window.catches, 2)

    def test_started_minimized(self):
        from window_win import PreviewWindow

        window = PreviewWindow("ElMouse test", 240, 150, SimpleQueue(), minimized=True)
        self.addCleanup(window.close)
        window.pump()
        self.assertTrue(window.minimized())
        window.bring_to_front()
        self.assertFalse(window.minimized())

    def test_the_tray_icon_comes_and_goes(self):
        from window_win import NotifyIconData, TrayIcon

        if ctypes.sizeof(ctypes.c_void_p) == 8:
            self.assertEqual(ctypes.sizeof(NotifyIconData), 976)  # NOTIFYICONDATAW on 64-bit Windows
        tray = TrayIcon(ICON, "ElMouse test")
        self.addCleanup(tray.close)
        self.assertTrue(tray.own_icon)
        tray.set_tip("ElMouse test · paused")
        self.assertEqual(tray.data.tip, "ElMouse test · paused")
        tray._dispatch(tray.hwnd, TrayIcon.CALLBACK, 1, 0x0202)
        tray._dispatch(tray.hwnd, TrayIcon.CALLBACK, 1, 0x0205)
        tray._dispatch(tray.hwnd, TrayIcon.CALLBACK, 1, 0x0200)  # a mouse move is ignored
        self.assertEqual([tray.events.get_nowait() for _ in range(tray.events.qsize())], ["left", "right"])
        tray.close()
        tray.close()  # twice is harmless
        self.assertFalse(tray.added)


class SmallFixTests(unittest.TestCase):
    def test_testing_the_camera_while_elmouse_runs_fails_with_code_one(self):
        import elmouse

        with patch.object(sys, "argv", ["elmouse.py", "--test-camera"]), \
                patch.object(elmouse, "claim_single_instance", return_value=None), \
                patch.object(elmouse, "load_settings", return_value={}), \
                patch.object(elmouse, "report") as report, self.assertRaises(SystemExit) as stopped:
            elmouse.main()
        self.assertEqual(stopped.exception.code, 1)
        self.assertTrue(report.call_args.kwargs["error"])

    def test_a_start_with_windows_never_pops_up_the_open_window(self):
        import elmouse

        with patch.object(sys, "argv", ["elmouse.py", "--minimized"]), \
                patch.object(elmouse, "claim_single_instance", return_value=None), \
                patch.object(elmouse, "load_settings", return_value={}), \
                patch.object(elmouse, "show_running_instance") as show:
            elmouse.main()
        show.assert_not_called()


if __name__ == "__main__":
    unittest.main()
