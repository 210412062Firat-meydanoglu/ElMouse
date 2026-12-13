from collections import deque
import json
import math
import os
from pathlib import Path
from statistics import median
from tempfile import NamedTemporaryFile


def profile_path():
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ElMouse" / "clicks-v1.json"


def load_profile(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        result = {}
        for button in ("left", "right"):
            gap, depth = data[button]
            if not (0.36 <= gap <= 0.66 and 0.40 <= depth <= 0.74):
                return {}
            result[button] = gap, depth
        return result
    except (OSError, KeyError, TypeError, ValueError):
        return {}


def save_profile(path, thresholds):
    save_json(path, thresholds)


def save_json(path, data):
    """Write the file in one step, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, allow_nan=False).encode("utf-8")
    stream = NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(payload)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def settings_path():
    return profile_path().with_name("settings-v1.json")


LANGUAGES = ("tr", "en")
MINI_CAMERA = ("off", "top-left", "top-right")


def load_settings(path, sensitivities=("slow", "normal", "fast")):
    """The choices made in the window last time.

    Camera, free drag, speed, scroll direction, language, the mini camera
    window, sound alerts, the copy/paste poses and reading mode. Starting with
    Windows lives in the registry instead (autostart.py). Anything unknown or of the
    wrong type is left out, so a damaged file only falls back to defaults.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    settings = {}
    camera = data.get("camera")
    if isinstance(camera, int) and not isinstance(camera, bool) and 0 <= camera <= 9:
        settings["camera"] = camera
    for key in ("free_drag", "reverse_scroll", "sound", "shortcuts", "reading"):
        if isinstance(data.get(key), bool):
            settings[key] = data[key]
    for key, allowed in (("sensitivity", sensitivities), ("language", LANGUAGES), ("mini_camera", MINI_CAMERA)):
        if isinstance(data.get(key), str) and data[key] in allowed:
            settings[key] = data[key]
    return settings


class Calibration:
    prompts = ("Avucunu rahatça aç", "Başparmakla işareti hafifçe sıkıştır ve tut",
               "Parmakları ayır ve avucunu aç", "Başparmakla orta parmağı hafifçe sıkıştır ve tut",
               "Bitirmek için avucunu aç")

    def __init__(self, now):
        self.stage = 0
        self.deadline = now + 30
        self.samples = deque(maxlen=40)
        self.thresholds = {}
        self.opened = None

    @property
    def prompt(self):
        return f"{self.stage + 1}/5   {self.prompts[self.stage]}"

    def observe(self, hand, now):
        if hand is None or hand.palm_size < 0.038:
            self.samples.clear()
            return False
        scale = hand.palm_size
        depths = hand.pinch_distances_3d()
        gaps = tuple(hand.distance(4, tip) / scale for tip in (8, 12))
        if any(v is None or not math.isfinite(v) for v in (*gaps, *depths)):
            self.samples.clear()
            return False
        values = (*gaps, *depths)
        opening = self.stage % 2 == 0
        if opening:
            valid = sum(hand.finger_states(scale)) >= 3 and min(gaps) >= 0.46 and min(depths) >= 0.47
            if self.stage:
                i = 0 if self.stage == 2 else 1
                closed_gap, closed_depth = self.thresholds[("left", "right")[i]]
                valid = valid and gaps[i] >= closed_gap + 0.05 and depths[i] >= closed_depth + 0.035
        else:
            i = 0 if self.stage == 1 else 1
            valid = (self.opened[i] - gaps[i] >= 0.16 and self.opened[2+i] - depths[i] >= 0.13
                     and gaps[i] <= 0.62 and depths[i] <= 0.70
                     and gaps[1-i] - gaps[i] >= 0.09 and depths[1-i] - depths[i] >= 0.09)
        if not valid or (self.samples and now - self.samples[-1][0] > 0.16):
            self.samples.clear()
        if not valid:
            return False
        self.samples.append((now, values))
        while self.samples and now - self.samples[0][0] > 0.45:
            self.samples.popleft()
        if len(self.samples) < 4 or now - self.samples[0][0] < 0.23:
            return False
        axes = list(zip(*(v for _, v in self.samples)))
        watched = range(4) if opening else (i, 2+i)
        if any(max(axes[j]) - min(axes[j]) > 0.16 for j in watched):
            return False
        if opening:
            self.opened = tuple(map(median, axes))
        else:
            self.thresholds[("left", "right")[i]] = (
                min(0.66, max(0.36, median(axes[i]) + 0.045)),
                min(0.74, max(0.40, median(axes[i+2]) + 0.055)),
            )
        self.stage += 1
        self.samples.clear()
        self.deadline = now + 30
        return self.stage == len(self.prompts)
