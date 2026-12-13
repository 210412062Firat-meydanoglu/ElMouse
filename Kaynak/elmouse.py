import argparse
from collections import deque
import os
from pathlib import Path
import queue
import statistics
import sys
from threading import Thread
import time

from alerts import HandWatch, SoundPlayer
import autostart
from calibration import load_settings, save_json, settings_path
from gestures import GestureMouse, SENSITIVITY
from i18n import LANGUAGES, Texts, default_language
from lfm import EmbeddedLFM, LABELS, LocalLFM, MODEL_VARIANTS
from mouse_win import WindowsMouse, enable_dpi_awareness, keep_full_speed
from reading_intent import ReadingIntent
from tracking import Tracking
from ui import BG, GRIP, HEIGHT, TEXT, WIDTH, Dashboard, View, render_mini
from version import PROJECT_URL, VERSION
from window_win import MiniWindow, PreviewWindow, TrayIcon

import cv2
import numpy as np

from vision import CAMERA_BACKENDS, Camera, camera_names, clock, detect, hand_jpeg, landmarker, read_image


WINDOW = "ElMouse"


def frame_rate(stamps):
    """Frames per second over a run of capture times; 0 when they span no time.

    A camera can stamp two frames alike, so the span may be zero.
    """
    span = stamps[-1] - stamps[0] if len(stamps) > 1 else 0
    return (len(stamps) - 1) / span if span > 0 else 0


def slow_hint(fps, tracking_ms, texts=None):
    """A short reason on the status line when the camera or the processor is too slow."""
    texts = texts or Texts("tr")
    if tracking_ms > 30:
        return texts("slow_cpu", ms=f"{tracking_ms:.0f}")
    if fps and fps < 20:
        return texts("slow_camera", fps=f"{fps:.0f}")
    return None


def lfm_texts(lfm, texts):
    """Status line and first message of the local model for the settings card."""
    directory = getattr(lfm, "directory", None)
    if directory:
        status = texts("lfm_files")
        try:
            size = sum((directory / name).stat().st_size for name in (lfm.model_name, lfm.projector_name))
        except OSError:
            pass
        else:
            size_text = f"{size / 1_000_000_000:.2f}"
            status = texts("lfm_size", variant=lfm.variant_label,
                           size=size_text.replace(".", ",") if texts.language == "tr" else size_text)
        return status, "Yerel model arka planda yüklenir."
    if isinstance(lfm, LocalLFM):
        return texts("lfm_api"), ""
    return texts("lfm_missing"), ""


def tray_tip(texts, active, reading):
    state = texts("active") if active else texts("paused")
    return texts("tray_tip", state=f"{state} · {texts('reading_mode')}" if reading else state)


def tray_menu(tray, texts, active, reading):
    """The notification area menu; returns the chosen command: show, toggle, reading, exit, or None."""
    choice = tray.menu([
        (1, texts("tray_show"), False),
        None,
        (2, f"{texts('pause') if active else texts('start')}\tF8", False),
        (3, texts("reading_mode"), reading),
        None,
        (9, texts("tray_exit"), False),
    ])
    return {1: "show", 2: "toggle", 3: "reading", 9: "exit"}.get(choice)


def show_window(options, model, lfm):
    enable_dpi_awareness()
    # Before any worker thread starts: full speed behind full-screen programs.
    keep_full_speed()
    clicks = queue.SimpleQueue()
    analysis = queue.SimpleQueue()
    texts = Texts(options.language)
    window = PreviewWindow(WINDOW, WIDTH, HEIGHT, clicks, grip=GRIP, background=BG, text=TEXT,
                           icon=getattr(options, "icon", None), minimized=getattr(options, "minimized", False))
    dashboard = Dashboard(window.render_scale(), texts)
    mouse = WindowsMouse(window.route_pointer, free_drag=options.free_drag)
    camera_index = options.camera
    camera = Camera(camera_index, model, not options.no_mirror, options.camera_backend)
    lfm_directory = getattr(lfm, "directory", None)
    intent = ReadingIntent(lfm, available=bool(lfm_directory) or isinstance(lfm, LocalLFM))
    tracking = Tracking(camera, mouse, options.sensitivity, intent, side_pinches=not options.no_side_pinch,
                        shortcuts=options.shortcuts)
    tracking.gestures.wheel.reversed = options.reverse_scroll
    tracking.gestures.reading = getattr(options, "reading", False)
    settings_file = settings_path()
    remembered = None
    mini_camera, sound = options.mini_camera, options.sound
    settings_open, settings_tab = False, "control"
    autostart_on = autostart.available() and autostart.enabled()
    try:
        tray = TrayIcon(getattr(options, "icon", None), tray_tip(texts, False, tracking.gestures.reading))
    except OSError:
        tray = None  # no notification area (Explorer not running): the window still works
    watch, player = HandWatch(), SoundPlayer()
    was_active = False
    mini, last_mini, mini_failed = None, None, False
    aspect = 16 / 9  # shape of the camera picture, for the mini window
    cameras = []  # friendly names in Media Foundation order, filled in the background
    Thread(target=lambda: cameras.extend(camera_names()), daemon=True).start()
    tracking_times = deque(maxlen=60)
    camera_started = clock()
    lfm_status, lfm_message = lfm_texts(lfm, texts)
    analyzing = False
    last_frame = None
    last_render = None
    frame_times = deque(maxlen=30)
    settings_error = None

    def analyze(snapshot):
        try:
            label, elapsed = lfm.analyze(hand_jpeg(snapshot.image, snapshot.hand))
            analysis.put(f"{LABELS[label]}  ·  {elapsed:.0f} ms")
        except Exception as exc:
            analysis.put(str(exc))

    def open_camera(index):
        nonlocal camera, camera_index, last_frame, settings_error, camera_started
        camera.stop.set()
        camera.thread.join(timeout=0.25)
        camera_index = index
        camera = Camera(index, model, not options.no_mirror, options.camera_backend)
        tracking.camera = camera
        camera.thread.start()
        frame_times.clear()
        tracking_times.clear()
        last_frame = None
        settings_error = None
        camera_started = clock()
        watch.pause()  # the new camera's first empty frames are no lost hand

    def catch_point(x, y):
        """In reading mode, a pinch on the mini window ends reading mode (called from the tracking thread)."""
        shown = mini
        if not tracking.gestures.reading or shown is None or not shown.visible or shown.bounds is None:
            return False
        left, top, right, bottom = shown.bounds
        return left <= x < right and top <= y < bottom

    def set_reading(on):
        tracking.commands.put("reading-on" if on else "reading-off")

    window.catch_point = catch_point
    camera.thread.start()
    tracking.thread.start()
    try:
        while not window.closed:
            window.pump()
            if window.closed:
                break
            if window.catches:
                # A pinch on the mini window ends reading mode.
                window.catches = 0
                set_reading(False)
            while tray is not None and not tray.events.empty():
                event = tray.events.get_nowait()
                command = "show" if event == "left" else tray_menu(tray, texts, tracking.active,
                                                                     tracking.gestures.reading)
                if command == "show":
                    window.bring_to_front()
                elif command == "toggle":
                    tracking.commands.put("toggle")
                elif command == "reading":
                    set_reading(not tracking.gestures.reading)
                elif command == "exit":
                    window.close()
            if window.closed:
                break
            if tray is not None:
                tray.set_tip(tray_tip(texts, tracking.active, tracking.gestures.reading))
            if tracking.camera_retry:
                # F8 or Start while the camera failed: open it again, like the retry button.
                tracking.camera_retry = False
                if camera.error:
                    open_camera(camera_index)
            now = clock()
            control_active = tracking.active and tracking.calibration is None
            if control_active and not was_active:
                watch.pause()
            was_active = control_active
            frame = camera.latest
            fresh = frame is not None and now - frame.captured_at < GestureMouse.LOST_TIMEOUT
            if fresh and frame is not last_frame:
                last_frame = frame
                frame_times.append(frame.captured_at)
                tracking_times.append(frame.inference_ms)
                # Where the hand is in the picture; a short sound when it reaches the edge or leaves.
                alert = watch.update(now, control_active, frame.hand)
                if alert and sound:
                    player.play(alert)
            camera_label = None
            if len(cameras) > 1:
                name = cameras[camera_index] if camera_index < len(cameras) else f"Kamera {camera_index + 1}"
                camera_label = f"{name} ({camera_index + 1}/{len(cameras)})"
            elif camera.error:
                camera_label = f"Kamera {camera_index + 1}"

            while True:
                try:
                    x, y = clicks.get_nowait()
                except queue.Empty:
                    break
                control = dashboard.hit(x, y) or ""
                kind, _, value = control.partition(":")
                if control == "start":
                    tracking.commands.put("toggle")
                elif control == "settings":
                    settings_open = not settings_open
                elif kind == "tab":
                    settings_tab = value
                elif control == "toggle:reading":
                    set_reading(not tracking.gestures.reading)
                elif control == "toggle:autostart" and autostart.available():
                    try:
                        autostart_on = autostart.set_enabled(not autostart_on)
                    except OSError:
                        autostart_on = autostart.enabled()  # Windows refused: show what is in effect
                elif control == "project":
                    try:
                        os.startfile(PROJECT_URL)  # the default browser; ElMouse itself goes online for nothing
                    except OSError:
                        pass
                elif kind == "language" and value != texts.language:
                    texts = Texts(value)
                    dashboard = Dashboard(window.render_scale(), texts)
                    lfm_status = lfm_texts(lfm, texts)[0]
                    last_render = last_mini = None
                elif kind == "speed":
                    tracking.commands.put(value)
                elif control == "toggle:free_drag":
                    tracking.commands.put("toggle-drag")
                elif control == "toggle:reverse":
                    tracking.commands.put("reverse-scroll")
                elif control == "toggle:shortcuts":
                    tracking.commands.put("toggle-shortcuts")
                elif kind == "mini":
                    mini_camera = value
                elif control == "toggle:sound":
                    sound = not sound
                    if sound:
                        player.play("edge")  # what the alerts sound like
                elif control == "calibrate":
                    tracking.commands.put("calibrate")
                elif control == "defaults":
                    tracking.commands.put("defaults")
                elif control == "toggle:intent" and intent.available:
                    tracking.commands.put("toggle-intent")
                elif control == "analyze" and intent.available and fresh and frame.hand and not analyzing:
                    analyzing = True
                    Thread(target=analyze, args=(frame,), daemon=True).start()
                elif control == "files" and lfm_directory:
                    try:
                        os.startfile(lfm_directory)
                    except OSError:
                        lfm_message = "Model klasörü Dosya Gezgini’nde açılamadı."
                elif control == "camera_settings" and camera.error:
                    try:
                        os.startfile("ms-settings:privacy-webcam")
                    except OSError:
                        settings_error = "Ayarlar → Gizlilik ve güvenlik → Kamera bölümünü açın."
                elif control == "camera_retry" and camera.error:
                    open_camera(camera_index)
                elif control == "camera_switch" and camera_label:
                    # Without names, try the next few indexes in turn.
                    open_camera((camera_index + 1) % (len(cameras) if len(cameras) > 1 else 4))
            if window.closed:
                break

            if analyzing:
                try:
                    lfm_message = analysis.get_nowait()
                    analyzing = False
                except queue.Empty:
                    pass

            fps = frame_rate(frame_times) if fresh else 0
            camera_message = settings_error or camera.error or camera.status
            model_message = ""
            hand_check = tracking.gate.verifier
            if intent.enabled and intent.confirmed_at is not None and now - intent.confirmed_at < 2:
                model_message = "LFM3 sıkıştırma pozunu doğruladı."
            elif (intent.enabled and hand_check is not None and hand_check.rejected_at is not None
                    and now - hand_check.rejected_at < 3):
                model_message = "LFM3: Kameradaki nesne el değil, imleci oynatmıyor."
            elif intent.enabled and intent.busy and not analyzing:
                model_message = "LFM3 el hareketini değerlendiriyor…"
            minimized = window.minimized()
            # Paused and out of sight: nothing needs the hand model. Paused
            # in sight: the hand only feeds the preview, at half the rate.
            paused = not tracking.active and tracking.calibration is None
            camera.idle = minimized and paused
            camera.relaxed = paused
            # The choices made in the window are used again at the next start.
            current = {"camera": camera_index, "free_drag": mouse.free_drag, "sensitivity": tracking.sensitivity,
                       "reverse_scroll": tracking.gestures.wheel.reversed, "language": texts.language,
                       "mini_camera": mini_camera, "sound": sound, "shortcuts": tracking.gestures.shortcuts,
                       "reading": tracking.gestures.reading}
            if current != remembered:
                if remembered is not None:
                    try:
                        save_json(settings_file, current)
                    except OSError:
                        pass
                remembered = current
            visible_frame = frame if fresh else None
            hand_state = watch.state if fresh else "none"
            edges = watch.edges if fresh else ()
            if visible_frame is not None:
                frame_height, frame_width = visible_frame.image.shape[:2]
                aspect = frame_width / frame_height
            # The small window in a screen corner, while the main window is not in front.
            if mini_camera != "off" and not mini_failed and not window.foreground():
                if mini is None:
                    try:
                        mini = MiniWindow()
                    except OSError:
                        mini_failed = True  # keep the saved choice; try again at the next start
                if mini is not None:
                    mini.place(mini_camera, aspect)
                    mini.show(True)
                    mini.fade()
                    if visible_frame is None:
                        label = texts("mini_no_camera")
                    elif not tracking.active:
                        label = texts("mini_paused")
                    elif tracking.gestures.reading:
                        label = texts("mini_reading")  # and the way out of it
                    else:
                        label = texts.say(tracking.mode)
                    mini_key = (id(visible_frame), hand_state, edges, tracking.active, label, mini.size)
                    if mini_key != last_mini:
                        mini.paint(render_mini(visible_frame, mini.size, mini.scale, hand_state, edges,
                                               tracking.active, label))
                        last_mini = mini_key
            elif mini is not None:
                mini.show(False)
                last_mini = None
            if not minimized:
                scale = window.render_scale()
                if scale != dashboard.scale:
                    dashboard = Dashboard(scale, texts)
                    last_render = None
                hint = tracking_ms = None
                if fresh and tracking_times:
                    # The median keeps the status line steady instead of changing every frame.
                    tracking_ms = round(statistics.median(tracking_times))
                    if now - camera_started > 4 and len(tracking_times) >= 10:
                        hint = slow_hint(fps, tracking_ms, texts)
                view = View(
                    snapshot=visible_frame, camera_message=camera_message, camera_error=bool(camera.error),
                    camera_label=camera_label, active=tracking.active, mode=tracking.mode,
                    tracking_error=tracking.error, notice=tracking.notice, model_message=model_message, fps=fps,
                    backend=camera.backend, hint=hint, hand_state=hand_state, edges=edges,
                    sensitivity=tracking.sensitivity, reversed_scroll=tracking.gestures.wheel.reversed,
                    free_drag=mouse.free_drag, shortcuts=tracking.gestures.shortcuts,
                    intent_enabled=intent.enabled, intent_available=intent.available,
                    calibrating=tracking.calibration is not None, analyzing=analyzing,
                    can_analyze=intent.available and fresh and frame.hand is not None and not analyzing,
                    model_files=bool(lfm_directory), lfm_status=lfm_status, lfm_message=lfm_message,
                    settings_open=settings_open, mini_camera=mini_camera, sound=sound, tracking_ms=tracking_ms,
                    reading=tracking.gestures.reading, settings_tab=settings_tab, autostart=autostart_on,
                    autostart_available=autostart.available(), version=VERSION,
                )
                render_key = view.key()
                if render_key != last_render:
                    window.paint(dashboard.render(view))
                    last_render = render_key
            else:
                last_render = None
            # The window follows a hand drag from this loop. Poll faster then,
            # so the window keeps pace with the 120 Hz pointer updates.
            time.sleep(0.008 if window.drag else 0.021)
    finally:
        tracking.stop.set()
        camera.stop.set()
        tracking.thread.join(timeout=0.5)
        if mini is not None:
            mini.close()
        if tray is not None:
            tray.close()  # otherwise the icon stays next to the clock until the pointer passes over it
        window.close()
        camera.thread.join(timeout=0.75)


def claim_single_instance(name="Local\\ElMouse.Running"):
    """Return a handle that marks this ElMouse as running, or None if one already runs.

    Two instances fight over the camera and both move the pointer. A second
    start brings the running window to the front instead (show_running_instance).
    """
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateMutexW(None, False, name)
    if not handle:
        return True  # Cannot tell; do not block the start.
    if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
        return handle
    kernel.CloseHandle(handle)
    return None


def show_running_instance():
    import ctypes
    from ctypes import wintypes

    user = ctypes.WinDLL("user32", use_last_error=True)
    user.FindWindowW.restype = wintypes.HWND
    user.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user.SetForegroundWindow.argtypes = [wintypes.HWND]
    user.IsIconic.argtypes = [wintypes.HWND]
    window = user.FindWindowW(PreviewWindow.CLASS_NAME, None)
    if window:
        # Restore only a minimized window: a maximized one stays maximized.
        user.ShowWindow(window, 9 if user.IsIconic(window) else 5)  # SW_RESTORE / SW_SHOW
        user.SetForegroundWindow(window)


def report(text, error=False):
    # The packaged ElMouse.exe has no console, so diagnostics use a dialog there.
    stream = sys.stderr if error else sys.stdout
    if stream is not None:
        print(text, file=stream)
    elif getattr(sys, "frozen", False):
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, WINDOW, 0x10 if error else 0x40)


class Parser(argparse.ArgumentParser):
    # --help and option errors must also be visible in the packaged program.
    def _print_message(self, message, file=None):
        if message:
            report(message.rstrip())

    def error(self, message):
        report(f"{self.format_usage().rstrip()}\n{self.prog}: hata: {message}", error=True)
        self.exit(2)


def benchmark_image(options, model, lfm):
    image = read_image(options.test_image)
    durations = []
    detections = 0
    last_hand = None
    with landmarker(model) as tracker:
        for index in range(65):
            start = time.perf_counter()
            hand = detect(tracker, image, index * 33)
            ms = (time.perf_counter() - start) * 1000
            if index >= 5:
                durations.append(ms)
                if hand is not None:
                    detections += 1
                    last_hand = hand
    p95 = np.percentile(durations, 95)
    lines = [f"MediaPipe ({image.shape[1]}×{image.shape[0]}): {detections}/60, "
             f"p50={statistics.median(durations):.1f} ms, p95={p95:.1f} ms"]
    if last_hand is None:
        raise RuntimeError("\n".join(lines + ["Test görüntüsünde el tespit edilemedi."]))
    if options.lfm_samples:
        jpeg = hand_jpeg(image, last_hand)
        success = 0
        for sample in range(options.lfm_samples):
            try:
                label, ms = lfm.analyze(jpeg)
                lines.append(f"LFM3 {sample + 1}: {label}, {ms:.0f} ms")
                success += 1
            except RuntimeError as exc:
                lines.append(f"LFM3 {sample + 1}: {exc}")
        if not success:
            raise RuntimeError("\n".join(lines + ["LFM3 görüntü testi sonuç vermedi."]))
    report("\n".join(lines))


def test_camera(options, model):
    camera = Camera(options.camera, model, not options.no_mirror, options.camera_backend)
    camera.thread.start()
    try:
        # Media Foundation can wait about ten seconds before the DirectShow fallback.
        deadline = time.monotonic() + 25
        while camera.latest is None and camera.error is None and time.monotonic() < deadline:
            time.sleep(0.05)
        if camera.latest is None:
            raise RuntimeError(camera.error or "Kamera zamanında görüntü vermedi.")
        height, width = camera.latest.image.shape[:2]
        stamps, last = [], camera.latest
        end = time.monotonic() + 3
        stamps.append(last.captured_at)
        while time.monotonic() < end and camera.error is None:
            frame = camera.latest
            if frame is not last:
                stamps.append(frame.captured_at)
                last = frame
            time.sleep(0.004)
        fps = frame_rate(stamps)
        result = (f"Kamera {options.camera} ({camera.backend}): {width}×{height}, {fps:.0f} FPS, "
                  f"el takibi {last.inference_ms:.0f} ms.")
    finally:
        camera.stop.set()
        camera.thread.join(timeout=2)
    # Release the device before the dialog, so ElMouse can open it right away.
    report(result)


def main():
    parser = Parser(description="Windows kamera fare kontrolü")
    parser.add_argument("--camera", type=int, help="Kamera numarası (varsayılan: son seçilen, yoksa 0).")
    parser.add_argument("--camera-backend", choices=CAMERA_BACKENDS, default="auto",
                        help="auto önce Media Foundation'ı, gerekirse DirectShow'u dener.")
    parser.add_argument("--sensitivity", choices=SENSITIVITY, help="Hareket hassasiyeti (varsayılan: son seçilen).")
    parser.add_argument("--language", choices=LANGUAGES,
                        help="Pencere dili / window language: tr, en (varsayılan: son seçilen, yoksa Windows dili).")
    parser.add_argument("--no-mirror", action="store_true")
    parser.add_argument("--minimized", action="store_true",
                        help="Pencereyi küçültülmüş aç (Windows ile başlatırken kullanılır).")
    parser.add_argument("--no-side-pinch", action="store_true",
                        help="Yan açıdaki sıkıştırmalar için ek 3B algılamayı kapat.")
    parser.add_argument("--no-shortcuts", action="store_true",
                        help="Kopyala (yüzük parmağı) ve yapıştır (serçe parmağı) pozlarını kapat.")
    holding = parser.add_mutually_exclusive_group()
    # A held left pinch holds the left button anywhere, like a mouse (default).
    holding.add_argument("--free-drag", action="store_true",
                         help="Sol sıkıştırmayı her yerde fare tuşu gibi basılı tut (varsayılan).")
    holding.add_argument("--no-free-drag", action="store_true",
                         help="Basılı tutmayı yalnızca pencere başlığı ve kaydırma çubuğuyla sınırla.")
    lfms = parser.add_mutually_exclusive_group()
    lfms.add_argument("--lfm-url")
    lfms.add_argument("--lfm-dir", type=Path)
    parser.add_argument("--lfm-model")
    parser.add_argument("--lfm-quant", choices=MODEL_VARIANTS, default="q8")
    diagnostics = parser.add_mutually_exclusive_group()
    diagnostics.add_argument("--test-image", type=Path)
    diagnostics.add_argument("--test-camera", action="store_true")
    parser.add_argument("--lfm-samples", type=int, default=0)
    options = parser.parse_args()
    if options.camera is not None and options.camera < 0:
        parser.error("--camera sıfır veya daha büyük olmalı.")
    if options.lfm_samples < 0 or (options.lfm_samples and not options.test_image):
        parser.error("--lfm-samples test görüntüsüyle kullanılmalı.")
    # Choices made in the window last time, unless given on the command line.
    saved = load_settings(settings_path(), tuple(SENSITIVITY))
    if options.camera is None:
        options.camera = saved.get("camera", 0)
    options.sensitivity = options.sensitivity or saved.get("sensitivity", "normal")
    options.free_drag = not options.no_free_drag and (options.free_drag or saved.get("free_drag", True))
    options.reverse_scroll = saved.get("reverse_scroll", False)
    options.language = options.language or saved.get("language") or default_language()
    options.mini_camera = saved.get("mini_camera", "top-right")
    options.sound = saved.get("sound", True)
    options.shortcuts = not options.no_shortcuts and saved.get("shortcuts", True)
    options.reading = saved.get("reading", False)
    project = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    model = project / "assets" / "hand_landmarker.task"
    if not model.exists() and not getattr(sys, "frozen", False):
        model = project.parent / "assets" / "hand_landmarker.task"
    icon = model.parent / "ElMouse.ico"
    options.icon = icon if icon.is_file() else None
    if not options.test_image:
        # Kept for the lifetime of the process; Windows releases it on exit.
        instance = claim_single_instance()
        if instance is None:
            if options.test_camera:
                report("ElMouse zaten açık. Kamerayı sınamak için önce ElMouse'u kapatın.", error=True)
                sys.exit(1)
            if not options.minimized:  # a start with Windows never pops up the open window
                show_running_instance()
            return
    if options.test_camera:
        test_camera(options, model)
        return
    lfm = (LocalLFM(options.lfm_url, options.lfm_model) if options.lfm_url
           else EmbeddedLFM(project, options.lfm_dir, options.lfm_quant))
    with lfm:
        if options.test_image:
            benchmark_image(options, model, lfm)
        else:
            show_window(options, model, lfm)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, cv2.error) as error:
        report(f"ElMouse: {error}" if sys.stderr is not None else str(error), error=True)
        sys.exit(1)
