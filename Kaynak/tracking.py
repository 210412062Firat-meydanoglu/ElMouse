from collections import deque
import math
from queue import Empty, SimpleQueue
from statistics import median
from threading import Event, Thread
import time

from gestures import GestureMouse, SENSITIVITY
from calibration import Calibration, load_profile, profile_path, save_profile


def window_of(target):
    return target[0] if target else None


# Same clock as the camera frames (vision.clock); compared with captured_at.
clock = time.perf_counter


class HandGate:
    """Decide whether a newly detected hand may drive the pointer.

    A pillow at the edge of a user's camera view was sometimes detected as a
    hand about half the size of the real one (palm 0.11 against 0.16-0.25) and
    moved the pointer. After an absence a hand must stay in view for a moment,
    and a newcomer much smaller than the hand used in the last minutes is
    ignored. A hand that is already in use may move closer or farther freely.
    In three recorded sessions no click, scroll or drag happened within 0.25 s
    of the hand appearing, so the short wait costs nothing in practice.

    With a verifier (the local LFM3 model), the newcomer is also shown to the
    model on its first frame. The model never delays a hand: in a recorded
    session its answers took 0.21-0.35 s (the GPU wakes from power saving),
    and waiting for them made each new hand start 0.1 s later. Instead, a
    "no hand" before the wait ends keeps the newcomer out, and one that comes
    within REVOKE_WINDOW of the question takes it back at once. A rejected
    newcomer is asked again after RECHECK, in case the model erred on a real
    hand, and only a "hand" answer lets it in then, so a pillow that stays in
    view cannot slip in at every recheck. Later answers are ignored, so a hand
    in use is never taken away. Without a usable model the joints decide.
    """

    ABSENCE = GestureMouse.LOST_TIMEOUT
    ACQUIRE = 0.20
    SMALLER = 0.55
    MEMORY = 120.0
    REVOKE_WINDOW = 0.8
    RECHECK = 1.0
    JUMP = 1.5

    def __init__(self, verifier=None):
        self.sizes = deque(maxlen=240)
        self.verifier = verifier
        self.episode = 0
        self.reset()

    def reset(self):
        self.present_since = None
        self.last_seen = None
        self.admitted = False
        self.sampled_at = float("-inf")
        self.last_palm = None
        self.question = None
        self.asked_at = None
        self.doubted = False  # the model said "no hand" in this appearance

    def reference(self, now):
        recent = [size for when, size in self.sizes if now - when <= self.MEMORY]
        return median(recent) if len(recent) >= 10 else None

    def _verdict(self, hand, now, image):
        """The model's answer for the current newcomer: True, False or None."""
        if self.verifier is None or image is None:
            return None
        if self.question is not None:
            answer = self.verifier.answer(self.question, now)
            if answer is True:
                return True
            if answer is False:
                self.doubted = True
                if now - self.asked_at < self.RECHECK:
                    return False
            elif self.verifier.waiting(self.question):
                return None
        # Not asked yet in this appearance, time to ask again after a "no", or
        # the last question failed. A model that cannot be asked (switched
        # off, failing) leaves the decision to the joints, also after a "no".
        question = (self.episode, now)
        if self.verifier.ask(question, image, hand, now):
            self.question, self.asked_at = question, now
        else:
            self.doubted = False
        return None

    def _rejected_late(self, now):
        return (self.verifier is not None and self.question is not None
                and now - self.asked_at <= self.REVOKE_WINDOW
                and self.verifier.answer(self.question, now) is False)

    def admit(self, hand, now, image=None, *, holding_drag=False):
        absence = GestureMouse.DRAG_LOST_TIMEOUT if holding_drag and self.admitted else self.ABSENCE
        if hand is None:
            if not self.admitted:
                # A candidate must be seen in every frame while it is checked.
                self.present_since = None
            elif self.last_seen is not None and now - self.last_seen >= absence:
                self.present_since, self.admitted = None, False
            return False
        size = hand.palm_size
        # The tracker can also hop from one object to another between frames.
        # The palm of a real hand moved at most 0.57 palm sizes per frame in
        # the recordings; a far larger jump is treated as a new appearance.
        jumped = (self.last_palm is not None and self.last_seen is not None
                  and math.dist(hand.palm, self.last_palm) > self.JUMP * size)
        if self.present_since is None or self.last_seen is None or now - self.last_seen >= absence or jumped:
            self.present_since, self.admitted = now, False
            # A new appearance: earlier model answers no longer apply.
            self.episode += 1
            self.question = self.asked_at = None
            self.doubted = False
        self.last_seen = now
        self.last_palm = hand.palm
        if not self.admitted:
            reference = self.reference(now)
            verdict = self._verdict(hand, now, image)
            if reference is not None and size < self.SMALLER * reference and verdict is not True:
                self.present_since = now
                return False
            if verdict is False:
                self.present_since = now
                return False
            if now - self.present_since < self.ACQUIRE:
                return False
            if self.doubted and verdict is not True:
                return False  # rejected before: only a new "hand" answer lets it in
            self.admitted = True
        elif not holding_drag and self._rejected_late(now):
            # The model's "no" arrived just after the wait: take it back.
            self.admitted = False
            self.doubted = True
            self.present_since = now
            return False
        if now - self.sampled_at >= 0.5:
            self.sizes.append((now, size))
            self.sampled_at = now
        return True


class Tracking:
    PERIOD = 0.008
    # Gesture results shown on the status line for a moment after they happen.
    FLASH = {"Sol tık": 0.32, "Çift tık": 0.6, "Sağ tık": 0.32, "Sürükleme bitti": 0.32, "Sayfa aşağı": 0.32,
             "Sayfa yukarı": 0.32, "Kopyalandı": 0.9, "Yapıştırıldı": 0.9}

    def __init__(self, camera, mouse, sensitivity, intent=None, *, side_pinches=True, shortcuts=True):
        self.camera = camera
        self.mouse = mouse
        self.gestures = GestureMouse(mouse, sensitivity, side_pinches=side_pinches, shortcuts=shortcuts)
        # With intent assist, the local model also checks each new hand.
        check_hands = getattr(intent, "check_hands", None)
        self.gate = HandGate(check_hands() if callable(check_hands) else None)
        self.profile = profile_path()
        self.gestures.thresholds = load_profile(self.profile)
        self.calibration = None
        self.notice = ""
        self.sensitivity = sensitivity
        self.intent = intent
        self.active = False
        # Set when F8 or Start comes while the camera does not work; the
        # window loop then opens the camera again, as its retry button does.
        self.camera_retry = False
        self.mode = "El bekleniyor"
        self.error = None
        self.commands = SimpleQueue()
        self.stop = Event()
        self.thread = Thread(target=self._run, daemon=True)

    def _commands(self):
        toggle = False
        while True:
            try:
                command = self.commands.get_nowait()
            except Empty:
                return toggle
            if command == "toggle":
                toggle = not toggle
            elif command == "toggle-drag":
                # A hand click on the mode button stays latched until release.
                if not self.gestures.clicked:
                    self._release()
                if self.intent:
                    self.intent.clear()
                self.mouse.free_drag = not self.mouse.free_drag
            elif command in ("calibrate", "defaults"):
                self.active = False
                self.error = None
                self._release()
                if self.intent:
                    self.intent.clear()
                if command == "defaults":
                    self.calibration = None
                    try:
                        self.profile.unlink(missing_ok=True)
                        self.gestures.thresholds = {}
                        self.notice = "Varsayılan tık ayarı · F8 ile başlat"
                    except OSError:
                        self.notice = "Kayıtlı ayar silinemedi"
                elif self.calibration:
                    self.calibration = None
                    self.notice = "Tık ayarı iptal edildi"
                else:
                    self.calibration = Calibration(clock())
                    self.notice = self.calibration.prompt
            elif command == "reverse-scroll":
                self.gestures.reverse_scroll()
                if self.intent:
                    self.intent.clear()
            elif command == "toggle-intent" and self.intent:
                self.intent.toggle()
            elif command == "toggle-shortcuts":
                # Copy (ring finger) and paste (little finger) poses on or off.
                self.gestures.shortcuts = not self.gestures.shortcuts
            elif command in ("reading-on", "reading-off"):
                reading = command == "reading-on"
                if reading != self.gestures.reading:
                    # Like the drag mode: a hand click on the button finishes first.
                    if not self.gestures.clicked:
                        self._release()
                    if self.intent:
                        self.intent.clear()
                    self.gestures.reading = reading
            elif command in SENSITIVITY:
                self.sensitivity = command
                self.gestures.set_sensitivity(command)

    def _run(self):
        key8 = self.mouse.pressed(self.mouse.F8)
        last_frame = None
        gated, usable = None, False
        previous_target = None
        retry_release_at = 0.0
        flash_until = 0
        shown_mode = ""
        try:
            while not self._wait():
                now = clock()
                # A drag or a partial Windows click can leave one button down
                # when the input desktop changes during release. Keep retrying
                # only that button while paused, before accepting new gestures.
                if getattr(self.mouse, "pending_up", None) is not None:
                    self.active = False
                    if now < retry_release_at:
                        continue
                    retry_release_at = now + 0.10
                    if not self.mouse.retry_release():
                        continue
                key = self.mouse.pressed(self.mouse.F8)
                toggle = self._commands() or (key and not key8)
                key8 = key
                camera = self.camera
                if self.mouse.pressed(self.mouse.F9) or camera.error:
                    if toggle and camera.error:
                        # A camera that was not ready yet (at sign-in, say) or was
                        # unplugged: F8 asks for it again instead of doing nothing.
                        self.camera_retry = True
                    if self.calibration:
                        self.calibration = None
                        self.notice = "Tık ayarı iptal edildi"
                    if self.active:
                        self._release()
                        if self.intent:
                            self.intent.clear()
                    self.active = False
                elif toggle:
                    if self.calibration:
                        self.calibration = None
                        self.notice = "Tık ayarı iptal edildi"
                        continue
                    self.notice = ""
                    self._release()
                    if self.intent:
                        self.intent.clear()
                    self.error = None
                    self.active = not self.active
                    if self.active and self.intent:
                        self.intent.warm()
                    last_frame = None
                    self.gate.reset()
                    gated, usable = None, False
                    flash_until = 0
                if self.calibration:
                    frame = camera.latest
                    if now > self.calibration.deadline:
                        self.calibration = None
                        self.notice = "Örnek alınamadı · Tık ayarını yeniden aç"
                    elif frame is not None and frame is not last_frame and now - frame.captured_at < 0.20:
                        last_frame = frame
                        if self.calibration.observe(frame.hand, frame.captured_at):
                            try:
                                save_profile(self.profile, self.calibration.thresholds)
                                self.gestures.thresholds = self.calibration.thresholds
                                self.notice = "Tık ayarı kaydedildi · F8 ile başlat"
                            except OSError:
                                self.notice = "Tık ayarı kaydedilemedi"
                            self.calibration = None
                        else:
                            self.notice = self.calibration.prompt
                    continue
                if not self.active:
                    continue
                try:
                    frame = camera.latest
                    fresh = frame is not None and now - frame.captured_at < self.gestures.LOST_TIMEOUT
                    if frame is not None and frame is not gated:
                        gated = frame
                        usable = fresh and self.gate.admit(frame.hand, frame.captured_at, frame.image,
                                                           holding_drag=self.gestures.dragging)
                    if not fresh or not usable:
                        self.gestures.missing(now)
                        if last_frame is not None:
                            last_frame = None
                            if self.intent:
                                self.intent.clear()
                    elif frame is not last_frame:
                        last_frame = frame
                        dragging = self.gestures.dragging
                        target = previous_target if dragging else self.mouse.foreground_target()
                        if not dragging and target != previous_target:
                            # Pages that retitle their tab while scrolling keep
                            # the same window. Only a new window resets gestures.
                            if window_of(target) != window_of(previous_target):
                                self.gestures.target_changed()
                            if self.intent:
                                self.intent.clear()
                            previous_target = target
                        assist = bool(not dragging and target and self.intent and self.intent.enabled)
                        own = self.mouse.over_own_window()
                        self.gestures.update(frame.hand, frame.captured_at,
                                             not dragging and bool(target) and not own, assist,
                                             self._clicks_allowed(own))
                        hint = self.gestures.pending_intent
                        if self.intent:
                            self.intent.observe(frame)
                            if hint is not None and assist:
                                if (self.intent.consider(target, hint, frame)
                                        and self.mouse.foreground_target() == target
                                        and self.gestures.confirm_intent(hint, frame.captured_at)):
                                    self.intent.confirmed_at = now
                        flash = self.FLASH.get(self.gestures.mode)
                        if flash:
                            shown_mode, flash_until = self.gestures.mode, now + flash
                    self.gestures.advance_pointer(now)
                    settle = getattr(self.mouse, "settle", None)
                    if settle is not None:
                        settle()
                    self.mode = shown_mode if now < flash_until else self.gestures.mode
                except Exception as exc:  # noqa: BLE001 - keep the thread alive, release buttons
                    self._halt(str(exc) if isinstance(exc, OSError) else f"Hareket işlenemedi: {exc}")
        finally:
            self._release()
            if getattr(self.mouse, "pending_up", None) is not None:
                self.mouse.retry_release()

    def _clicks_allowed(self, own_window):
        """Whether a pinch may start a click now.

        Always outside reading mode. In reading mode only on ElMouse's own
        window, or on the mini camera window, where a pinch ends reading mode.
        """
        if not self.gestures.reading or own_window:
            return True
        over_catch = getattr(self.mouse, "over_catch", None)
        return bool(over_catch is not None and over_catch())

    def _wait(self):
        # Event.wait() rounds up to the 15.6 ms Windows tick (64 Hz).
        # time.sleep() uses a high-resolution timer and keeps ~120 Hz.
        if not self.stop.is_set():
            time.sleep(self.PERIOD)
        return self.stop.is_set()

    def _release(self):
        try:
            self.gestures.reset()
        except OSError:
            # Windows refused the button release. Clear the state regardless.
            self.gestures.dragging = False
            self.gestures.reset()

    def _halt(self, message):
        self.active = False
        self.error = message
        if self.intent:
            self.intent.clear()
        self._release()
