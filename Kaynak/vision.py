from dataclasses import dataclass
import math
from threading import Event, Thread
import time

import cv2
import mediapipe as mp
import numpy as np

from gestures import Hand
from offline import keep_mediapipe_offline


# OpenCV's Windows wheels run every resize, flip and color conversion on a
# Concurrency Runtime pool with one worker per logical CPU (20 on an i5-14600KF),
# and the idle workers spin. At 30 FPS that alone kept a whole core busy (107 %)
# for a few milliseconds of image work. Two workers did the same work just as
# fast at 1080p. Paused with its window open, the packaged app went from 221 %
# to 72 % of a core.
OPENCV_THREADS = 2
cv2.setNumThreads(OPENCV_THREADS)

CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),
)
# Media Foundation comes first. A Logitech Brio 100 measured 1-17 FPS through
# DirectShow (it lengthens the exposure) and a steady 30 FPS through Media
# Foundation in the same room. DirectShow remains the fallback.
CAMERA_BACKENDS = {
    "auto": (cv2.CAP_MSMF, cv2.CAP_DSHOW),
    "msmf": (cv2.CAP_MSMF,),
    "dshow": (cv2.CAP_DSHOW,),
}
BACKEND_NAMES = {cv2.CAP_MSMF: "Media Foundation", cv2.CAP_DSHOW: "DirectShow"}


def camera_names():
    """Friendly names of the video capture devices, in Media Foundation order.

    OpenCV's Media Foundation backend numbers cameras in this order, so the
    names belong to --camera 0, 1, ... Returns an empty list when Windows
    cannot enumerate them. Uses COM, so call it from a thread of its own.
    """
    import ctypes
    from ctypes import wintypes
    import uuid

    class Guid(ctypes.Structure):
        _fields_ = [("data1", wintypes.DWORD), ("data2", wintypes.WORD), ("data3", wintypes.WORD),
                    ("data4", ctypes.c_ubyte * 8)]

    def guid(text):
        value = uuid.UUID(text)
        result = Guid(value.fields[0], value.fields[1], value.fields[2])
        result.data4[:] = value.bytes[8:]
        return result

    def method(pointer, slot, *arguments):
        table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *arguments)(table[slot])

    source_type = guid("c60ac5fe-252a-478f-a0ef-bc8fa5f7cad3")  # MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE
    video_capture = guid("8ac3587a-4ae7-42d8-99e0-0a6013eef90f")  # ..._SOURCE_TYPE_VIDCAP_GUID
    friendly_name = guid("60d0e559-52f8-4fa2-bbce-acdb34a8ec01")  # MF_DEVSOURCE_ATTRIBUTE_FRIENDLY_NAME
    names = []
    try:
        ole32 = ctypes.WinDLL("ole32")
        platform = ctypes.WinDLL("mfplat")
        media = ctypes.WinDLL("mf")
    except OSError:
        return names
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    started_com = ole32.CoInitializeEx(None, 0x0) in (0, 1)  # COINIT_MULTITHREADED; S_OK or S_FALSE
    started_mf = platform.MFStartup(0x00020070, 1) == 0  # MF_VERSION, MFSTARTUP_LITE
    attributes = ctypes.c_void_p()
    devices = ctypes.POINTER(ctypes.c_void_p)()
    count = ctypes.c_uint32()
    try:
        if not started_mf or platform.MFCreateAttributes(ctypes.byref(attributes), 1) != 0:
            return names
        set_guid = method(attributes, 24, ctypes.POINTER(Guid), ctypes.POINTER(Guid))  # IMFAttributes::SetGUID
        if set_guid(attributes, ctypes.byref(source_type), ctypes.byref(video_capture)) != 0:
            return names
        if media.MFEnumDeviceSources(attributes, ctypes.byref(devices), ctypes.byref(count)) != 0:
            return names
        for index in range(count.value):
            activate = devices[index]
            text, length = ctypes.c_wchar_p(), ctypes.c_uint32()
            get_string = method(activate, 13, ctypes.POINTER(Guid), ctypes.POINTER(ctypes.c_wchar_p),
                                ctypes.POINTER(ctypes.c_uint32))  # GetAllocatedString
            if get_string(activate, ctypes.byref(friendly_name), ctypes.byref(text), ctypes.byref(length)) == 0:
                names.append(text.value or f"Kamera {index + 1}")
                ole32.CoTaskMemFree(ctypes.cast(text, ctypes.c_void_p))
            else:
                names.append(f"Kamera {index + 1}")
            method(activate, 2)(activate)  # Release
    except (OSError, ValueError):
        return []
    finally:
        if devices:
            ole32.CoTaskMemFree(ctypes.cast(devices, ctypes.c_void_p))
        if attributes:
            method(attributes, 2)(attributes)
        if started_mf:
            platform.MFShutdown()
        if started_com:
            ole32.CoUninitialize()
    return names


def landmarker(path):
    # MediaPipe's built-in usage logger would contact Google; it is cut off first (offline.py).
    keep_mediapipe_offline()
    options = mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=path.read_bytes()),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_hands=1,
        min_hand_detection_confidence=0.60,
        min_hand_presence_confidence=0.55,
        min_tracking_confidence=0.55,
    )
    return mp.tasks.vision.HandLandmarker.create_from_options(options)


def detect(tracker, frame, timestamp_ms):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    result = tracker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), timestamp_ms)
    if not result.hand_landmarks:
        return None
    points = tuple((point.x, point.y) for point in result.hand_landmarks[0])
    if len(points) != 21 or not all(math.isfinite(x) and math.isfinite(y) for x, y in points):
        return None
    world = None
    if result.hand_world_landmarks:
        coords = tuple((p.x, p.y, p.z) for p in result.hand_world_landmarks[0])
        if len(coords) == 21 and np.isfinite(coords).all():
            world = coords
    height, width = frame.shape[:2]
    return Hand(points, width / height, world)


def hand_jpeg(frame, hand):
    height, width = frame.shape[:2]
    xs, ys = zip(*hand.points)
    x1, x2 = min(xs) * width, max(xs) * width
    y1, y2 = min(ys) * height, max(ys) * height
    radius = max(x2 - x1, y2 - y1) * 0.72
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    crop = frame[
        max(0, int(cy - radius)):max(0, min(height, int(cy + radius) + 1)),
        max(0, int(cx - radius)):max(0, min(width, int(cx + radius) + 1)),
    ]
    if not crop.size:
        raise ValueError("Karede geçerli bir el alanı yok.")
    size = min(384 / max(crop.shape[:2]), 2)
    crop = cv2.resize(crop, None, fx=size, fy=size)
    ok, jpeg = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise ValueError("Kare JPEG olarak hazırlanamadı.")
    return jpeg.tobytes()


def warmup_jpeg():
    ok, jpeg = cv2.imencode(".jpg", np.full((192, 296, 3), 127, dtype=np.uint8))
    if not ok:
        raise ValueError("LFM3 başlangıç görüntüsü hazırlanamadı.")
    return jpeg.tobytes()


def read_image(path):
    image = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Görüntü dosyası okunamadı.")
    return image


# time.monotonic() advances in 15.6 ms steps on Windows with Python 3.12, so a
# 33 ms frame interval read as 16, 31 or 47 ms and the pointer filter saw that
# as changes in hand speed. Frame times, the tracking loop and the window use
# this clock instead.
clock = time.perf_counter


class FrameClock:
    """Give frames steady timestamps on the clock() timeline.

    Media Foundation hands 30 FPS frames over 17-64 ms apart, while the sample
    times it reports stay exactly 33.3 ms apart. Those sample times are shifted
    by the smallest observed delivery delay, so a timestamp is never later than
    the moment the frame arrived. DirectShow reports no sample time; its frames
    keep their arrival time.
    """

    DRIFT = 0.002  # allowed growth of the delay per second, for clock drift

    def __init__(self):
        self.offset = None
        self.sample = None
        self.arrival = None

    def __call__(self, arrived, sample):
        # Some drivers keep their sample clock near the last frame after a
        # stalled read. Re-anchor on resume or every fresh frame looks stale.
        gap = self.arrival is not None and arrived - self.arrival >= 0.5
        self.arrival = arrived
        if not math.isfinite(sample) or sample <= 0:
            self.offset = self.sample = None
            return arrived
        if gap or (self.sample is not None and not 0 < sample - self.sample < 0.5):
            self.offset = None
            self.sample = sample
            return arrived
        delay = arrived - sample
        if self.offset is None:
            self.offset = delay
        else:
            self.offset = min(delay, self.offset + self.DRIFT * (sample - self.sample))
        self.sample = sample
        return sample + self.offset


@dataclass(frozen=True)
class CameraFrame:
    image: np.ndarray
    hand: Hand | None
    captured_at: float
    inference_ms: float


class Camera:
    # Media Foundation may need about five seconds before the first frame of a
    # process. One blocked read lasts up to ten seconds, so the effective limit
    # before the DirectShow fallback is about ten seconds.
    FIRST_FRAME_WAIT = {cv2.CAP_MSMF: 9.0, cv2.CAP_DSHOW: 3.0}
    # Without a hand in view the landmarker still searches every frame for a
    # palm at full cost (10-14 ms a frame on an i5-14600KF, about a third of a
    # core at 30 FPS). After a second without a hand it looks at every second
    # frame: a hand coming into view is found at most one frame later, and a
    # new hand waits HandGate.ACQUIRE (0.2 s) before it may move the pointer
    # anyway. While control is paused (relaxed) the hand only feeds the
    # preview, which then shows the last found hand on skipped frames.
    SEARCH_AFTER = 1.0
    SPARSE_EVERY = 2
    # On a slow PC Media Foundation queues frames while the tracker works: in
    # a test with 70 ms of work per frame, frames were read 0-130 ms behind
    # the newest. When tracking is slow and a frame is this far behind, a
    # newer one is already waiting, so the old one is skipped: fewer frames,
    # each of them fresh. At 8-14 ms per frame (i5-14600KF) nothing is skipped.
    CATCH_UP = 0.070
    SLOW_TRACKING = 25.0  # ms

    def __init__(self, index, model, mirror, backend="auto"):
        self.index = index
        self.model = model
        self.mirror = mirror
        self.backends = CAMERA_BACKENDS[backend]
        self.backend = None
        self.status = "Kamera görüntüsü bekleniyor…"
        # Set while nobody needs hands: control paused and the window
        # minimized. Frames keep flowing so F8 resumes at once, but the hand
        # model rests: the packaged app went from 72 % to 38 % of a core. The
        # rest is mostly the camera's own 1080p stream.
        self.idle = False
        # Set while control is paused and no click calibration runs.
        self.relaxed = False
        self.skipped = 0  # stale frames skipped on a slow PC
        self.latest = None
        self.error = None
        self.stop = Event()
        self.thread = Thread(target=self._run, daemon=True)

    def _open(self):
        for attempt, backend in enumerate(self.backends):
            if self.stop.is_set():
                break
            name = BACKEND_NAMES.get(backend, str(backend))
            self.status = f"Kamera açılıyor · {name}" if not attempt else f"Kamera {name} ile yeniden açılıyor…"
            camera = cv2.VideoCapture(self.index, backend)
            try:
                if camera.isOpened():
                    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                    camera.set(cv2.CAP_PROP_FPS, 30)
                    deadline = time.monotonic() + self.FIRST_FRAME_WAIT.get(backend, 3.0)
                    while not self.stop.is_set():
                        ok, frame = camera.read()
                        if ok and frame is not None and frame.size:
                            self.backend = name
                            self.status = "Kamera görüntüsü bekleniyor…"
                            return camera
                        if time.monotonic() >= deadline:
                            break
                        self.stop.wait(0.05)
            except cv2.error:
                pass
            camera.release()
        raise OSError(
            f"Kamera {self.index} açılamadı. Masaüstü uygulamalarına kamera erişimini "
            "ve kameranın başka bir uygulamada açık olup olmadığını kontrol edin."
        )

    def _run(self):
        camera = None
        try:
            with landmarker(self.model) as tracker:
                camera = self._open()
                stamp = FrameClock()
                previous_time = -1
                inference_ms = 0.0
                last_frame_at = clock()
                last_hand_at = float("-inf")
                previous_hand = None
                count = 0
                skipped = False
                while not self.stop.is_set():
                    ok, frame = camera.read()
                    read_at = clock()
                    if not ok or frame is None or not frame.size:
                        if read_at - last_frame_at > 1.5:
                            raise OSError("Kamera görüntüsü kesildi.")
                        self.stop.wait(0.03)
                        continue
                    last_frame_at = read_at
                    captured = stamp(read_at, camera.get(cv2.CAP_PROP_POS_MSEC) / 1000)
                    if read_at - captured > self.CATCH_UP and inference_ms > self.SLOW_TRACKING and not skipped:
                        skipped = True
                        self.skipped += 1
                        continue
                    skipped = False
                    if self.mirror:
                        frame = cv2.flip(frame, 1)
                    hand = None
                    relaxed = self.relaxed
                    sparse = relaxed or captured - last_hand_at > self.SEARCH_AFTER
                    skip = sparse and count % self.SPARSE_EVERY
                    count += 1
                    if self.idle:
                        previous_hand = None
                    elif skip:
                        hand = previous_hand if relaxed else None
                    else:
                        timestamp_ms = max(previous_time + 1, int(captured * 1000))
                        previous_time = timestamp_ms
                        started = time.perf_counter()
                        hand = previous_hand = detect(tracker, frame, timestamp_ms)
                        inference_ms = (time.perf_counter() - started) * 1000
                        if hand is not None:
                            last_hand_at = captured
                    self.latest = CameraFrame(frame, hand, captured, inference_ms)
        except Exception as exc:
            if not self.stop.is_set():
                self.error = str(exc)
        finally:
            if camera is not None:
                camera.release()
