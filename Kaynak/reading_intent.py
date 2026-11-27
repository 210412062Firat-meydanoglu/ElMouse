from queue import Empty, SimpleQueue
from threading import Thread

from gestures import PinchHint
from vision import hand_jpeg, warmup_jpeg


class ReadingIntent:
    DEADLINE = 0.65

    def __init__(self, model, available=True):
        self.model = model
        self.available = available
        self.enabled = available
        self.results = SimpleQueue()
        self.busy = False
        self.warm_requested = False
        self.generation = 0
        self.failure_until = 0.0
        self.clear()

    def clear(self):
        self.generation += 1
        self.offered = None
        self.result = None
        self.confirmed_at = None

    def toggle(self):
        if self.available:
            self.enabled = not self.enabled
            self.clear()
            self.warm()

    def warm(self):
        start = getattr(self.model, "warm", None)
        if self.enabled and start and not self.warm_requested:
            self.warm_requested = True
            Thread(target=self._warm, args=(start,), daemon=True).start()

    def _warm(self, start):
        try:
            start(warmup_jpeg())
        except (RuntimeError, ValueError):
            # Let the next F8 start or toggle prime the model again.
            self.warm_requested = False

    def observe(self, frame):
        try:
            request, answer, failed = self.results.get_nowait()
        except Empty:
            pass
        else:
            self.busy = False
            if request[0][0] == self.generation:
                self.result = request, answer
                if failed:
                    self.failure_until = frame.captured_at + 5

    def _query(self, request, frame):
        answer, failed = False, False
        try:
            label, _ = self.model.analyze(hand_jpeg(frame.image, frame.hand))
            answer = label in ("INDEX_PINCH", "MIDDLE_PINCH")
        except Exception:
            # Input remains governed by local gestures when inference fails.
            failed = True
        self.results.put((request, answer, failed))

    def check_hands(self):
        return HandCheck(self)

    def consider(self, target, hint, frame):
        now = frame.captured_at
        key = (self.generation, target, hint)
        if not self.enabled or not target or not isinstance(hint, PinchHint):
            return False
        if self.result:
            (result_key, sampled_at), answer = self.result
            self.result = None
            if result_key == key and answer and now - sampled_at <= self.DEADLINE:
                return True
        if self.busy or self.offered == key or now < self.failure_until:
            return False
        self.busy = True
        self.offered = key
        Thread(target=self._query, args=((key, now), frame), daemon=True).start()
        return False


class HandCheck:
    """Let the local model confirm that a newly detected hand is a hand.

    MediaPipe sometimes found a hand in a pillow at the edge of the view. A new
    hand already waits a moment before it may move the pointer (HandGate), and
    the model looks at it during that wait. Only a loaded model is asked, so an
    answer normally arrives within the wait; without one, the joints decide.
    """

    FAILURE_PAUSE = 5.0

    def __init__(self, intent):
        self.intent = intent
        self.results = SimpleQueue()
        self.pending = None
        self.answers = {}
        self.failure_until = 0.0
        self.rejected_at = None

    def usable(self, now):
        model = self.intent.model
        return bool(self.intent.enabled and callable(getattr(model, "check_hand", None))
                    and getattr(model, "ready", True) and self.pending is None
                    and now >= self.failure_until)

    def ask(self, key, image, hand, now):
        self._collect(now)
        if not self.usable(now):
            return False
        self.pending = key
        Thread(target=self._query, args=(key, image, hand), daemon=True).start()
        return True

    def answer(self, key, now):
        """True for a hand, False when the model saw none, None while unknown."""
        self._collect(now)
        if not self.intent.enabled:
            return None
        answer = self.answers.get(key)
        if answer is False:
            self.rejected_at = now
        return answer

    def waiting(self, key):
        return self.intent.enabled and key == self.pending

    def _collect(self, now):
        while True:
            try:
                key, verdict = self.results.get_nowait()
            except Empty:
                return
            if key == self.pending:
                self.pending = None
            if verdict is None:
                self.failure_until = now + self.FAILURE_PAUSE
                continue
            self.answers[key] = verdict
            while len(self.answers) > 16:
                self.answers.pop(next(iter(self.answers)))

    def _query(self, key, image, hand):
        verdict = None
        try:
            verdict, _ = self.intent.model.check_hand(hand_jpeg(image, hand))
        except Exception:
            # The joints keep deciding when inference fails.
            verdict = None
        self.results.put((key, verdict))
