import ctypes as c
from ctypes import wintypes as w
import math
import sys
import unittest

from gestures import GestureMouse
from test_gestures import Pose


@unittest.skipUnless(sys.platform == "win32", "Requires Windows window hit testing")
class WindowsGestureTests(unittest.TestCase):
    def setUp(self):
        from mouse_win import WindowsMouse
        from window_win import api

        self.mouse = WindowsMouse(lambda **kwargs: False)
        self.user = self.mouse.user
        create = api(self.user, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR,
                     w.DWORD, c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, c.c_void_p)
        self.window = create(0, "#32770", "ElMouse test", 0x00CF0000, 100, 100, 520, 360,
                             None, None, None, None)
        self.assertTrue(self.window)
        self.addCleanup(api(self.user, "DestroyWindow", w.BOOL, w.HWND), self.window)
        self.edit = create(0, "EDIT", "\r\n".join(f"Line {i}" for i in range(200)),
                           0x50200044, 0, 0, 410, 220, self.window, None, None, None)
        self.assertTrue(self.edit)
        self.send = api(self.user, "SendMessageW", w.LPARAM, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        self.g = GestureMouse(self.mouse, "normal")
        self.flags = []

        # Keep all cursor/button input inside this fixture. Hit tests, window
        # placement, the EDIT selection and its scroll position use real Win32.
        fixture = self
        class Pointer:
            def __getattr__(self, attr):
                return getattr(fixture.user, attr)

            def GetCursorPos(self, out):
                p = c.cast(out, c.POINTER(w.POINT)).contents
                p.x, p.y = fixture.point
                return True

            def SetCursorPos(self, x, y):
                fixture.point = x, y
                return True

            def WindowFromPoint(self, point):
                return fixture.surface

        self.mouse.user = Pointer()
        self.mouse._send = self._dispatch
        self.point = (165, 165)
        self.surface = self.edit

    def _dispatch(self, *events):
        for flag, data, *_ in events:
            self.flags.append(flag)
            if flag == self.mouse.WHEEL:
                self.send(self.edit, 0x020A, (data & 0xffff) << 16, 0)
        return len(events)

    def bounds(self):
        rect = w.RECT()
        self.assertTrue(self.user.GetWindowRect(self.window, c.byref(rect)))
        return rect.left, rect.top

    def test_caption_moves_through_contact_noise_and_then_stops(self):
        self.surface = self.window
        x, y = self.bounds()
        for offset in range(5, 42):
            self.point = x + 75, y + offset
            packed = self.point[0] | self.point[1] << 16
            if self.send(self.window, 0x0084, 0, packed) == 2:
                break
        else:
            self.fail("No HTCAPTION on a standard overlapped window")
        self.g.update(Pose(), 0)
        for i in range(1, 15):
            self.g.update(Pose(8, palm=(0.5 + 0.007 * i, 0.5)), i / 30)
        first = self.bounds()
        self.assertGreater(first[0], x)
        self.g.update(Pose(palm=(0.60, 0.5)), 0.50)
        self.g.missing(0.54)
        self.g.update(Pose(8, palm=(0.63, 0.5)), 0.62)
        self.assertGreater(self.bounds()[0], first[0])
        self.g.update(Pose(palm=(0.63, 0.5)), 0.66)
        self.g.update(Pose(palm=(0.63, 0.5)), 0.73)
        stationary = self.bounds()
        self.assertIsNone(self.mouse.drag_window)
        self.mouse.move(0.6, 0.6)
        self.assertEqual(stationary, self.bounds())
        self.assertEqual(self.flags, [])

    def edit_rect(self):
        rect = w.RECT()
        self.assertTrue(self.user.GetWindowRect(self.edit, c.byref(rect)))
        return rect

    def test_a_held_pinch_drags_a_standard_scroll_bar(self):
        rect = self.edit_rect()
        self.point = rect.right - 6, (rect.top + rect.bottom) // 2  # on the edit's own scroll bar
        self.assertTrue(self.mouse.can_drag())
        self.assertTrue(self.mouse.left_down())
        self.mouse.left_up()
        self.assertEqual(self.flags, [self.mouse.LEFT_DOWN, self.mouse.LEFT_UP])

    def test_free_drag_selects_text_and_releases_at_the_same_position(self):
        # The real EDIT handles Windows mouse messages. Keep all input inside
        # the fixture by routing the generated events to this control only.
        origin = w.POINT(0, 0)
        self.user.ClientToScreen(self.edit, c.byref(origin))
        self.point = origin.x + 4, origin.y + 6
        self.mouse.free_drag = True
        self.send(self.edit, 0x00B1, 0, 0)  # EM_SETSEL

        def relay(message, buttons):
            packed = ((self.point[0] - origin.x) & 0xffff) | (((self.point[1] - origin.y) & 0xffff) << 16)
            self.send(self.edit, message, buttons, packed)

        def fixture_input(*events):
            for flag, *_ in events:
                self.flags.append(flag)
                relay(0x0201 if flag == self.mouse.LEFT_DOWN else 0x0202, int(flag == self.mouse.LEFT_DOWN))
            return len(events)

        original_move = self.mouse.move

        def move(x, y):
            original_move(x, y)
            relay(0x0200, int(self.mouse.native_down))

        self.mouse._send = fixture_input
        self.mouse.move = move
        self.g.update(Pose(), 0)
        for i in range(1, 4):
            self.g.update(Pose(8), i / 30)
        self.assertEqual(self.flags, [self.mouse.LEFT_DOWN])

        # Small palm motion while pressed is click jitter and must not select.
        for i in range(4, 8):
            self.g.update(Pose(8, palm=(0.5 + 0.0015 * (i - 3), 0.5)), i / 30)
        caret = self.send(self.edit, 0x00B0, 0, 0)
        self.assertEqual(caret & 0xffff, caret >> 16)  # an empty selection
        # The dragged pointer follows the hand's path 95 ms behind.
        for i in range(8, 20):
            self.g.update(Pose(8, palm=(0.506 + 0.006 * (i - 7), 0.5)), i / 30)
        selection = self.send(self.edit, 0x00B0, 0, 0)  # EM_GETSEL
        self.assertLess(selection & 0xffff, selection >> 16)

        for i in range(20, 25):
            self.g.update(Pose(palm=(0.59, 0.5)), i / 30)
        self.assertEqual(self.flags, [self.mouse.LEFT_DOWN, self.mouse.LEFT_UP])
        self.assertFalse(self.mouse.native_down)
        self.assertEqual(self.send(self.edit, 0x00B0, 0, 0), selection)

    def test_a_right_edge_drag_requires_a_recognized_scroll_view(self):
        self.surface = self.window
        origin = w.POINT(0, 0)
        client = w.RECT()
        self.user.GetClientRect(self.window, c.byref(client))
        self.user.ClientToScreen(self.window, c.byref(origin))
        right = origin.x + client.right
        self.point = right - 10, origin.y + client.bottom - 30  # below the edit control
        self.assertFalse(self.mouse.can_drag())  # a normal dialog has no scroll bar here
        self.assertFalse(self.mouse.left_down())
        self.mouse._class_name = lambda hwnd: "Chrome_RenderWidgetHostHWND"
        self.assertTrue(self.mouse.can_drag())
        self.assertTrue(self.mouse.left_down())
        self.mouse.left_up()
        self.assertEqual(self.flags, [self.mouse.LEFT_DOWN, self.mouse.LEFT_UP])
        self.flags.clear()
        self.point = right - 80, origin.y + client.bottom - 30  # ordinary content
        self.assertFalse(self.mouse.can_drag())
        self.assertFalse(self.mouse.left_down())
        self.assertEqual(self.flags, [])

    def test_text_surface_refuses_drag_and_scrolls_in_both_directions(self):
        self.assertFalse(self.mouse.left_down())
        self.send(self.edit, 0x00B6, 0, 55)  # EM_LINESCROLL
        baseline = self.send(self.edit, 0x00CE, 0, 0)  # EM_GETFIRSTVISIBLELINE
        self.assertGreater(baseline, 0)
        self.send(self.edit, 0x00B1, 2, 2)  # caret, empty selection
        before = self.send(self.edit, 0x00B0, 0, 0)
        for section, sign in enumerate((1, -1)):
            initial_line = self.send(self.edit, 0x00CE, 0, 0)
            for i in range(35):
                a = sign * math.tau * i / 34
                p = Pose(fingers=1, tip=(0.50 + 0.045 * math.cos(a), 0.46 + 0.033 * math.sin(a)))
                if i >= 9:
                    p.left_gap, p.depth = 0.21, 0.25
                self.g.update(p, (section * 35 + i) / 30)
            final_line = self.send(self.edit, 0x00CE, 0, 0)
            self.assertGreater(sign * (final_line - initial_line), 0)
            self.assertEqual(before, self.send(self.edit, 0x00B0, 0, 0))
        self.assertTrue(self.flags)
        self.assertEqual(set(self.flags), {self.mouse.WHEEL})
