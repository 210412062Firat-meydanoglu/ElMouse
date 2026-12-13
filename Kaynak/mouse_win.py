import ctypes
from ctypes import wintypes
import time


class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG), ("dy", wintypes.LONG),
        ("data", wintypes.DWORD), ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t),
    ]


class KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t),
    ]


class InputUnion(ctypes.Union):
    _fields_ = [("mouse", MouseInput), ("keyboard", KeyboardInput)]


class Input(ctypes.Structure):
    # INPUT: the union keeps the 40-byte size Windows expects on x64.
    _anonymous_ = ("union",)
    _fields_ = [("kind", wintypes.DWORD), ("union", InputUnion)]


class CursorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("cursor", ctypes.c_void_p), ("position", wintypes.POINT)]


_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.GetTickCount.restype = wintypes.DWORD


def input_tick():
    """Milliseconds on the clock Windows uses for input event times."""
    return _kernel.GetTickCount()


def enable_dpi_awareness():
    # Per-monitor DPI awareness (v2) exists from Windows 10 1703 on; older
    # systems get system DPI awareness instead of a crash at start.
    user = ctypes.windll.user32
    try:
        user.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        if user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except AttributeError:
        pass
    user.SetProcessDPIAware()


# Width of the strip at the right edge of a window's client area where a held
# left pinch may drag a self-drawn scroll bar (browsers, PDF viewers), at 96 DPI.
# Windows' own scroll bar is 17 px wide; the rest absorbs pointer jitter.
SCROLLBAR_STRIP = 24
# Content windows with a custom-drawn vertical scroll bar. Chromium's
# top-level frame is also used by arbitrary Electron apps and toolbars.
CUSTOM_SCROLL_VIEWS = {"Chrome_RenderWidgetHostHWND", "MozillaWindowClass", "SUMATRA_PDF_CANVAS", "AVPageView"}


class PowerThrottlingState(ctypes.Structure):
    _fields_ = [("version", wintypes.ULONG), ("control_mask", wintypes.ULONG), ("state_mask", wintypes.ULONG)]


def keep_full_speed():
    """Ask Windows not to slow ElMouse down while its window is hidden.

    When the window was minimized or covered by a full-screen program,
    Windows 11 throttled the process: hand tracking took 35 ms instead of
    16 ms and the camera loop fell from 30 to 13 FPS, so the pointer lagged.
    Opting out of execution-speed and timer-resolution throttling kept
    25-26 FPS in the same test. Returns whether Windows accepted it.
    """
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.SetProcessInformation.restype = wintypes.BOOL
    # PROCESS_POWER_THROTTLING_EXECUTION_SPEED | ..._IGNORE_TIMER_RESOLUTION, both turned off.
    state = PowerThrottlingState(1, 0x1 | 0x4, 0)
    return bool(kernel.SetProcessInformation(kernel.GetCurrentProcess(), 4,  # ProcessPowerThrottling
                                             ctypes.byref(state), ctypes.sizeof(state)))


def virtual_desktop(user):
    # Coordinates on displays above or to the left of the primary can be negative.
    return tuple(user.GetSystemMetrics(metric) for metric in (76, 77, 78, 79))


class WindowsMouse:
    LEFT_DOWN = 0x0002
    LEFT_UP = 0x0004
    RIGHT_DOWN = 0x0008
    RIGHT_UP = 0x0010
    WHEEL = 0x0800
    F8 = 0x77
    F9 = 0x78

    # A window that has not applied the last move within this time gets the
    # newest position anyway, for programs that adjust or ignore positions.
    WINDOW_MOVE_WAIT = 0.05
    # The second click of a double lands on the first one's point when the
    # pointer is still this close (at 96 DPI). In a recording, double-click
    # attempts landed within 2-13 px, separate clicks 18 px or more apart.
    DOUBLE_REACH = 16

    def __init__(self, route_pointer, free_drag=False):
        self.route_pointer = route_pointer
        self.free_drag = free_drag
        self.own_drag = False
        self.drag_window = None
        self.window_goal = self.window_sent = self.window_before = None
        self.window_sent_at = 0.0
        self.native_down = False
        self.pending_up = None
        # (point, press tick, release tick) of the last left click, and the
        # point and tick of a held native press, for double clicks.
        self.last_left = None
        self.press_started = None
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.user.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int]
        self.user.SendInput.restype = wintypes.UINT
        self.user.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        self.user.SetCursorPos.restype = wintypes.BOOL
        self.user.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        self.user.GetCursorPos.restype = wintypes.BOOL
        self.user.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self.user.GetAsyncKeyState.restype = ctypes.c_short
        self.user.WindowFromPoint.argtypes = [wintypes.POINT]
        self.user.WindowFromPoint.restype = wintypes.HWND
        self.user.GetForegroundWindow.argtypes = []
        self.user.GetForegroundWindow.restype = wintypes.HWND
        self.user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        self.user.GetAncestor.restype = wintypes.HWND
        self.user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        self.user.GetWindowTextW.restype = ctypes.c_int
        self.user.SendMessageTimeoutW.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
            wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t),
        ]
        self.user.SendMessageTimeoutW.restype = wintypes.LPARAM
        self.user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        self.user.IsZoomed.argtypes = [wintypes.HWND]
        self.user.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
        self.user.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        self.user.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        self.user.GetClassNameW.restype = ctypes.c_int
        self.user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        self.user.GetClientRect.restype = wintypes.BOOL
        self.user.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        self.user.ClientToScreen.restype = wintypes.BOOL
        if hasattr(self.user, "GetDpiForWindow"):
            self.user.GetDpiForWindow.argtypes = [wintypes.HWND]
            self.user.GetDpiForWindow.restype = wintypes.UINT
        self.user.GetCursorInfo.argtypes = [ctypes.POINTER(CursorInfo)]
        self.user.GetCursorInfo.restype = wintypes.BOOL
        self.user.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
        self.user.LoadCursorW.restype = ctypes.c_void_p
        self.user.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
        self.user.MapVirtualKeyW.restype = wintypes.UINT
        self.user.GetDoubleClickTime.restype = wintypes.UINT
        # A press for selecting text must come later than this after the click.
        self.double_click_ms = self.user.GetDoubleClickTime()
        self.double_click_time = self.double_click_ms / 1000

    def over_own_window(self):
        return bool(self.route_pointer())

    def over_catch(self):
        """Whether the pointer is on a spot that takes a pinch in reading mode (the mini camera window)."""
        return bool(self.route_pointer(probe_catch=True))

    def foreground_target(self):
        point = wintypes.POINT()
        if not self.user.GetCursorPos(ctypes.byref(point)):
            return None
        window = self.user.WindowFromPoint(point)
        target = self.user.GetAncestor(window, 2) if window else None
        if not target or target != self.user.GetForegroundWindow():
            return None
        title = ctypes.create_unicode_buffer(384)
        self.user.GetWindowTextW(target, title, len(title))
        return target, title.value

    def pressed(self, key):
        return bool(self.user.GetAsyncKeyState(key) & 0x8000)

    def move(self, x, y):
        left, top, width, height = virtual_desktop(self.user)
        px, py = left + round(x * (width - 1)), top + round(y * (height - 1))
        if not self.user.SetCursorPos(px, py):
            raise OSError("Windows imleç konumunu ayarlayamadı.")
        if self.drag_window is not None:
            self._move_window(px, py)

    def position(self):
        point = wintypes.POINT()
        if not self.user.GetCursorPos(ctypes.byref(point)):
            raise OSError("Windows imleç konumunu okuyamadı.")
        left, top, width, height = virtual_desktop(self.user)
        x = (point.x - left) / max(1, width - 1)
        y = (point.y - top) / max(1, height - 1)
        return max(0, min(1, x)), max(0, min(1, y))

    def _send(self, *events):
        """Send (flags, data) or (flags, data, timestamp) mouse events; 0 means now."""
        inputs = (Input * len(events))()
        for item, event in zip(inputs, events):
            item.kind = 0  # INPUT_MOUSE
            item.mouse = MouseInput(data=event[1], flags=event[0], time=event[2] if len(event) > 2 else 0)
        sent = self.user.SendInput(len(inputs), inputs, ctypes.sizeof(Input))
        return sent

    VK_CONTROL = 0x11
    KEY_UP = 0x0002
    SHORTCUT_KEYS = {"copy": 0x43, "paste": 0x56}  # Ctrl+C, Ctrl+V

    def _keys(self, strokes):
        inputs = (Input * len(strokes))()
        for item, (key, flags) in zip(inputs, strokes):
            item.kind = 1  # INPUT_KEYBOARD
            item.keyboard = KeyboardInput(vk=key, scan=self.user.MapVirtualKeyW(key, 0), flags=flags)
        return self.user.SendInput(len(inputs), inputs, ctypes.sizeof(Input))

    def shortcut(self, name):
        """Send Ctrl+C (copy) or Ctrl+V (paste) to the window with the keyboard focus."""
        key = self.SHORTCUT_KEYS[name]
        strokes = ((self.VK_CONTROL, 0), (key, 0), (key, self.KEY_UP), (self.VK_CONTROL, self.KEY_UP))
        sent = self._keys(strokes)
        if sent != len(strokes):
            # Never leave Ctrl (or the letter) held down after a refused input.
            self._keys(((key, self.KEY_UP), (self.VK_CONTROL, self.KEY_UP)))
            raise OSError("Windows kısayolu gönderemedi.")

    def _cursor(self):
        point = wintypes.POINT()
        return (point.x, point.y) if self.user.GetCursorPos(ctypes.byref(point)) else None

    def _press_stamp(self, double):
        """Timestamp for a left press: now, or for the second click of a double, just after the first.

        Windows makes a double click of two presses within its double-click
        time (0.5 s) and 2 px. A user's second pinch came 0.73-1.26 s later
        and a few pixels off, so the press goes to the first click's point and
        carries a time 30 ms after the first click ended.
        """
        now = input_tick()
        last, self.last_left = self.last_left, None
        if not double or last is None:
            return now
        (x, y), down, up = last
        point = self._cursor()
        reach = self.DOUBLE_REACH * self._dpi_scale(point)
        if point is None or max(abs(point[0] - x), abs(point[1] - y)) > reach:
            return now
        stamp = (up + 30) & 0xFFFFFFFF
        if ((stamp - down) & 0xFFFFFFFF) >= self.double_click_ms - 50 or ((now - stamp) & 0xFFFFFFFF) > 0x7FFFFFFF:
            return now
        if point != (x, y) and not self.user.SetCursorPos(x, y):
            return now
        return stamp

    def _dpi_scale(self, point):
        try:
            window = self.user.WindowFromPoint(wintypes.POINT(*point)) if point else None
            return (self.user.GetDpiForWindow(window) or 96) / 96 if window else 1.0
        except (AttributeError, OSError):
            return 1.0

    def click(self, button, double=False):
        # press=True: a right click on the mini window in reading mode is caught too.
        if self.route_pointer(click=button == "left", press=True):
            return
        down, up = (
            (self.LEFT_DOWN, self.LEFT_UP) if button == "left"
            else (self.RIGHT_DOWN, self.RIGHT_UP)
        )
        stamp = self._press_stamp(double) if button == "left" else 0
        if button != "left":
            self.last_left = None
        sent = self._send((down, 0, stamp), (up, 0, stamp))
        if sent != 2:
            if sent == 1:
                self.pending_up = up
                self.retry_release()
            raise OSError("Windows tıklamayı uygulayamadı.")
        if button == "left":
            self.last_left = self._cursor() or (0, 0), stamp, stamp

    def left_down(self, double=False):
        self.own_drag = bool(self.route_pointer(drag=True))
        if self.own_drag:
            return True
        if not self.free_drag:
            surface = self._surface_at_pointer()
            if surface is None:
                return False
            if surface[3] == 2:
                return self._grab_caption(surface[2], surface[0])
            if not self._is_scrollbar(surface):
                return False
            # A real button press, so the application drags its scroll bar.
        self._native_press(self._press_stamp(double))
        return True

    def _native_press(self, stamp):
        if self._send((self.LEFT_DOWN, 0, stamp)) != 1:
            raise OSError("Windows sol tuşa basamadı.")
        self.native_down = True
        self.press_started = self._cursor(), stamp

    def direct_press_available(self):
        return self.free_drag and not self.over_own_window()

    def press(self):
        """Hold the left button down at the pointer until left_up, to select text.

        Used after a clicked pinch was held still. Only where the program shows
        the text cursor (I-beam), so a held pinch cannot drag files, icons or
        other items to another place. Not on ElMouse's own window.
        """
        if self.over_own_window() or not self._text_cursor():
            return False
        self._native_press(self._press_stamp(False))
        return True

    def _text_cursor(self):
        info = CursorInfo(ctypes.sizeof(CursorInfo))
        if not self.user.GetCursorInfo(ctypes.byref(info)):
            return False
        return bool(info.flags & 0x1) and info.cursor == self.user.LoadCursorW(None, ctypes.c_void_p(32513))  # IDC_IBEAM

    def can_drag(self):
        if self.free_drag and not self.over_own_window():
            return True
        if self.route_pointer(probe_grip=True):
            return True
        surface = self._surface_at_pointer()
        return surface is not None and (surface[3] == 2 or self._is_scrollbar(surface))

    def _surface_at_pointer(self):
        point = wintypes.POINT()
        if not self.user.GetCursorPos(ctypes.byref(point)):
            return None
        hit_window = self.user.WindowFromPoint(point)
        window = self.user.GetAncestor(hit_window, 2) if hit_window else None
        if not window:
            return None
        packed = ctypes.c_int32((point.x & 0xffff) | ((point.y & 0xffff) << 16)).value
        hit = ctypes.c_size_t()
        # Query the actual surface. A child edit control may cover a custom header.
        if not self.user.SendMessageTimeoutW(hit_window, 0x0084, 0, packed, 0x0002, 35, ctypes.byref(hit)):
            return None
        if ctypes.c_ssize_t(hit.value).value == -1 and hit_window != window:  # HTTRANSPARENT
            if not self.user.SendMessageTimeoutW(window, 0x0084, 0, packed, 0x0002, 35, ctypes.byref(hit)):
                return None
        return point, hit_window, window, ctypes.c_ssize_t(hit.value).value

    def _class_name(self, window):
        name = ctypes.create_unicode_buffer(64)
        self.user.GetClassNameW(window, name, len(name))
        return name.value

    def _is_scrollbar(self, surface):
        """Whether a left press here may drag a scroll bar thumb.

        A plain drag on page content stays off; text is selected by holding a
        clicked pinch still first (see press). Standard scroll bars report
        themselves in the hit test. Browsers and
        PDF viewers draw the page scroll bar themselves at the right edge of
        the client area, so that strip counts as well.
        """
        point, hit_window, _, hit = surface
        if hit in (6, 7):  # HTHSCROLL, HTVSCROLL
            return True
        if hit != 1:  # HTCLIENT
            return False
        name = self._class_name(hit_window)
        if name == "ScrollBar":
            return True
        if name not in CUSTOM_SCROLL_VIEWS:
            return False
        rect = wintypes.RECT()
        if not self.user.GetClientRect(hit_window, ctypes.byref(rect)):
            return False
        corner, origin = wintypes.POINT(rect.right, rect.bottom), wintypes.POINT(0, 0)
        if not (self.user.ClientToScreen(hit_window, ctypes.byref(corner))
                and self.user.ClientToScreen(hit_window, ctypes.byref(origin))):
            return False
        try:
            dpi = self.user.GetDpiForWindow(hit_window) or 96
        except AttributeError:
            dpi = 96
        strip = round(SCROLLBAR_STRIP * dpi / 96)
        return corner.x - strip <= point.x < corner.x and origin.y <= point.y < corner.y

    def _grab_caption(self, window, point):
        rect = wintypes.RECT()
        if not self.user.GetWindowRect(window, ctypes.byref(rect)):
            return False
        self.drag_offset = point.x - rect.left, point.y - rect.top
        self.restore_fraction = None
        if self.user.IsZoomed(window):
            self.restore_fraction = self.drag_offset[0] / max(1, rect.right - rect.left)
            self.user.ShowWindowAsync(window, 9)  # SW_RESTORE
        self.drag_window = window
        self.window_goal = self.window_sent = self.window_before = None
        return True

    def _move_window(self, x, y):
        if self.restore_fraction is not None:
            if self.user.IsZoomed(self.drag_window):
                return
            rect = wintypes.RECT()
            if not self.user.GetWindowRect(self.drag_window, ctypes.byref(rect)):
                return
            self.drag_offset = round(self.restore_fraction * (rect.right - rect.left)), self.drag_offset[1]
            self.restore_fraction = None
        dx, dy = self.drag_offset
        self.window_goal = x - dx, y - dy
        self._push_window()

    def _push_window(self, force=False):
        """Send the newest position once the window has applied the last one.

        Moves are asynchronous: each request waits in the program's queue. A
        test window that needed 15 ms per move fell up to 450 ms behind when
        every pointer update (118 a second) was sent, and was still catching up
        half a second after the hand stopped. Sending only the newest position
        once the previous one is applied kept it within 43 ms.
        """
        goal = self.window_goal
        if goal is None or goal == self.window_sent:
            return
        rect = wintypes.RECT()
        if not self.user.GetWindowRect(self.drag_window, ctypes.byref(rect)):
            return
        here = rect.left, rect.top
        in_flight = (self.window_sent is not None and here == self.window_before
                     and time.perf_counter() - self.window_sent_at < self.WINDOW_MOVE_WAIT)
        if in_flight and not force:
            return
        # Move the window directly, without a button press that could reach the page.
        if not self.user.SetWindowPos(self.drag_window, None, goal[0], goal[1], 0, 0, 0x4015):
            raise OSError("Windows pencereyi taşıyamadı.")
        self.window_sent, self.window_before, self.window_sent_at = goal, here, time.perf_counter()

    def settle(self):
        """Deliver a window position that waited, also after the pointer stopped."""
        if self.drag_window is not None:
            self._push_window()

    def left_up(self):
        if self.own_drag:
            self.own_drag = False
            self.route_pointer(release=True)
            return
        if self.drag_window is not None:
            try:
                self._push_window(force=True)  # the window ends where the pointer is
            finally:
                self.drag_window = None
        if self.native_down:
            self.pending_up = self.LEFT_UP
            if not self.retry_release(self._release_stamp()):
                raise OSError("Windows sol tuşu bırakamadı.")
        else:
            self.last_left = None

    def _release_stamp(self):
        """Release time of a native press; a press that did not move is a click.

        A pinch is held longer than a mouse button (up to ~0.8 s for a click),
        which left no room for a second click inside Windows' double-click
        time. A click's release is dated at most 80 ms after its press.
        """
        started, self.press_started = self.press_started, None
        now = input_tick()
        point = self._cursor()
        if started is None or started[0] is None or point != started[0]:
            self.last_left = None
            return now
        down = started[1]
        stamp = now if ((now - down) & 0xFFFFFFFF) <= 80 else (down + 80) & 0xFFFFFFFF
        self.last_left = point, down, stamp
        return stamp

    def retry_release(self, stamp=0):
        if self.pending_up is None:
            return True
        if self._send((self.pending_up, 0, stamp)) != 1:
            return False
        if self.pending_up == self.LEFT_UP:
            self.native_down = False
        self.pending_up = None
        return True

    def scroll(self, steps):
        if self.route_pointer():
            return
        if self._send((self.WHEEL, (120 * steps) & 0xFFFFFFFF)) != 1:
            raise OSError("Windows kaydırmayı uygulayamadı.")
