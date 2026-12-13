import ctypes as c
from ctypes import wintypes as w
from queue import Empty, SimpleQueue

from mouse_win import virtual_desktop


WindowProc = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WindowClass(c.Structure):
    _fields_ = [
        ("style", w.UINT), ("proc", WindowProc), ("class_extra", c.c_int),
        ("window_extra", c.c_int), ("instance", w.HINSTANCE), ("icon", w.HICON),
        ("cursor", w.HANDLE), ("brush", w.HBRUSH), ("menu", w.LPCWSTR), ("name", w.LPCWSTR),
    ]


class PaintStruct(c.Structure):
    _fields_ = [
        ("hdc", w.HDC), ("erase", w.BOOL), ("rect", w.RECT), ("restore", w.BOOL),
        ("update", w.BOOL), ("reserved", c.c_byte * 32),
    ]


class BitmapInfo(c.Structure):
    _fields_ = [
        ("header_size", w.DWORD), ("width", w.LONG), ("height", w.LONG),
        ("planes", w.WORD), ("bit_count", w.WORD), ("compression", w.DWORD),
        ("image_size", w.DWORD), ("x_resolution", w.LONG), ("y_resolution", w.LONG),
        ("colors_used", w.DWORD), ("colors_important", w.DWORD), ("colors", w.DWORD),
    ]


def api(dll, name, result, *arguments):
    function = getattr(dll, name)
    function.restype = result
    function.argtypes = arguments
    return function


def colorref(rgb):
    red, green, blue = rgb
    return red | green << 8 | blue << 16


def window_attribute(hwnd, attribute, value):
    """DwmSetWindowAttribute with a DWORD value; False where Windows does not know the attribute."""
    try:
        set_attribute = api(c.WinDLL("dwmapi"), "DwmSetWindowAttribute", c.c_long,
                            w.HWND, w.DWORD, c.c_void_p, w.DWORD)
    except (AttributeError, OSError):
        return False
    data = w.DWORD(value)
    return set_attribute(hwnd, attribute, c.byref(data), c.sizeof(data)) == 0


def dark_frame(hwnd, background, text):
    """Dark title bar in the window's own colours (Windows 10 20H1+, caption colour on Windows 11).

    Older Windows versions reject the attributes; the default frame stays then.
    """
    if not window_attribute(hwnd, 20, 1):  # DWMWA_USE_IMMERSIVE_DARK_MODE
        window_attribute(hwnd, 19, 1)  # its number before Windows 10 20H1
    window_attribute(hwnd, 35, colorref(background))  # DWMWA_CAPTION_COLOR
    window_attribute(hwnd, 36, colorref(text))  # DWMWA_TEXT_COLOR
    window_attribute(hwnd, 34, colorref(background))  # DWMWA_BORDER_COLOR


def load_icon(path, user):
    """The window icon from an .ico file (big and small), or None."""
    if not path:
        return None
    load = api(user, "LoadImageW", w.HANDLE, w.HINSTANCE, w.LPCWSTR, w.UINT, c.c_int, c.c_int, w.UINT)
    big = load(None, str(path), 1, 0, 0, 0x0010 | 0x0040)  # IMAGE_ICON, LR_LOADFROMFILE | LR_DEFAULTSIZE
    small = load(None, str(path), 1, 16, 16, 0x0010)
    return (big, small) if big else None


class PreviewWindow:
    STYLE = 0x00CF0000
    DEFAULT_POSITION = -2147483648
    CLASS_NAME = "ElMousePreview"

    def __init__(self, title, width, height, clicks, grip=None, background=(0, 0, 0), text=(255, 255, 255),
                 icon=None, minimized=False):
        self.width, self.height = width, height
        self.clicks = clicks
        self.grip = grip
        self.gesture_events = SimpleQueue()
        # catch_point(x, y) says whether a hand pinch at that screen point is
        # ElMouse's own (the mini window in reading mode); catches counts them.
        self.catch_point = None
        self.catches = 0
        self.drag = None
        self.bitmap = None
        self.closed = False
        self.press = None
        self.info = BitmapInfo(40, width, -height, 1, 24)
        self.user = user = c.WinDLL("user32", use_last_error=True)
        self.gdi = gdi = c.WinDLL("gdi32", use_last_error=True)
        kernel = c.WinDLL("kernel32", use_last_error=True)
        self.instance = api(kernel, "GetModuleHandleW", w.HINSTANCE, w.LPCWSTR)(None)
        self.proc = WindowProc(self._dispatch)
        cursor = api(user, "LoadCursorW", w.HANDLE, w.HINSTANCE, c.c_void_p)(None, 32512)
        self.def_proc = api(user, "DefWindowProcW", c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        self.dwm_proc = api(
            c.WinDLL("dwmapi"), "DwmDefWindowProc", w.BOOL,
            w.HWND, w.UINT, w.WPARAM, w.LPARAM, c.POINTER(c.c_ssize_t),
        )
        self.destroy = api(user, "DestroyWindow", w.BOOL, w.HWND)
        self.rect = api(user, "GetClientRect", w.BOOL, w.HWND, c.POINTER(w.RECT))
        self.begin = api(user, "BeginPaint", w.HDC, w.HWND, c.POINTER(PaintStruct))
        self.end = api(user, "EndPaint", w.BOOL, w.HWND, c.POINTER(PaintStruct))
        self.invalidate = api(user, "InvalidateRect", w.BOOL, w.HWND, c.POINTER(w.RECT), w.BOOL)
        self.fill = api(user, "FillRect", c.c_int, w.HDC, c.POINTER(w.RECT), w.HBRUSH)
        # The bars around the picture take the window's own background colour.
        self.custom_brush = api(gdi, "CreateSolidBrush", w.HBRUSH, w.DWORD)(colorref(background))
        self.background = self.custom_brush or api(gdi, "GetStockObject", w.HBRUSH, c.c_int)(4)
        self.foreground_window = api(user, "GetForegroundWindow", w.HWND)
        self.stretch = api(
            gdi, "StretchDIBits", c.c_int, w.HDC, *(c.c_int,) * 8, c.c_void_p,
            c.POINTER(BitmapInfo), w.UINT, w.DWORD,
        )
        self.stretch_mode = api(gdi, "SetStretchBltMode", c.c_int, w.HDC, c.c_int)
        self.brush_origin = api(gdi, "SetBrushOrgEx", w.BOOL, w.HDC, c.c_int, c.c_int, c.c_void_p)
        self.peek = api(user, "PeekMessageW", w.BOOL, c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT)
        self.translate = api(user, "TranslateMessage", w.BOOL, c.POINTER(w.MSG))
        self.dispatch = api(user, "DispatchMessageW", c.c_ssize_t, c.POINTER(w.MSG))
        self.pointer = api(user, "GetCursorPos", w.BOOL, c.POINTER(w.POINT))
        self.window_from_point = api(user, "WindowFromPoint", w.HWND, w.POINT)
        self.to_client = api(user, "ScreenToClient", w.BOOL, w.HWND, c.POINTER(w.POINT))
        self.window_rect = api(user, "GetWindowRect", w.BOOL, w.HWND, c.POINTER(w.RECT))
        self.set_position = api(
            user, "SetWindowPos", w.BOOL, w.HWND, w.HWND, c.c_int,
            c.c_int, c.c_int, c.c_int, w.UINT,
        )
        self.show = api(user, "ShowWindow", w.BOOL, w.HWND, c.c_int)
        self.is_iconic = api(user, "IsIconic", w.BOOL, w.HWND)
        self.is_zoomed = api(user, "IsZoomed", w.BOOL, w.HWND)
        window_class = WindowClass(
            3, self.proc, 0, 0, self.instance, None, cursor, None, None, self.CLASS_NAME,
        )
        if not api(user, "RegisterClassW", w.WORD, c.POINTER(WindowClass))(c.byref(window_class)):
            raise c.WinError(c.get_last_error())
        # On a laptop with 125-200 % display scaling, a 1032 px window looked
        # tiny and its text unreadable. Size it by the display scale, within
        # the screen; Dashboard then draws at the same scale (render_scale).
        self.dpi_scale = self._system_dpi() / 96
        fit = min(self.dpi_scale, (user.GetSystemMetrics(0) - 56) / width,
                  (user.GetSystemMetrics(1) - 115) / height)
        bounds = w.RECT(0, 0, round(width * fit), round(height * fit))
        user.AdjustWindowRect(c.byref(bounds), self.STYLE, False)
        create = api(
            user, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
            c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, c.c_void_p,
        )
        self.hwnd = create(
            0, self.CLASS_NAME, title, self.STYLE, self.DEFAULT_POSITION, self.DEFAULT_POSITION,
            bounds.right - bounds.left, bounds.bottom - bounds.top, None, None, self.instance, None,
        )
        if not self.hwnd:
            raise c.WinError(c.get_last_error())
        dark_frame(self.hwnd, background, text)
        self.icons = icons = load_icon(icon, user)
        if icons:
            send = api(user, "SendMessageW", w.LPARAM, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
            send(self.hwnd, 0x0080, 1, icons[0])  # WM_SETICON, ICON_BIG
            send(self.hwnd, 0x0080, 0, icons[1] or icons[0])  # ICON_SMALL
        # Started with Windows: only a taskbar button, the window stays out of the way.
        self.show(self.hwnd, 7 if minimized else 5)  # SW_SHOWMINNOACTIVE / SW_SHOW
        self.set_foreground = api(user, "SetForegroundWindow", w.BOOL, w.HWND)

    def _system_dpi(self):
        try:
            dpi = api(self.user, "GetDpiForSystem", w.UINT)()  # Windows 10 1607 and later
        except AttributeError:
            dpi = 96
        return dpi if 72 <= dpi <= 480 else 96

    def render_scale(self):
        """Scale to draw the window contents at: the display scale, or less if the window is smaller.

        Rounded to quarters so that resizing does not redraw the controls all the time.
        """
        rect = w.RECT()
        if not self.rect(self.hwnd, c.byref(rect)) or not rect.right or not rect.bottom:
            return 1.0
        fit = min(rect.right / self.width, rect.bottom / self.height)
        return max(1.0, round(min(fit, self.dpi_scale, 3.0) * 4) / 4)

    def _viewport(self, hwnd):
        rect = w.RECT()
        self.rect(hwnd, c.byref(rect))
        scale = min(rect.right / self.width, rect.bottom / self.height)
        width, height = round(self.width * scale), round(self.height * scale)
        return rect, (rect.right - width) // 2, (rect.bottom - height) // 2, width, height

    def _coordinates(self, hwnd, x, y):
        _, left, top, width, height = self._viewport(hwnd)
        if left <= x < left + width and top <= y < top + height:
            return (x - left) * self.width // width, (y - top) * self.height // height
        return None

    @staticmethod
    def margins(rect, left, top, width, height):
        """Rectangles of the client area that the picture does not cover."""
        bars = (
            w.RECT(0, 0, rect.right, top),
            w.RECT(0, top + height, rect.right, rect.bottom),
            w.RECT(0, top, left, top + height),
            w.RECT(left + width, top, rect.right, top + height),
        )
        return [bar for bar in bars if bar.right > bar.left and bar.bottom > bar.top]

    def _paint(self, hwnd):
        paint = PaintStruct()
        dc = self.begin(hwnd, c.byref(paint))
        try:
            rect, left, top, width, height = self._viewport(hwnd)
            if self.bitmap is None or not (width and height):
                self.fill(dc, c.byref(rect), self.background)
            else:
                # Paint only the bars around the picture. Filling the whole
                # window first made the picture flash on every frame.
                for bar in self.margins(rect, left, top, width, height):
                    self.fill(dc, c.byref(bar), self.background)
                source_height, source_width = self.bitmap.shape[:2]
                self.info.width, self.info.height = source_width, -source_height
                if width < source_width:
                    # Shrinking with the default mode drops whole pixel rows and
                    # makes text unreadable; HALFTONE averages them.
                    self.stretch_mode(dc, 4)  # HALFTONE
                    self.brush_origin(dc, 0, 0, None)
                else:
                    # HALFTONE enlargement of a maximized window took 16-64 ms
                    # per frame on the window thread. Plain enlargement ~1 ms.
                    self.stretch_mode(dc, 3)  # COLORONCOLOR
                self.stretch(
                    dc, left, top, width, height, 0, 0, source_width, source_height,
                    self.bitmap.ctypes.data, c.byref(self.info), 0, 0x00CC0020,
                )
        finally:
            self.end(hwnd, c.byref(paint))

    def _dispatch(self, hwnd, message, wparam, lparam):
        if message == 0x000F:  # WM_PAINT
            self._paint(hwnd)
            return 0
        if message == 0x0014:  # WM_ERASEBKGND
            return 1
        if message in (0x0201, 0x0202):  # WM_LBUTTONDOWN / WM_LBUTTONUP
            x, y = c.c_short(lparam & 0xFFFF).value, c.c_short((lparam >> 16) & 0xFFFF).value
            point = self._coordinates(hwnd, x, y)
            if message == 0x0201:
                self.press = point
            else:
                if self.press and point and max(abs(a - b) for a, b in zip(self.press, point)) < 25:
                    self.clicks.put(point)
                self.press = None
            return 0
        if message == 0x0010 or (message == 0x0100 and wparam == 27):  # Close or Escape
            self.destroy(hwnd)
            return 0
        if message == 0x02E0:  # WM_DPICHANGED: moved to a display with another scale
            self.dpi_scale = (wparam & 0xFFFF) / 96 or self.dpi_scale
            suggested = c.cast(lparam, c.POINTER(w.RECT)).contents
            self.set_position(hwnd, None, suggested.left, suggested.top, suggested.right - suggested.left,
                              suggested.bottom - suggested.top, 0x0014)  # SWP_NOZORDER | SWP_NOACTIVATE
            return 0
        if message == 0x0002:  # WM_DESTROY
            self.closed = True
            return 0
        return self.def_proc(hwnd, message, wparam, lparam)

    def paint(self, bitmap):
        self.bitmap = bitmap
        self.invalidate(self.hwnd, None, False)

    def minimize(self):
        self.drag = None
        self.show(self.hwnd, 6)  # SW_MINIMIZE

    def minimized(self):
        return bool(self.is_iconic(self.hwnd))

    def bring_to_front(self):
        """Show the window (restored if it was minimized) and make it the active window."""
        if self.closed:
            return
        self.show(self.hwnd, 9 if self.minimized() else 5)  # SW_RESTORE / SW_SHOW
        self.set_foreground(self.hwnd)

    def foreground(self):
        """Whether the user is looking at this window: it is the active window and not minimized."""
        return not self.closed and self.foreground_window() == self.hwnd and not self.minimized()

    def pump(self):
        message = w.MSG()
        for _ in range(64):
            if not self.peek(c.byref(message), None, 0, 0, 1):
                break
            self.translate(c.byref(message))
            self.dispatch(c.byref(message))
        if not self.closed:
            self._pump_gestures()

    def _in_grip(self, logical):
        if self.grip is None or logical is None:
            return False
        x, y = logical
        left, top, right, bottom = self.grip
        return left <= x < right and top <= y < bottom

    def route_pointer(self, click=False, drag=False, release=False, probe_grip=False, probe_catch=False,
                      press=False):
        """Handle a hand click or drag on ElMouse's own window; returns whether it is ElMouse's.

        click: a left click, drag: a held left button, press: any click.
        """
        point = w.POINT()
        if release:
            self.gesture_events.put(("release", None))
            return True
        if not self.pointer(c.byref(point)):
            return False
        if self.window_from_point(point) != self.hwnd:
            # The mini window lets the mouse through, so Windows never names it:
            # its owner says whether a pinch there is ElMouse's own.
            caught = (probe_catch or click or drag or press) and self.catch_point is not None and bool(
                self.catch_point(point.x, point.y))
            if caught and not probe_catch:
                self.gesture_events.put(("catch", None))
            return caught
        if probe_catch:
            return False
        if probe_grip:
            return bool(self.to_client(self.hwnd, c.byref(point))
                        and self._in_grip(self._coordinates(self.hwnd, point.x, point.y)))
        if click or drag:
            self.gesture_events.put(("drag" if drag else "click", (point.x, point.y)))
        return True

    def _hit_test(self, x, y):
        packed = c.c_int32((x & 0xFFFF) | ((y & 0xFFFF) << 16)).value
        hit = c.c_ssize_t()
        if self.dwm_proc(self.hwnd, 0x0084, 0, packed, c.byref(hit)):
            return hit.value
        return self.def_proc(self.hwnd, 0x0084, 0, packed)

    def _pump_gestures(self):
        while True:
            try:
                action, point = self.gesture_events.get_nowait()
            except Empty:
                break
            if action == "release":
                self._follow_drag()
                self.drag = None
                continue
            if action == "catch":
                self.catches += 1
                continue
            hit = self._hit_test(*point)
            client = w.POINT(*point)
            logical = None
            if hit == 1 and self.to_client(self.hwnd, c.byref(client)):
                logical = self._coordinates(self.hwnd, client.x, client.y)
            if action == "drag":
                if hit == 2 or self._in_grip(logical):
                    self._start_drag(*point)
            elif logical:
                self.clicks.put(logical)
            elif hit == 8:
                self.minimize()
            elif hit == 9:
                self.show(self.hwnd, 9 if self.is_zoomed(self.hwnd) else 3)
            elif hit == 20:
                self.close()
                return
        self._follow_drag()

    def _start_drag(self, x, y):
        zoomed = self.is_zoomed(self.hwnd)
        if zoomed:
            self.show(self.hwnd, 9)  # SW_RESTORE
        rect = w.RECT()
        if not self.window_rect(self.hwnd, c.byref(rect)):
            return
        width = rect.right - rect.left
        offset = (width // 2, 15) if zoomed else (x - rect.left, y - rect.top)
        self.drag = offset, width, (rect.left, rect.top)

    def _follow_drag(self):
        if self.drag is None:
            return
        point = w.POINT()
        if not self.pointer(c.byref(point)):
            return
        (dx, dy), width, previous = self.drag
        left, top, desktop_width, desktop_height = virtual_desktop(self.user)
        x = max(left + 72 - width, min(left + desktop_width - 72, point.x - dx))
        y = max(top, min(top + desktop_height - 50, point.y - dy))
        if (x, y) != previous:
            self.set_position(self.hwnd, None, x, y, 0, 0, 0x0015)
            self.drag = (dx, dy), width, (x, y)

    def close(self):
        self.drag = None
        if not self.closed:
            self.destroy(self.hwnd)
        api(self.user, "UnregisterClassW", w.BOOL, w.LPCWSTR, w.HINSTANCE)(
            self.CLASS_NAME, self.instance,
        )
        if getattr(self, "custom_brush", None):
            api(self.gdi, "DeleteObject", w.BOOL, w.HBRUSH)(self.custom_brush)
            self.custom_brush = None
        if getattr(self, "icons", None):
            destroy_icon = api(self.user, "DestroyIcon", w.BOOL, w.HICON)
            for handle in set(self.icons):
                if handle:
                    destroy_icon(handle)
            self.icons = None


class MiniWindow:
    """A small camera view that stays on top in a screen corner, like a video call's picture-in-picture.

    Mouse input passes through it to the window below (layered and
    transparent to clicks), it never takes the focus and it has no taskbar
    button. It is painted from the same thread as the main window.
    """

    CLASS_NAME = "ElMouseMiniView"
    WIDTH, HEIGHT = 320, 180  # at 100 % display scale
    MARGIN = 16
    ALPHA = 240
    # While the pointer is on it or this close, it turns see-through, so the
    # buttons below it (a maximized window's close button) stay in sight.
    FADED_ALPHA = 56
    NEAR = 28

    def __init__(self):
        self.user = user = c.WinDLL("user32", use_last_error=True)
        self.gdi = gdi = c.WinDLL("gdi32", use_last_error=True)
        kernel = c.WinDLL("kernel32", use_last_error=True)
        self.instance = api(kernel, "GetModuleHandleW", w.HINSTANCE, w.LPCWSTR)(None)
        self.proc = WindowProc(self._dispatch)
        self.def_proc = api(user, "DefWindowProcW", c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        self.pointer = api(user, "GetCursorPos", w.BOOL, c.POINTER(w.POINT))
        self.set_alpha = api(user, "SetLayeredWindowAttributes", w.BOOL, w.HWND, w.DWORD, w.BYTE, w.DWORD)
        self.begin = api(user, "BeginPaint", w.HDC, w.HWND, c.POINTER(PaintStruct))
        self.end = api(user, "EndPaint", w.BOOL, w.HWND, c.POINTER(PaintStruct))
        self.invalidate = api(user, "InvalidateRect", w.BOOL, w.HWND, c.POINTER(w.RECT), w.BOOL)
        self.stretch = api(
            gdi, "StretchDIBits", c.c_int, w.HDC, *(c.c_int,) * 8, c.c_void_p,
            c.POINTER(BitmapInfo), w.UINT, w.DWORD,
        )
        self.show_window = api(user, "ShowWindow", w.BOOL, w.HWND, c.c_int)
        self.set_position = api(user, "SetWindowPos", w.BOOL, w.HWND, w.HWND, c.c_int, c.c_int, c.c_int,
                                c.c_int, w.UINT)
        self.work_area = api(user, "SystemParametersInfoW", w.BOOL, w.UINT, w.UINT, c.c_void_p, w.UINT)
        self.round_region = api(gdi, "CreateRoundRectRgn", w.HANDLE, *(c.c_int,) * 6)
        self.set_region = api(user, "SetWindowRgn", c.c_int, w.HWND, w.HANDLE, w.BOOL)
        self.destroy = api(user, "DestroyWindow", w.BOOL, w.HWND)
        window_class = WindowClass(3, self.proc, 0, 0, self.instance, None, None, None, None, self.CLASS_NAME)
        if not api(user, "RegisterClassW", w.WORD, c.POINTER(WindowClass))(c.byref(window_class)):
            raise c.WinError(c.get_last_error())
        create = api(
            user, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
            c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, c.c_void_p,
        )
        # WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE, WS_POPUP
        self.hwnd = create(0x08080000 | 0x08 | 0x80 | 0x20, self.CLASS_NAME, "ElMouse", 0x80000000,
                           0, 0, self.WIDTH, self.HEIGHT, None, None, self.instance, None)
        if not self.hwnd:
            raise c.WinError(c.get_last_error())
        self.alpha = self.ALPHA
        self.set_alpha(self.hwnd, 0, self.alpha, 2)  # LWA_ALPHA
        # Windows 11 rounds the corners itself; Windows 10 gets a rounded region.
        self.rounded_by_dwm = window_attribute(self.hwnd, 33, 2)  # DWMWA_WINDOW_CORNER_PREFERENCE, ROUND
        self.bitmap = None
        self.info = BitmapInfo(40, self.WIDTH, -self.HEIGHT, 1, 24)
        self.size = (self.WIDTH, self.HEIGHT)
        self.scale = 1.0
        self.bounds = None
        self.placed = None
        self.visible = False
        self.closed = False

    def _scale(self):
        """The primary display's scale (the window sits on the primary screen)."""
        try:
            dpi = api(self.user, "GetDpiForSystem", w.UINT)()  # Windows 10 1607 and later
        except AttributeError:
            dpi = 96
        return (dpi if 72 <= dpi <= 480 else 96) / 96

    def place(self, corner, aspect=16 / 9):
        """Size the window for the display scale and the picture's shape (width / height), and put it
        in a corner of the primary screen's work area.

        The work area leaves out the taskbar, wherever it is docked. Cheap
        to call every frame: it only moves the window when something changed.
        """
        work = w.RECT()
        if not self.work_area(0x0030, 0, c.byref(work), 0):  # SPI_GETWORKAREA
            work = w.RECT(0, 0, self.user.GetSystemMetrics(0), self.user.GetSystemMetrics(1))
        scale = self._scale()
        aspect = min(2.0, max(1.25, aspect))  # 4:3 and 16:10 cameras get a taller window than 16:9
        placed = (corner, scale, round(aspect, 3), work.left, work.top, work.right, work.bottom)
        if self.placed == placed:
            return
        # 24-bit bitmap rows must be a multiple of 4 bytes: keep the width a multiple of 4.
        width = round(self.WIDTH * scale / 4) * 4
        height, margin = round(width / aspect), round(self.MARGIN * scale)
        x = work.left + margin if corner.endswith("left") else work.right - margin - width
        y = work.top + margin if corner.startswith("top") else work.bottom - margin - height
        # HWND_TOPMOST, SWP_NOACTIVATE
        self.set_position(self.hwnd, w.HWND(-1), x, y, width, height, 0x0010)
        if not self.rounded_by_dwm:
            radius = round(14 * scale)
            self.set_region(self.hwnd, self.round_region(0, 0, width + 1, height + 1, radius, radius), True)
        self.size, self.scale = (width, height), scale
        self.bounds = (x, y, x + width, y + height)
        self.placed = placed

    def fade(self):
        """See-through while the pointer is on or near the window, solid otherwise."""
        if self.bounds is None or self.closed:
            return
        point = w.POINT()
        near = round(self.NEAR * self.scale)
        x1, y1, x2, y2 = self.bounds
        close = bool(self.pointer(c.byref(point))) and (x1 - near <= point.x < x2 + near
                                                         and y1 - near <= point.y < y2 + near)
        alpha = self.FADED_ALPHA if close else self.ALPHA
        if alpha != self.alpha:
            self.set_alpha(self.hwnd, 0, alpha, 2)
            self.alpha = alpha

    def show(self, visible):
        if visible == self.visible or self.closed:
            return
        if visible:
            self.show_window(self.hwnd, 4)  # SW_SHOWNOACTIVATE
            self.set_position(self.hwnd, w.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # stay on top
        else:
            self.show_window(self.hwnd, 0)  # SW_HIDE
        self.visible = visible

    def paint(self, bitmap):
        self.bitmap = bitmap
        self.invalidate(self.hwnd, None, False)

    def _dispatch(self, hwnd, message, wparam, lparam):
        if message == 0x000F:  # WM_PAINT
            paint = PaintStruct()
            dc = self.begin(hwnd, c.byref(paint))
            try:
                if self.bitmap is not None:
                    height, width = self.bitmap.shape[:2]
                    self.info.width, self.info.height = width, -height
                    self.stretch(dc, 0, 0, width, height, 0, 0, width, height,
                                 self.bitmap.ctypes.data, c.byref(self.info), 0, 0x00CC0020)
            finally:
                self.end(hwnd, c.byref(paint))
            return 0
        if message == 0x0014:  # WM_ERASEBKGND
            return 1
        if message == 0x0084:  # WM_NCHITTEST: never a target of the mouse
            return -1  # HTTRANSPARENT
        if message == 0x0021:  # WM_MOUSEACTIVATE
            return 3  # MA_NOACTIVATE
        if message == 0x0002:  # WM_DESTROY
            self.closed = True
            return 0
        return self.def_proc(hwnd, message, wparam, lparam)

    def close(self):
        if not self.closed:
            self.destroy(self.hwnd)
        api(self.user, "UnregisterClassW", w.BOOL, w.LPCWSTR, w.HINSTANCE)(self.CLASS_NAME, self.instance)


class NotifyIconData(c.Structure):
    """NOTIFYICONDATAW (Windows Vista and later layout)."""

    _fields_ = [
        ("size", w.DWORD), ("hwnd", w.HWND), ("id", w.UINT), ("flags", w.UINT), ("callback", w.UINT),
        ("icon", w.HICON), ("tip", w.WCHAR * 128), ("state", w.DWORD), ("state_mask", w.DWORD),
        ("info", w.WCHAR * 256), ("version", w.UINT), ("info_title", w.WCHAR * 64), ("info_flags", w.DWORD),
        ("guid", c.c_byte * 16), ("balloon_icon", w.HICON),
    ]


class TrayIcon:
    """ElMouse's icon in the notification area, next to the clock.

    A left click asks to show the window, a right click to open the menu
    (events: "left", "right"). It belongs to a hidden window of its own and is
    added again when Explorer restarts. Pumped by the main window's loop.
    """

    CLASS_NAME = "ElMouseTray"
    CALLBACK = 0x8001  # WM_APP + 1

    def __init__(self, icon_path, tip):
        self.user = user = c.WinDLL("user32", use_last_error=True)
        self.shell = c.WinDLL("shell32", use_last_error=True)
        kernel = c.WinDLL("kernel32", use_last_error=True)
        self.instance = api(kernel, "GetModuleHandleW", w.HINSTANCE, w.LPCWSTR)(None)
        self.events = SimpleQueue()
        self.proc = WindowProc(self._dispatch)
        self.def_proc = api(user, "DefWindowProcW", c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        self.notify = api(self.shell, "Shell_NotifyIconW", w.BOOL, w.DWORD, c.POINTER(NotifyIconData))
        self.taskbar_created = api(user, "RegisterWindowMessageW", w.UINT, w.LPCWSTR)("TaskbarCreated")
        window_class = WindowClass(0, self.proc, 0, 0, self.instance, None, None, None, None, self.CLASS_NAME)
        if not api(user, "RegisterClassW", w.WORD, c.POINTER(WindowClass))(c.byref(window_class)):
            raise c.WinError(c.get_last_error())
        create = api(
            user, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
            c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, c.c_void_p,
        )
        # A hidden tool window: it owns the icon and the menu, never shows itself.
        self.hwnd = create(0x80, self.CLASS_NAME, "ElMouse", 0, 0, 0, 0, 0, None, None, self.instance, None)
        if not self.hwnd:
            error = c.WinError(c.get_last_error())
            self._unregister()
            raise error
        self.own_icon = False
        self.icon = None
        if icon_path:
            size = user.GetSystemMetrics(49), user.GetSystemMetrics(50)  # SM_CXSMICON, SM_CYSMICON
            load = api(user, "LoadImageW", w.HANDLE, w.HINSTANCE, w.LPCWSTR, w.UINT, c.c_int, c.c_int, w.UINT)
            self.icon = load(None, str(icon_path), 1, size[0], size[1], 0x0010)  # IMAGE_ICON, LR_LOADFROMFILE
            self.own_icon = bool(self.icon)
        if not self.icon:
            self.icon = api(user, "LoadIconW", w.HICON, w.HINSTANCE, c.c_void_p)(None, 32512)  # IDI_APPLICATION
        self.data = NotifyIconData()
        self.data.size = c.sizeof(NotifyIconData)
        self.data.hwnd = self.hwnd
        self.data.id = 1
        self.data.flags = 0x1 | 0x2 | 0x4  # NIF_MESSAGE | NIF_ICON | NIF_TIP
        self.data.callback = self.CALLBACK
        self.data.icon = self.icon
        self.data.tip = tip[:127]
        self.closed = False
        self.added = bool(self.notify(0, c.byref(self.data)))  # NIM_ADD

    def set_tip(self, tip):
        if self.closed or self.data.tip == tip[:127]:
            return
        self.data.tip = tip[:127]
        if self.added:
            self.notify(1, c.byref(self.data))  # NIM_MODIFY

    def menu(self, items):
        """Show a menu at the pointer and wait for a choice.

        items: (command id, text, checked) or None for a line. Returns the
        chosen id, or 0 when the menu was closed without a choice.
        """
        user = self.user
        create_menu = api(user, "CreatePopupMenu", w.HMENU)
        append = api(user, "AppendMenuW", w.BOOL, w.HMENU, w.UINT, c.c_size_t, w.LPCWSTR)
        track = api(user, "TrackPopupMenu", w.BOOL, w.HMENU, w.UINT, c.c_int, c.c_int, c.c_int, w.HWND, c.c_void_p)
        menu = create_menu()
        if not menu:
            return 0
        try:
            for item in items:
                if item is None:
                    append(menu, 0x0800, 0, None)  # MF_SEPARATOR
                else:
                    number, text, checked = item
                    append(menu, 0x0008 if checked else 0, number, text)  # MF_STRING (| MF_CHECKED)
            point = w.POINT()
            api(user, "GetCursorPos", w.BOOL, c.POINTER(w.POINT))(c.byref(point))
            # The owner must be in front, or the menu does not close when clicking elsewhere.
            api(user, "SetForegroundWindow", w.BOOL, w.HWND)(self.hwnd)
            # TPM_RETURNCMD | TPM_NONOTIFY | TPM_RIGHTBUTTON | TPM_BOTTOMALIGN | TPM_RIGHTALIGN
            choice = track(menu, 0x0100 | 0x0080 | 0x0002 | 0x0020 | 0x0008, point.x, point.y, 0, self.hwnd, None)
            api(user, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)(self.hwnd, 0, 0, 0)  # WM_NULL
            return int(choice)
        finally:
            api(user, "DestroyMenu", w.BOOL, w.HMENU)(menu)

    def _dispatch(self, hwnd, message, wparam, lparam):
        if message == self.CALLBACK:
            event = lparam & 0xFFFF
            if event == 0x0202:  # WM_LBUTTONUP
                self.events.put("left")
            elif event == 0x0205:  # WM_RBUTTONUP
                self.events.put("right")
            return 0
        if message == self.taskbar_created and not self.closed:
            # Explorer restarted and forgot every icon.
            self.added = bool(self.notify(0, c.byref(self.data)))
            return 0
        return self.def_proc(hwnd, message, wparam, lparam)

    def _unregister(self):
        api(self.user, "UnregisterClassW", w.BOOL, w.LPCWSTR, w.HINSTANCE)(self.CLASS_NAME, self.instance)

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.added:
            self.notify(2, c.byref(self.data))  # NIM_DELETE
            self.added = False
        if self.own_icon:
            api(self.user, "DestroyIcon", w.BOOL, w.HICON)(self.icon)
        api(self.user, "DestroyWindow", w.BOOL, w.HWND)(self.hwnd)
        self._unregister()
