"""ElMouse window contents: a dark, card-based layout drawn with Pillow.

Everything is laid out on a 1120 x 700 grid and drawn at the display scale.
Each clickable part registers its rectangle while it is drawn, so a mouse
click and a hand click on the window reach the same control (Dashboard.hit).
The background, the header and the side card are cached and only redrawn
when a setting changes. Text is drawn only when it changes: the action card,
the status line and the labels over the picture are cached as pixels. A
camera frame then costs a shrink, the hand joints and a few array copies
(about 1 ms instead of 7 ms for a 1080p frame).
"""
from dataclasses import dataclass, fields
import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from i18n import Texts
from vision import CONNECTIONS

WIDTH, HEIGHT = 1120, 700

BG = (15, 18, 22)
CARD = (23, 27, 33)
CARD_EDGE = (37, 42, 50)
CONTROL = (35, 40, 48)
CONTROL_EDGE = (52, 58, 68)
TEXT = (242, 244, 247)
MUTED = (152, 162, 179)
SUBTLE = (104, 114, 132)
ACCENT = (90, 200, 250)
ACCENT_INK = (4, 26, 38)
ACCENT_CHIP = (62, 165, 212)
SUCCESS = (74, 222, 128)
WARNING = (251, 191, 36)
DANGER = (248, 113, 113)
PICTURE = (9, 11, 14)

GRIP = (24, 10, 640, 66)  # the header area that moves the window with a held hand pinch
CAMERA_CARD = (24, 80, 744, 485)
NOW_CARD = (24, 501, 744, 620)
STATUS_LINE = (24, 638, 748, 666)
SIDE_CARD = (764, 80, 1096, 684)
READING = (772, 18, 876, 58)
START = (888, 18, 1044, 58)
SETTINGS = (1056, 18, 1096, 58)
SIDE_LEFT, SIDE_RIGHT = 788, 1072

ICONS = {"settings": "\ue713", "play": "\ue768", "pause": "\ue769", "close": "\ue711", "camera": "\ue722",
         "switch": "\ue8ab", "warning": "\ue7ba", "mouse": "\ue962", "pointer": "\ue8b0", "tap": "\ue815",
         "more": "\ue712", "move": "\ue7c2", "scroll": "\ue8cb", "copy": "\ue8c8", "book": "\ue736",
         "link": "\ue8a7"}
SPEEDS = ("slow", "normal", "fast")
MINI_CORNERS = ("off", "top-left", "top-right")
SETTINGS_TABS = ("control", "app")
# Gesture rows that do nothing in reading mode.
CLICK_ROWS = ("g_left", "g_right", "g_drag", "g_move", "g_copy")
FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
FONT_FILES = {"regular": "segoeui.ttf", "semibold": "seguisb.ttf", "bold": "segoeuib.ttf"}
WEIGHTS = {"regular": 400, "semibold": 600, "bold": 700}


def hand_color(state, active):
    if state == "tracked":
        return SUCCESS
    if state == "edge":
        return WARNING
    if state == "lost" and active:
        return DANGER
    return SUBTLE


@dataclass
class View:
    """What the window shows for one frame."""

    snapshot: object = None
    camera_message: str = ""
    camera_error: bool = False
    camera_label: str = None
    active: bool = False
    mode: str = "El bekleniyor"
    tracking_error: str = None
    notice: str = ""
    model_message: str = ""
    fps: float = 0.0
    backend: str = None
    hint: str = None
    hand_state: str = "none"
    edges: tuple = ()
    sensitivity: str = "normal"
    reversed_scroll: bool = False
    free_drag: bool = True
    shortcuts: bool = True
    intent_enabled: bool = False
    intent_available: bool = False
    calibrating: bool = False
    analyzing: bool = False
    can_analyze: bool = False
    model_files: bool = False
    lfm_status: str = ""
    lfm_message: str = ""
    settings_open: bool = False
    mini_camera: str = "top-right"
    sound: bool = True
    tracking_ms: float = None  # median hand tracking time; the frame's own time when not given
    reading: bool = False
    settings_tab: str = "control"
    autostart: bool = False
    autostart_available: bool = False
    version: str = ""

    def key(self):
        """Everything that changes the picture: the values, and which camera frame."""
        return (id(self.snapshot),) + tuple(getattr(self, f.name) for f in fields(self) if f.name != "snapshot")

    def base_key(self):
        """What the cached background (header, cards, side card) depends on."""
        return (self.settings_open, self.active, self.sensitivity, self.reversed_scroll, self.free_drag,
                self.shortcuts, self.intent_enabled, self.intent_available, self.calibrating, self.analyzing,
                self.can_analyze and self.settings_open, self.model_files, self.lfm_status,
                self.lfm_message if self.settings_open else "", self.mini_camera, self.sound, self.reading,
                self.settings_tab, self.autostart, self.autostart_available, self.version)


def action_texts(view, texts):
    """Title, explanation and accent colour of the card under the camera."""
    if view.tracking_error:
        return texts("problem"), texts.say(view.tracking_error), DANGER
    if view.calibrating:
        return texts("calibrating"), texts.say(view.notice), ACCENT
    if not view.active:
        return texts("paused"), texts.say(view.notice) or texts("tip_paused"), SUBTLE
    title = texts.say(view.mode)
    if view.notice:
        return title, texts.say(view.notice), ACCENT
    if view.hand_state == "edge":
        return title, texts("tip_edge"), WARNING
    if view.hand_state == "lost":
        return title, texts("tip_lost"), WARNING
    if view.model_message:
        return title, texts.say(view.model_message), ACCENT
    return title, texts("tip_reading" if view.reading else "tip_pointer"), ACCENT


def status_text(view, texts):
    """The status line under the action card: a warning, or frame rate and tracking time."""
    if view.snapshot is None:
        return None, MUTED
    if view.hint:
        return view.hint, WARNING
    if not view.fps:
        return None, MUTED
    parts = [f"{view.fps:.0f} FPS"]
    if view.backend:
        parts.append(view.backend)
    ms = view.tracking_ms if view.tracking_ms is not None else view.snapshot.inference_ms
    parts.append(texts("tracking_ms", ms=f"{ms:.0f}"))
    return "  ·  ".join(parts), MUTED


def shrink(image, width, height):
    """A new picture of `image` at (width, height).

    Large reductions first halve the picture with INTER_AREA's fast integer
    path and then take one short linear step: within about one grey level of
    a full INTER_AREA reduction, at a sixth of its time (0.5 ms instead of
    3 ms for a 1080p frame). Never returns the camera's own array, since the
    hand joints are drawn on the result.
    """
    if image.shape[1] < width or image.shape[0] < height:
        return cv2.resize(image, (width, height), interpolation=cv2.INTER_LINEAR)
    while image.shape[1] >= 2 * width and image.shape[0] >= 2 * height:
        image = cv2.resize(image, (image.shape[1] // 2, image.shape[0] // 2), interpolation=cv2.INTER_AREA)
    return cv2.resize(image, (width, height), interpolation=cv2.INTER_LINEAR)


def blend(canvas, sprite, x, y):
    """Put a sprite (what stays of the picture, premultiplied colour) on a BGR canvas at pixel (x, y)."""
    keep, color = sprite
    height, width = keep.shape[:2]
    region = canvas[y:y + height, x:x + width]
    if region.shape[:2] != (height, width):
        return
    canvas[y:y + height, x:x + width] = (region * keep + color + 0.5).astype(np.uint8)


def pill_sprite(size, radius, alpha, items):
    """A translucent black pill with opaque items on it, ready for blend().

    `items` are (draw, colour) pairs: draw(ImageDraw, fill) paints one item.
    Each item is drawn twice, once in colour on black (premultiplied colour)
    and once in white (its coverage).
    """
    width, height = size
    big = Image.new("L", (width * 4, height * 4), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, width * 4 - 1, height * 4 - 1), radius * 4, fill=alpha)
    pill = np.asarray(big.resize(size, Image.LANCZOS), np.float32)[..., None] / 255
    color, cover = Image.new("RGB", size), Image.new("L", size)
    draw_color, draw_cover = ImageDraw.Draw(color), ImageDraw.Draw(cover)
    for draw, fill in items:
        draw(draw_color, fill)
        draw(draw_cover, 255)
    coverage = np.asarray(cover, np.float32)[..., None] / 255
    keep = (1 - pill) * (1 - coverage)
    return keep, np.ascontiguousarray(np.asarray(color, np.float32)[..., ::-1])


def landmark_points(hand, x, y, width, height):
    return [(x + px * width, y + py * height) for px, py in hand.points]


def draw_landmarks(image, hand, thickness, tip_radius):
    """Hand joints on a BGR picture, anti-aliased."""
    height, width = image.shape[:2]
    points = [(int(round(px * width * 16)), int(round(py * height * 16))) for px, py in hand.points]
    color = ACCENT[::-1]
    for first, second in CONNECTIONS:
        cv2.line(image, points[first], points[second], color, thickness, cv2.LINE_AA, 4)
    for index, point in enumerate(points):
        tip = index in (4, 8, 12, 16, 20)
        radius = tip_radius if tip else max(2, tip_radius // 2)
        cv2.circle(image, point, radius * 16, color, -1, cv2.LINE_AA, 4)
        if tip:
            cv2.circle(image, point, max(1, radius // 2) * 16, TEXT[::-1], -1, cv2.LINE_AA, 4)


class Dashboard:
    """The window contents, drawn at `scale` (1.0 = 1120 x 700 pixels)."""

    def __init__(self, scale=1.0, texts=None):
        self.scale = scale
        self.texts = texts or Texts("tr")
        # 24-bit bitmap rows must be a multiple of 4 bytes: keep the width a multiple of 4.
        self.size = (round(WIDTH * scale / 4) * 4, round(HEIGHT * scale))
        self.fonts, self.masks = {}, {}
        self.variable = (FONT_DIR / "SegUIVar.ttf").is_file()
        icons = FONT_DIR / "SegoeIcons.ttf"  # Windows 11; Windows 10 has Segoe MDL2 Assets
        self.icon_file = icons if icons.is_file() else FONT_DIR / "segmdl2.ttf"
        self.has_icons = self.icon_file.is_file()  # without either font the controls show text only
        self.base = self.base_key = self.base_bgr = None
        self.base_hits, self.hits, self.camera_hits, self.patch_hits = [], [], [], []
        self.overflow = []
        self.settings_bottom = None
        self.patches, self.sprites = {}, {}
        self.canvas = Image.new("RGB", self.size, BG)
        self.draw = ImageDraw.Draw(self.canvas)

    # ----- drawing primitives (logical coordinates) ---------------------------------------------
    def px(self, value):
        return max(1, round(value * self.scale))

    def box(self, bounds):
        return tuple(round(value * self.scale) for value in bounds)

    def font(self, size, weight="regular"):
        key = (size, weight)
        if key not in self.fonts:
            pixels = max(6, round(size * self.scale))
            font = None
            if self.variable:
                try:
                    font = ImageFont.truetype(str(FONT_DIR / "SegUIVar.ttf"), pixels)
                    values = []
                    for axis in font.get_variation_axes():
                        name = axis.get("name", b"")
                        name = (name.decode("latin-1") if isinstance(name, bytes) else str(name)).lower()
                        if name.startswith("weight"):
                            values.append(WEIGHTS[weight])
                        elif name.startswith("optical"):
                            values.append(min(axis["maximum"], max(axis["minimum"], size * 0.75)))
                        else:
                            values.append(axis.get("default", axis["minimum"]))
                    font.set_variation_by_axes(values)
                except (OSError, KeyError, ValueError, AttributeError):
                    font = None
            if font is None:
                font = ImageFont.truetype(str(FONT_DIR / FONT_FILES[weight]), pixels)
            self.fonts[key] = font
        return self.fonts[key]

    def icon_font(self, size):
        key = (size, "icon")
        if key not in self.fonts:
            self.fonts[key] = ImageFont.truetype(str(self.icon_file), max(6, round(size * self.scale)))
        return self.fonts[key]

    def measure(self, value, size, weight="regular"):
        return self.font(size, weight).getlength(value) / self.scale

    def fit(self, value, size, weight, width):
        """The text, shortened with "…" so it fits `width`."""
        if self.measure(value, size, weight) <= width:
            return value
        while value and self.measure(value + "…", size, weight) > width:
            value = value[:-1]
        return value.rstrip() + "…"

    def text(self, xy, value, size, color, weight="regular", anchor="la", width=None):
        if width is not None:
            value = self.fit(value, size, weight, width)
        x, y = xy
        self.draw.text((round(x * self.scale), round(y * self.scale)), value, fill=color,
                       font=self.font(size, weight), anchor=anchor)

    def icon(self, center, name, size, color):
        if not self.has_icons:
            return
        x, y = center
        self.draw.text((round(x * self.scale), round(y * self.scale)), ICONS[name], fill=color,
                       font=self.icon_font(size), anchor="mm")

    def wrap(self, value, width, size=14, limit=None, weight="regular"):
        """Lines of `value` that fit `width`; overlong words are split, the last allowed line ends with "…"."""
        font = self.font(size, weight)
        width = width * self.scale
        rows, line = [], ""
        for word in (value or "").split():
            while font.getlength(word) > width and len(word) > 1:
                cut = len(word) - 1
                while cut > 1 and font.getlength(word[:cut]) > width:
                    cut -= 1
                if line:
                    rows.append(line)
                    line = ""
                rows.append(word[:cut])
                word = word[cut:]
            candidate = f"{line} {word}".strip()
            if line and font.getlength(candidate) > width:
                rows.append(line)
                line = word
            else:
                line = candidate
        if line:
            rows.append(line)
        if limit is not None and len(rows) > limit:
            rows = rows[:limit]
            last = rows[-1]
            while last and font.getlength(last + "…") > width:
                last = last[:-1]
            rows[-1] = last.rstrip() + "…"
        return rows

    def _mask(self, width, height, radius, ring=0, alpha=255):
        """An anti-aliased rounded rectangle (or its outline) as a mask, drawn 4x and scaled down."""
        key = (width, height, radius, ring, alpha)
        if key not in self.masks:
            factor = 4
            big = Image.new("L", (width * factor, height * factor), 0)
            draw = ImageDraw.Draw(big)
            draw.rounded_rectangle((0, 0, width * factor - 1, height * factor - 1), radius * factor, fill=alpha)
            if ring:
                inset = ring * factor
                draw.rounded_rectangle((inset, inset, width * factor - 1 - inset, height * factor - 1 - inset),
                                       max(0, radius - ring) * factor, fill=0)
            self.masks[key] = big.resize((width, height), Image.LANCZOS)
        return self.masks[key]

    def shape(self, bounds, radius, fill=None, outline=None, alpha=255):
        x1, y1, x2, y2 = self.box(bounds)
        width, height = x2 - x1, y2 - y1
        if width <= 0 or height <= 0:
            return
        r = max(0, min(round(radius * self.scale), width // 2, height // 2))
        if fill is not None:
            self.canvas.paste(fill, (x1, y1, x2, y2), self._mask(width, height, r, alpha=alpha))
        if outline is not None:
            self.canvas.paste(outline, (x1, y1, x2, y2), self._mask(width, height, r, max(1, round(self.scale))))

    def _check_fit(self, label, used, room):
        if used > room:
            self.overflow.append((label, round(used), round(room)))

    # ----- controls -------------------------------------------------------------------------------
    def button(self, bounds, label, name, style="secondary", icon=None, enabled=True, size=13, keycap=None,
               target=None):
        styles = {"primary": (ACCENT, ACCENT_INK, None, ACCENT_CHIP),
                  "secondary": (CONTROL, TEXT, CONTROL_EDGE, CARD),
                  "selected": (CONTROL, ACCENT, ACCENT, CARD)}  # a switch that is on
        fill, ink, edge, chip = styles[style]
        if not enabled:
            fill, ink, edge, chip = CARD, SUBTLE, CARD_EDGE, CARD
        self.shape(bounds, 10, fill, edge)
        x1, y1, x2, y2 = bounds
        cy = (y1 + y2) / 2
        label_width = self.measure(label, size, "semibold")
        show_icon = bool(icon and self.has_icons)
        icon_width = size + 9 if show_icon else 0
        cap_width = self.measure(keycap, 11, "semibold") + 14 if keycap else 0
        total = icon_width + label_width + (cap_width + 10 if keycap else 0)
        x = (x1 + x2) / 2 - total / 2
        if show_icon:
            self.icon((x + size / 2 + 1, cy + 0.5), icon, size + 2, ink)
            x += icon_width
        self.text((x, cy), label, size, ink, "semibold", anchor="lm")
        x += label_width + 10
        if keycap:
            self.shape((x, cy - 10, x + cap_width, cy + 10), 6, chip)
            self.text((x + cap_width / 2, cy), keycap, 11, ink if style == "primary" else MUTED, "semibold",
                      anchor="mm")
        self._check_fit(label, total, x2 - x1 - 16)
        if enabled and name:
            (self.hits if target is None else target).append((name, bounds))

    def segmented(self, bounds, options, selected, prefix):
        self.shape(bounds, 9, CONTROL, CONTROL_EDGE)
        x1, y1, x2, y2 = bounds
        width = (x2 - x1) / len(options)
        for index, (value, label) in enumerate(options):
            left = x1 + index * width
            segment = (left + 3, y1 + 3, left + width - 3, y2 - 3)
            chosen = value == selected
            if chosen:
                self.shape(segment, 7, ACCENT)
            self.text((left + width / 2, (y1 + y2) / 2), label, 12.5, ACCENT_INK if chosen else MUTED,
                      "semibold", anchor="mm")
            self._check_fit(label, self.measure(label, 12.5, "semibold"), width - 10)
            self.hits.append((f"{prefix}:{value}", (left, y1, left + width, y2)))

    def toggle_row(self, y, label, on, name, enabled=True, height=40):
        self.text((SIDE_LEFT, y + height / 2), label, 13.5, TEXT if enabled else SUBTLE, anchor="lm")
        self._check_fit(label, self.measure(label, 13.5), SIDE_RIGHT - SIDE_LEFT - 60)
        x2, y1 = SIDE_RIGHT, y + height / 2 - 11
        x1, y2 = x2 - 40, y1 + 22
        track = (ACCENT if on else CONTROL) if enabled else CARD
        self.shape((x1, y1, x2, y2), 11, track, None if on and enabled else CONTROL_EDGE)
        knob = 16
        kx = x2 - 3 - knob if on else x1 + 3
        self.shape((kx, y1 + 3, kx + knob, y1 + 3 + knob), knob / 2,
                   (ACCENT_INK if on else MUTED) if enabled else SUBTLE)
        if enabled:
            self.hits.append((name, (SIDE_LEFT - 8, y, SIDE_RIGHT + 8, y + height)))

    def chip(self, x, y, label, dot=None, align="left", size=12, icon=None):
        """A small translucent pill over the camera picture; returns its bounds."""
        show_icon = bool(icon and self.has_icons)
        width = self.measure(label, size, "semibold") + (30 if dot else 20) + (22 if show_icon else 0)
        height = 26
        if align == "right":
            x -= width
        self.shape((x, y, x + width, y + height), 13, (0, 0, 0), alpha=170)
        text_x = x + 10
        if dot:
            self.shape((x + 10, y + 10, x + 16, y + 16), 3, dot)
            text_x = x + 21
        self.text((text_x, y + height / 2), label, size, TEXT, "semibold", anchor="lm")
        if show_icon:
            self.icon((x + width - 17, y + height / 2 + 0.5), icon, 13, ACCENT)
        return (x, y, x + width, y + height)

    # ----- the cached background ------------------------------------------------------------------
    def _draw_base(self, view):
        t = self.texts
        self.canvas = Image.new("RGB", self.size, BG)
        self.draw = ImageDraw.Draw(self.canvas)
        self.hits, self.overflow = [], []
        # Header: mark, name, state, start/pause and settings.
        self.shape((24, 18, 64, 58), 12, ACCENT)
        self.icon((44, 38), "mouse", 20, ACCENT_INK)
        self.text((78, 14), "ElMouse", 21, TEXT, "semibold")
        name_width = self.measure("ElMouse", 21, "semibold")
        state = t("active") if view.active else t("paused")
        pill_x = 78 + name_width + 12
        pill_width = self.measure(state, 11.5, "semibold") + 28
        self.shape((pill_x, 19, pill_x + pill_width, 41), 11, CONTROL, CONTROL_EDGE)
        self.shape((pill_x + 10, 27, pill_x + 16, 33), 3, SUCCESS if view.active else SUBTLE)
        self.text((pill_x + 21, 30), state, 11.5, TEXT if view.active else MUTED, "semibold", anchor="lm")
        self.text((79, 44), t("subtitle"), 12.5, MUTED)
        self.button(READING, t("reading"), "toggle:reading", "selected" if view.reading else "secondary", icon="book")
        if view.active:
            self.button(START, t("pause"), "start", "secondary", icon="pause", keycap="F8")
        else:
            self.button(START, t("start"), "start", "primary", icon="play", keycap="F8")
        self.shape(SETTINGS, 10, CONTROL, ACCENT if view.settings_open else CONTROL_EDGE)
        self.icon(((SETTINGS[0] + SETTINGS[2]) / 2, (SETTINGS[1] + SETTINGS[3]) / 2), "settings", 17,
                  ACCENT if view.settings_open else TEXT)
        self.hits.append(("settings", SETTINGS))
        # Cards
        self.shape(CAMERA_CARD, 16, PICTURE, CARD_EDGE)
        self.shape(NOW_CARD, 16, CARD, CARD_EDGE)
        self.shape(SIDE_CARD, 16, CARD, CARD_EDGE)
        if view.settings_open:
            self._settings(view)
        else:
            self._gestures(view)
        self.base = self.canvas
        self.base_bgr = cv2.cvtColor(np.asarray(self.canvas), cv2.COLOR_RGB2BGR)
        self.base_hits = self.hits
        self.patches = {}  # they hold background pixels

    def _gestures(self, view):
        t = self.texts
        self.text((SIDE_LEFT, 100), t("gestures"), 16, TEXT, "semibold")
        rows = [("pointer", "g_pointer"), ("tap", "g_left"), ("more", "g_right"),
                ("move", "g_drag" if view.free_drag else "g_move"), ("scroll", "g_scroll")]
        if view.shortcuts:
            rows.append(("copy", "g_copy"))
        y = 146
        for icon, key in rows:
            # In reading mode the click gestures are shown, greyed out, as switched off.
            off = view.reading and key in CLICK_ROWS
            self.shape((SIDE_LEFT, y, SIDE_LEFT + 36, y + 36), 10, CONTROL)
            self.icon((SIDE_LEFT + 18, y + 18), icon, 16, SUBTLE if off else ACCENT)
            left = SIDE_LEFT + 50
            self.text((left, y - 1), t(key), 14, SUBTLE if off else TEXT, "semibold", width=SIDE_RIGHT - left)
            description = t("off_in_reading") if off else t(key + "_d")
            for index, row in enumerate(self.wrap(description, SIDE_RIGHT - left, 12.5, limit=2)):
                self.text((left, y + 21 + index * 18), row, 12.5, SUBTLE if off else MUTED)
            y += 80
        # Where the other options went.
        self.draw.line(self.box((SIDE_LEFT, 630, SIDE_RIGHT, 630)), fill=CARD_EDGE, width=self.px(1))
        self.icon((SIDE_LEFT + 8, 656), "settings", 13, SUBTLE)
        self.text((SIDE_LEFT + 24, 656), t("more_in_settings"), 12, SUBTLE, anchor="lm",
                  width=SIDE_RIGHT - SIDE_LEFT - 24)

    def _settings(self, view):
        t = self.texts
        self.text((SIDE_LEFT, 100), t("settings"), 16, TEXT, "semibold")
        self.button((SIDE_RIGHT - 76, 95, SIDE_RIGHT, 125), t("done"), "settings", size=12.5)
        # Two pages: how the hand controls the pointer, and the program itself.
        self.segmented((SIDE_LEFT, 138, SIDE_RIGHT, 168), [(name, t("tab_" + name)) for name in SETTINGS_TABS],
                       view.settings_tab, "tab")
        if view.settings_tab == "app":
            self.settings_bottom = self._app_settings(view, 182)
        else:
            self.settings_bottom = self._control_settings(view, 182)

    def _control_settings(self, view, y):
        t = self.texts
        self.text((SIDE_LEFT, y + 8), t("speed"), 13.5, TEXT, anchor="lm")
        self.segmented((SIDE_LEFT, y + 22, SIDE_RIGHT, y + 52), [(name, t(name)) for name in SPEEDS],
                       view.sensitivity, "speed")
        y += 62
        self.toggle_row(y, t("reading_mode"), view.reading, "toggle:reading", height=38)
        y += 38
        self.toggle_row(y, t("free_drag"), view.free_drag, "toggle:free_drag", height=38)
        y += 38
        self.toggle_row(y, t("reverse"), view.reversed_scroll, "toggle:reverse", height=38)
        y += 38
        self.toggle_row(y, t("shortcuts"), view.shortcuts, "toggle:shortcuts", height=38)
        y += 46
        self.draw.line(self.box((SIDE_LEFT, y, SIDE_RIGHT, y)), fill=CARD_EDGE, width=self.px(1))
        y += 10
        self.text((SIDE_LEFT, y + 8), t("calibration"), 13.5, TEXT, anchor="lm")
        middle = (SIDE_LEFT + SIDE_RIGHT) / 2
        self.button((SIDE_LEFT, y + 22, middle - 4, y + 52), t("cancel") if view.calibrating else t("calibrate"),
                    "calibrate", size=12.5)
        self.button((middle + 4, y + 22, SIDE_RIGHT, y + 52), t("defaults"), "defaults", size=12.5)
        return y + 52

    def _app_settings(self, view, y):
        t = self.texts
        # Language: each name in its own language.
        self.text((SIDE_LEFT, y + 18), t("language"), 13.5, TEXT, anchor="lm")
        self.segmented((SIDE_RIGHT - 164, y + 4, SIDE_RIGHT, y + 32), (("tr", "Türkçe"), ("en", "English")),
                       t.language, "language")
        y += 42
        self.text((SIDE_LEFT, y + 8), t("mini"), 13.5, TEXT, anchor="lm")
        self.segmented((SIDE_LEFT, y + 22, SIDE_RIGHT, y + 52), [(name, t("mini_" + name)) for name in MINI_CORNERS],
                       view.mini_camera, "mini")
        y += 60
        self.toggle_row(y, t("sound"), view.sound, "toggle:sound", height=38)
        y += 38
        self.toggle_row(y, t("autostart"), view.autostart, "toggle:autostart", enabled=view.autostart_available,
                        height=38)
        y += 44
        self.draw.line(self.box((SIDE_LEFT, y, SIDE_RIGHT, y)), fill=CARD_EDGE, width=self.px(1))
        y += 4
        self.toggle_row(y, t("intent"), view.intent_enabled, "toggle:intent", enabled=view.intent_available,
                        height=38)
        y += 38
        self.text((SIDE_LEFT, y), view.lfm_status, 12.5, MUTED, width=SIDE_RIGHT - SIDE_LEFT)
        for index, row in enumerate(self.wrap(t.say(view.lfm_message), SIDE_RIGHT - SIDE_LEFT, 12, limit=2)):
            self.text((SIDE_LEFT, y + 19 + index * 16), row, 12, SUBTLE)
        y += 54
        middle = (SIDE_LEFT + SIDE_RIGHT) / 2
        self.button((SIDE_LEFT, y, middle - 4, y + 30), t("analyzing") if view.analyzing else t("analyze"),
                    "analyze", enabled=view.can_analyze, size=12.5)
        self.button((middle + 4, y, SIDE_RIGHT, y + 30), t("files"), "files", enabled=view.model_files, size=12.5)
        y += 44
        self.draw.line(self.box((SIDE_LEFT, y, SIDE_RIGHT, y)), fill=CARD_EDGE, width=self.px(1))
        y += 12
        # About: version and the project page (opened in the browser only when clicked).
        self.text((SIDE_LEFT, y + 15), f"ElMouse {view.version}".strip(), 13.5, TEXT, "semibold", anchor="lm")
        self.text((SIDE_LEFT, y + 36), t("about_line"), 12, SUBTLE, anchor="lm", width=SIDE_RIGHT - SIDE_LEFT - 150)
        self.button((SIDE_RIGHT - 140, y + 10, SIDE_RIGHT, y + 40), t("project_page"), "project", icon="link",
                    size=12.5)
        return y + 46

    # ----- per frame -------------------------------------------------------------------------------
    def _patch(self, key, bounds, draw):
        """The pixels (BGR) of region `bounds` after draw(), cached by `key`; returns (pixels, origin, hits).

        Pillow draws on a copy of the background only when the content changes.
        Controls drawn with target=self.patch_hits are remembered with the pixels.
        """
        patch = self.patches.get(key)
        if patch is None:
            if len(self.patches) >= 64:
                self.patches.clear()
            self.canvas = self.base.copy()
            self.draw = ImageDraw.Draw(self.canvas)
            self.patch_hits = []
            draw()
            x1, y1, x2, y2 = self.box(bounds)
            pixels = cv2.cvtColor(np.asarray(self.canvas.crop((x1, y1, x2, y2))), cv2.COLOR_RGB2BGR)
            patch = self.patches[key] = (pixels, (x1, y1), self.patch_hits)
        return patch

    @staticmethod
    def _paste(canvas, patch):
        pixels, (x, y), _ = patch
        height, width = pixels.shape[:2]
        canvas[y:y + height, x:x + width] = pixels

    def _chip_sprite(self, label, dot=None, icon=None, size=12):
        """A small translucent pill for over the camera picture; returns (sprite, width, height) in logical units."""
        key = ("chip", label, dot, icon, size, self.has_icons)
        if key not in self.sprites:
            show_icon = bool(icon and self.has_icons)
            width = self.measure(label, size, "semibold") + (30 if dot else 20) + (22 if show_icon else 0)
            height = 26
            pixels = (max(1, round(width * self.scale)), max(1, round(height * self.scale)))
            items = []
            text_x = 10
            if dot:
                box = self.box((10, 10, 16, 16))
                items.append((lambda d, fill, box=box: d.ellipse(box, fill=fill), dot))
                text_x = 21
            font = self.font(size, "semibold")
            at = (round(text_x * self.scale), round(height / 2 * self.scale))
            items.append((lambda d, fill: d.text(at, label, fill=fill, font=font, anchor="lm"), TEXT))
            if show_icon:
                center = (round((width - 17) * self.scale), round((height / 2 + 0.5) * self.scale))
                glyphs = self.icon_font(13)
                items.append((lambda d, fill: d.text(center, ICONS[icon], fill=fill, font=glyphs, anchor="mm"),
                              ACCENT))
            radius = min(round(13 * self.scale), pixels[0] // 2, pixels[1] // 2)
            self.sprites[key] = (pill_sprite(pixels, radius, 170, items), width, height)
        return self.sprites[key]

    def _round_corners(self, canvas, x, y, width, height, radius):
        """Round the corners of the picture at (x, y): blend them into the background."""
        r = max(1, min(radius, width // 2, height // 2))
        key = ("corner", r)
        if key not in self.sprites:
            big = Image.new("L", (8 * r, 8 * r), 0)
            ImageDraw.Draw(big).ellipse((0, 0, 8 * r - 1, 8 * r - 1), fill=255)
            self.sprites[key] = np.asarray(big.resize((2 * r, 2 * r), Image.LANCZOS), np.float32)[:r, :r, None] / 255
        quarter = self.sprites[key]
        for bottom in (False, True):
            for right in (False, True):
                alpha = quarter[::-1 if bottom else 1, ::-1 if right else 1]
                rows = slice(y + height - r, y + height) if bottom else slice(y, y + r)
                columns = slice(x + width - r, x + width) if right else slice(x, x + r)
                canvas[rows, columns] = (canvas[rows, columns] * alpha + self.base_bgr[rows, columns] * (1 - alpha)
                                         + 0.5).astype(np.uint8)

    def _camera(self, view, canvas):
        t = self.texts
        x1, y1, x2, y2 = CAMERA_CARD
        snapshot = view.snapshot
        if snapshot is None:
            def draw():
                middle = (x1 + x2) / 2
                self.icon((middle, y1 + 132), "camera", 36, SUBTLE)
                self.text((middle, y1 + 178), t("camera"), 17, TEXT, "semibold", anchor="mm")
                for index, row in enumerate(self.wrap(t.say(view.camera_message), 560, 13.5, limit=3)):
                    self.text((middle, y1 + 208 + index * 20), row, 13.5, MUTED, anchor="mm")
                if view.camera_error:
                    self.button((middle - 178, y1 + 282, middle - 6, y1 + 318), t("camera_permissions"),
                                "camera_settings", "primary", target=self.patch_hits)
                    self.button((middle + 6, y1 + 282, middle + 178, y1 + 318), t("retry"), "camera_retry",
                                target=self.patch_hits)
                if view.camera_label:
                    bounds = self.chip(x2 - 14, y2 - 40, t.say(view.camera_label), align="right", icon="switch")
                    self.patch_hits.append(("camera_switch", bounds))

            patch = self._patch(("camera", view.camera_message, view.camera_error, view.camera_label), CAMERA_CARD,
                                draw)
            self._paste(canvas, patch)
            self.camera_hits = list(patch[2])
            return
        self.camera_hits = []
        left, top, right, bottom = self.box((x1 + 1, y1 + 1, x2 - 1, y2 - 1))
        image = snapshot.image
        height, width = image.shape[:2]
        factor = min((right - left) / width, (bottom - top) / height)
        width, height = max(1, round(width * factor)), max(1, round(height * factor))
        x, y = left + (right - left - width) // 2, top + (bottom - top - height) // 2
        picture = shrink(image, width, height)
        if snapshot.hand is not None:
            draw_landmarks(picture, snapshot.hand, self.px(2), self.px(5))
        canvas[y:y + height, x:x + width] = picture
        self._round_corners(canvas, x, y, width, height, round(15 * self.scale))
        bar, warning = self.px(4), WARNING[::-1]
        for edge in view.edges:
            # Which side of the picture the hand is leaving.
            if edge == "left":
                canvas[y + bar * 4:y + height - bar * 4, x:x + bar] = warning
            elif edge == "right":
                canvas[y + bar * 4:y + height - bar * 4, x + width - bar:x + width] = warning
            elif edge == "top":
                canvas[y:y + bar, x + bar * 4:x + width - bar * 4] = warning
            else:
                canvas[y + height - bar:y + height, x + bar * 4:x + width - bar * 4] = warning
        sprite, _, _ = self._chip_sprite(t("hand_" + view.hand_state), dot=hand_color(view.hand_state, view.active))
        blend(canvas, sprite, x + round(14 * self.scale), y + round(14 * self.scale))
        if view.camera_label:
            sprite, chip_width, chip_height = self._chip_sprite(t.say(view.camera_label), icon="switch")
            chip_x = (x + width) / self.scale - 14 - chip_width
            chip_y = (y + height) / self.scale - 40
            blend(canvas, sprite, round(chip_x * self.scale), round(chip_y * self.scale))
            self.camera_hits.append(("camera_switch", (chip_x, chip_y, chip_x + chip_width, chip_y + chip_height)))

    def _action(self, view, canvas):
        title, subtitle, color = action_texts(view, self.texts)

        def draw():
            x1, y1, x2, _ = NOW_CARD
            self.shape((x1 + 18, y1 + 24, x1 + 22, y1 + 95), 2, color)
            self.text((x1 + 38, y1 + 22), title, 22, TEXT, "semibold", width=x2 - x1 - 60)
            for index, row in enumerate(self.wrap(subtitle, x2 - x1 - 60, 13.5, limit=2)):
                self.text((x1 + 38, y1 + 62 + index * 20), row, 13.5, MUTED)

        self._paste(canvas, self._patch(("action", title, subtitle, color), NOW_CARD, draw))

    def status_room(self, warning):
        """Width for the status line: all of it for a warning, otherwise up to the key hints."""
        room = CAMERA_CARD[2] - CAMERA_CARD[0] - 18
        return room if warning else room - self.measure(self.texts("keys"), 12) - 24

    def _status(self, view, canvas):
        status, color = status_text(view, self.texts)
        warning = bool(status) and color == WARNING

        def draw():
            if not warning:
                # A warning (slow camera or processor) takes the whole line; the key hints return after it.
                self.text((CAMERA_CARD[2], 652), self.texts("keys"), 12, SUBTLE, anchor="rm")
            if status:
                self.shape((CAMERA_CARD[0] + 2, 648, CAMERA_CARD[0] + 10, 656), 4, color)
                self.text((CAMERA_CARD[0] + 18, 652), status, 12.5, color, anchor="lm",
                          width=self.status_room(warning))

        self._paste(canvas, self._patch(("status", status, color), STATUS_LINE, draw))

    def render(self, view):
        """The window picture (BGR) for one view."""
        key = view.base_key()
        if key != self.base_key or self.base is None:
            self._draw_base(view)
            self.base_key = key
        canvas = self.base_bgr.copy()
        self.hits = self.base_hits
        self._camera(view, canvas)
        self._action(view, canvas)
        self._status(view, canvas)
        return canvas

    def hit(self, x, y):
        """The control at window coordinates (x, y), or None."""
        for name, (x1, y1, x2, y2) in self.camera_hits + self.base_hits:
            if x1 <= x < x2 and y1 <= y < y2:
                return name
        return None


_MINI_FONTS, _MINI_LABELS = {}, {}


def _mini_label(label, scale, room):
    """The label pill of the mini window (at most `room` pixels wide), ready for blend()."""
    key = (label, scale, room)
    if key not in _MINI_LABELS:
        if len(_MINI_LABELS) >= 32:
            _MINI_LABELS.clear()
        size = round(12 * scale)
        if size not in _MINI_FONTS:
            _MINI_FONTS[size] = ImageFont.truetype(str(FONT_DIR / FONT_FILES["semibold"]), size)
        font = _MINI_FONTS[size]
        pad = round(8 * scale)
        if font.getlength(label) + 2 * pad > room:
            while label and font.getlength(label + "…") + 2 * pad > room:
                label = label[:-1]
            label = label.rstrip() + "…"
        pixels = (round(font.getlength(label)) + 2 * pad, round(22 * scale))
        at = (pad, pixels[1] / 2)
        items = [(lambda d, fill: d.text(at, label, font=font, fill=fill, anchor="lm"), TEXT)]
        _MINI_LABELS[key] = pill_sprite(pixels, min(round(9 * scale), pixels[1] // 2), 170, items)
    return _MINI_LABELS[key]


def render_mini(snapshot, size, scale, hand_state, edges, active, label):
    """The picture of the mini camera window (BGR, exactly `size`)."""
    width, height = size
    canvas = np.empty((height, width, 3), np.uint8)
    canvas[:] = PICTURE[::-1]
    if snapshot is not None:
        image = snapshot.image
        source_height, source_width = image.shape[:2]
        # Fill the window. It takes the picture's shape, so normally nothing is cut off.
        factor = max(width / source_width, height / source_height)
        fitted_width = max(width, round(source_width * factor))
        fitted_height = max(height, round(source_height * factor))
        picture = shrink(image, fitted_width, fitted_height)
        x, y = (fitted_width - width) // 2, (fitted_height - height) // 2
        canvas[:] = picture[y:y + height, x:x + width]
        if snapshot.hand is not None:
            # Joints in the cropped picture's coordinates.
            hand = _Shifted(snapshot.hand, x / fitted_width, y / fitted_height, width / fitted_width,
                            height / fitted_height)
            draw_landmarks(canvas, hand, max(1, round(1.5 * scale)), max(2, round(3.5 * scale)))
    color = (hand_color(hand_state, active) if active else SUBTLE)[::-1]
    border = max(2, round(3 * scale))
    cv2.rectangle(canvas, (0, 0), (width - 1, height - 1), color, border)
    bar = max(4, round(6 * scale))
    for edge in edges:
        if edge == "left":
            canvas[:, :bar] = WARNING[::-1]
        elif edge == "right":
            canvas[:, -bar:] = WARNING[::-1]
        elif edge == "top":
            canvas[:bar] = WARNING[::-1]
        else:
            canvas[-bar:] = WARNING[::-1]
    if label:
        pad = round(8 * scale)
        blend(canvas, _mini_label(label, scale, width - 2 * pad), pad, height - round(30 * scale))
    return canvas


class _Shifted:
    """A hand whose points are moved into a cropped part of the picture."""

    def __init__(self, hand, left, top, width, height):
        self.points = [((px - left) / width, (py - top) / height) for px, py in hand.points]
