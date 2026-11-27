"""Where the hand is in the picture, and short sounds when it reaches the edge or is lost.

HandWatch reads the camera's own hand detection (before the gesture engine)
and says whether the hand is tracked, at the edge of the picture, or gone. It
asks for a sound only while mouse control runs, once per event, and never
more often than every SOUND_GAP seconds.
"""
from io import BytesIO
import math
from queue import Empty, SimpleQueue
import struct
from threading import Thread
import wave

EDGE_MARGIN = 0.04  # share of the picture width or height


def hand_edges(hand, margin=EDGE_MARGIN):
    """The picture edges ('left', 'right', 'top', 'bottom') that a hand joint touches or crosses."""
    xs = [x for x, _ in hand.points]
    ys = [y for _, y in hand.points]
    edges = []
    if min(xs) < margin:
        edges.append("left")
    if max(xs) > 1 - margin:
        edges.append("right")
    if min(ys) < margin:
        edges.append("top")
    if max(ys) > 1 - margin:
        edges.append("bottom")
    return tuple(edges)


class HandWatch:
    """State of the hand for the window: 'tracked', 'edge', 'lost' or 'none'."""

    LOST_AFTER = 0.5  # gone this long counts as lost ...
    SEEN_BEFORE = 0.4  # ... after it was visible this long
    EDGE_AFTER = 0.25  # at the edge this long before the sound
    EDGE_REARM = 0.8  # away from the edge this long before the next edge sound
    SOUND_GAP = 2.0

    def __init__(self):
        self.seen_since = self.last_seen = None
        self.edge_since = None
        self.inside_since = None
        self.lost_armed = False
        self.edge_armed = True
        self.last_sound = -1e9
        self.state, self.edges = "none", ()

    def update(self, now, active, hand):
        """Read one camera frame (hand may be None). Returns the sound to play, or None."""
        sound = None
        if hand is not None:
            if self.seen_since is None:
                self.seen_since = now
            self.last_seen = now
            if now - self.seen_since >= self.SEEN_BEFORE:
                self.lost_armed = True
            self.edges = hand_edges(hand)
            if self.edges:
                self.inside_since = None
                if self.edge_since is None:
                    self.edge_since = now
                self.state = "edge"
                if (active and self.edge_armed and now - self.edge_since >= self.EDGE_AFTER
                        and now - self.last_sound >= self.SOUND_GAP):
                    sound, self.edge_armed = "edge", False
            else:
                self.edge_since = None
                if self.inside_since is None:
                    self.inside_since = now
                if now - self.inside_since >= self.EDGE_REARM:
                    self.edge_armed = True
                self.state = "tracked"
        else:
            self.seen_since = self.edge_since = self.inside_since = None
            self.edges = ()
            if self.last_seen is not None and now - self.last_seen >= self.LOST_AFTER:
                self.state = "lost" if self.lost_armed or self.state == "lost" else "none"
                if active and self.lost_armed and now - self.last_sound >= self.SOUND_GAP:
                    sound = "lost"
                self.lost_armed = False
                self.edge_armed = True
            elif self.last_seen is None:
                self.state = "none"
        if sound:
            self.last_sound = now
        return sound

    def pause(self):
        """Paused: keep showing the hand, but a later loss is no surprise."""
        self.lost_armed = False


def tone(notes, rate=22050, volume=0.20):
    """A soft WAV of (frequency, milliseconds) notes, faded in and out so it does not click."""
    samples = bytearray()
    for frequency, ms in notes:
        count = int(rate * ms / 1000)
        fade = max(1, int(rate * 0.008))
        for i in range(count):
            envelope = min(1.0, i / fade, (count - 1 - i) / fade) * math.exp(-2.2 * i / count)
            samples += struct.pack("<h", int(volume * envelope * 32767 * math.sin(2 * math.pi * frequency * i / rate)))
    out = BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(bytes(samples))
    return out.getvalue()


SOUNDS = {
    "lost": ((659, 90), (440, 150)),  # two falling notes
    "edge": ((880, 70),),  # one short soft tick
}


class SoundPlayer:
    """Plays the alert sounds one after another on a background thread."""

    def __init__(self):
        self.queue = SimpleQueue()
        self.sounds = {}
        self.thread = None

    def play(self, name):
        if self.thread is None:
            self.thread = Thread(target=self._run, daemon=True)
            self.thread.start()
        self.queue.put(name)

    def _run(self):
        try:
            import winsound
        except ImportError:
            return
        while True:
            name = self.queue.get()
            # A burst of requests plays only the newest sound.
            try:
                while True:
                    name = self.queue.get_nowait()
            except Empty:
                pass
            if name not in self.sounds:
                self.sounds[name] = tone(SOUNDS[name])
            try:
                winsound.PlaySound(self.sounds[name], winsound.SND_MEMORY | winsound.SND_NODEFAULT)
            except (RuntimeError, OSError):
                pass
