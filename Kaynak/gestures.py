from collections import deque
from dataclasses import dataclass
import math

from arcs import CircleScroll


SENSITIVITY = {"slow": 0.62, "normal": 1.0, "fast": 1.45}
PINCH_BUTTONS = ("left", "right")


@dataclass(frozen=True)
class PinchHint:
    button: str
    since: float


@dataclass(frozen=True)
class Hand:
    points: tuple[tuple[float, float], ...]
    aspect: float
    world: tuple[tuple[float, float, float], ...] | None = None

    def distance(self, first, second):
        x1, y1 = self.points[first]
        x2, y2 = self.points[second]
        return math.hypot((x2 - x1) * self.aspect, y2 - y1)

    def pinch_distances_3d(self):
        if self.world is None:
            return None, None
        scale = (math.dist(self.world[0], self.world[9]) + math.dist(self.world[5], self.world[17])) / 2
        if scale < 0.02:
            return None, None
        return tuple(math.dist(self.world[4], self.world[tip]) / scale for tip in (8, 12))

    def palm_is_oblique(self):
        # Camera Z is perpendicular to the image. Use palm bones, so that
        # bending a finger, mirroring, or rotating within the image does not
        # itself qualify a hand for depth-based clicks.
        if self.world is None:
            return False
        ax, ay, az = (a - b for a, b in zip(self.world[17], self.world[5]))
        bx, by, bz = (a - b for a, b in zip(self.world[9], self.world[0]))
        nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
        area_sq = nx * nx + ny * ny + nz * nz
        return area_sq > 1e-7 and nz * nz < 0.40 * area_sq

    @property
    def palm_size(self):
        return (self.distance(0, 9) + self.distance(5, 17)) / 2

    @property
    def palm(self):
        # Finger joints follow the palm during a click. Fingertips can move a lot.
        joints = [self.points[index] for index in (0, 5, 9, 13, 17)]
        return tuple(sum(axis) / len(joints) for axis in zip(*joints))

    def finger_states(self, scale):
        return tuple(
            self.distance(mcp, tip) > 0.31 * scale
            and self.distance(0, tip) > 0.96 * self.distance(0, pip)
            for mcp, pip, tip in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))
        )

    def finger_straightness(self):
        if not self.world:
            return None
        scores = []
        for index in (5, 9, 13, 17):
            joints = self.world[index:index + 4]
            path = math.dist(joints[0], joints[1]) + math.dist(joints[1], joints[2]) + math.dist(joints[2], joints[3])
            scores.append(math.dist(joints[0], joints[3]) / path if path > 0.0001 else 0.0)
        return tuple(scores)

    @staticmethod
    def index_scroll_pose(states, scores):
        if states == (True, False, False, False):
            return scores is None or min(scores[1:]) <= 0.89
        if scores is None:
            return False
        index, middle, ring, pinky = scores
        if index >= 0.90 and index - middle >= 0.14 and max(middle, ring, pinky) <= 0.84:
            return True
        return (states[0] and index >= 0.85 and middle <= 0.87 and index - middle >= 0.095
                and min(ring, pinky) <= 0.85 and (sum(states) < 3 or max(ring, pinky) <= 0.84))

class ScrollWheel:
    def __init__(self, mouse):
        self.mouse = mouse
        self.reversed = False

    def emit(self, steps):
        self.mouse.scroll(-steps if self.reversed else steps)

    def label(self, direction):
        return "Sayfa aşağı" if (direction < 0) != self.reversed else "Sayfa yukarı"


class GestureMouse:
    LOST_TIMEOUT = 0.20
    PINCH_READY_TIME = 1.15
    TAP_TIME = 0.030
    DRAG_HOLD = 0.20
    DRAG_RELEASE = 0.055
    DRAG_LOST_TIMEOUT = 0.34
    DRAG_OPEN_GAP = 0.50
    INDEX_POSE_GRACE = 0.13
    # Closing the hand into a fist (for example before pointing to scroll)
    # brings the thumb onto the curled index finger. In a recorded session the
    # fingers outside every real pinch stayed straight (0.93-0.99) while every
    # fist click had them curled (0.29-0.62) or curling together with the thumb.
    FIST_STRAIGHTNESS = 0.70
    FIST_CURL = 0.20
    FIST_WINDOW = 0.45
    # Fingers that do not take part in each pinch: index pinch, middle pinch.
    PINCH_OTHERS = ((1, 2, 3), (0, 2, 3))
    # Straightening the index out of a fist swings its tip along an arc. In a
    # recording that arc alone produced a wheel step 0.08 s after the scroll
    # pose appeared. Ignore the tip until the finger has been straight a moment.
    UNFOLD_STRAIGHTNESS = 0.75
    UNFOLD_WINDOW = 0.30
    # Side-view contact: covered tips in the image, unreliable estimated depth.
    OVERLAP_GAP = 0.16
    OVERLAP_DEPTH = 0.72
    OVERLAP_CLOSING = 0.25
    OVERLAP_OTHER_GAP = 0.80
    OVERLAP_OTHER_DEPTH = 0.12
    COVERED_GAP = 0.25
    # A covered press already counts as released at a 2D gap of 0.38, so a
    # re-close from there must be able to start the next click. Quick side
    # clicks in a recording reopened only to 0.40-0.49 and closed by 0.32-0.33.
    COVERED_CLOSING = 0.28
    COVERED_OTHER_GAP = 0.80
    COVERED_DEPTH_TIE = 0.30
    # Fitted on eight recordings with leave-one-recording-out validation
    # (15 constants swept): 0.22 caught a missed side click and a quick pinch
    # that 0.25 dropped, and added no click anywhere else; 0.19 behaved the same.
    COVERED_SELECTIVITY = 0.22
    COVERED_PALM_CHANGE = 0.20
    COVERED_DEPTH_LEAD = 0.30
    COVERED_WIDE_OTHER = 1.00
    COVERED_DEPTH_NEAR = 0.92
    # Until its click is sent, a covered or overlapping side press needs its
    # pair closed alone. In side views the projected index gap fell to
    # 0.38-0.67 during real middle-finger presses (four recorded right clicks),
    # so only the other pair closing as well (a closing hand) is ambiguous.
    AMBIGUOUS_OTHER_GAP = 0.30
    # A pinch that starts on a fast approach but then hovers between contact
    # and release kept the pointer frozen until the fingers opened. It now has
    # this long to reach contact. Recorded clicks needed at most one uncertain
    # frame (under 0.1 s) before contact.
    NEAR_MISS_TIME = 0.20
    # While something is dragged, the pointer runs along the hand's path
    # DRAG_DELAY behind the camera's capture times instead of easing toward
    # each new frame. Frames arrive in bursts (47 ms median, 85 ms p95 after
    # capture), and easing made the pointer rush after every frame and almost
    # stop before the next: a dragged window visibly juddered 30 times a
    # second. On recorded drags this cut the judder by a third (0.49 -> 0.33)
    # and the deviation from the hand's path from 27 to 6 px, for 5 ms more lag.
    DRAG_DELAY = 0.095
    DRAG_SMOOTHING = 0.010
    # Text selection: after a click on page content, holding the pinch still
    # this long and then moving the hand presses the button where the click
    # was and selects, like holding a mouse button. Moving earlier never selects.
    # In a recording, a slow drift of a held click reached 0.33 palm sizes
    # before the fingers opened; deliberate moves went much farther.
    SELECT_HOLD = 0.50
    SELECT_STILL = 0.20  # palm travel allowed while holding, in palm sizes
    SELECT_START = 0.40  # palm travel that then starts the selection
    # Free drag presses the button as soon as a left pinch is confirmed, but
    # the pointer only starts to drag once the palm has clearly moved. In the
    # recordings the palm moved 0.04 palm sizes during a median click and at
    # most 0.21 within the first 0.35 s in 95 % of clicks, while real drags
    # covered 0.47 palm sizes within 0.25 s. The former 0.028 dead zone turned
    # 10 of 18 front clicks into 4-29 px drags, enough for Windows to drag a
    # file or select text.
    DIRECT_DRAG_START = 0.30
    # Two left taps count as a double click. Windows wants the second press
    # within 0.5 s and 2 px of the first, but pinching twice took a user
    # 0.73-1.26 s from press to press (at the same spot, within 2-13 px) in a
    # recording, so none of 12 attempts to maximize a window worked. A second
    # left tap within this time is sent as the second click of a double; the
    # mouse checks that it lands near the first and dates it accordingly.
    # The time runs from the first tap's release: a later recording had a
    # deliberate pair 1.57 s apart from press to press, 1.18 s from release.
    DOUBLE_TAP_TIME = 1.20
    DOUBLE_TAP_HOLD = 0.80  # a first press held longer is a hold, not half of a double
    # After a left tap the pointer stays on the tap's point while the palm
    # stays within PARK_RADIUS palm sizes of where the pinch opened, for as
    # long as a second tap would make a double click. Between the two pinches
    # of recorded double-click attempts the palm drifted 0.00-0.15 palm sizes,
    # enough to move the pointer up to 38 px, and Windows then saw two single
    # clicks. Moves to another target went 0.25-1.3 palm sizes and cancel the
    # double click.
    PARK_RADIUS = 0.20
    # During a drag only a clearly opened pinch ends it, after DRAG_RELEASE.
    # A hand opened wide in the image (and in depth, when known) is
    # unmistakable: in a recording a quick full opening during a window drag
    # lasted two frames (67 ms) and the drag went on for another 14 s.
    WIDE_OPEN_GAP = 0.80
    WIDE_OPEN_DEPTH = 0.70
    # Copy and paste poses, from a user's photos: the thumb tip touches the
    # tip of the bent ring finger (copy) or little finger (paste) while the
    # other three fingers stay straight. On the photos the thumb tip was
    # 0.06-0.12 palm sizes from that tip in the image and 0.09-0.21 in depth.
    # In a recorded test the user touched the tip briefly, like a pinch click
    # (0.13-0.33 s, 5-11 frames), often with the finger only half bent (its
    # tip 1.3-1.7 palm sizes from the wrist, at its knuckle only) and with
    # the depth estimate at 0.44-0.64. The former rule (folded finger, depth
    # 0.40, held 0.4 s) sent 7 shortcuts, two of them after 3-4 s of
    # retrying, and six touches of another paste sent nothing. Without the
    # fold and with depth 0.65 no pose lasted longer than 0.07 s in 25,700
    # frames of other recorded use, and that was a pinch with all fingertips
    # together (index and middle tips at the thumb as well).
    SHORTCUT_POSES = (("copy", 16, 2), ("paste", 20, 3))  # name, posed tip, finger
    POSE_CONTACT_2D = 0.35
    POSE_CONTACT_3D = 0.65
    POSE_STRAIGHT = 0.85
    POSE_OPEN_GAP = 0.45  # thumb to the index and middle tips: no pinch
    POSE_HOLD = 0.12  # a touch this long, still, sends the shortcut
    POSE_STILL = 0.25  # palm travel allowed meanwhile, in palm sizes
    # After a shortcut the same pose sends again only once the thumb has
    # clearly left that tip (in the recording it went 0.83-1.8 palm sizes
    # away between deliberate touches, at most 0.57 while it hovered) and the
    # pose has been gone for POSE_RELEASE.
    POSE_REARM_GAP = 0.60
    POSE_RELEASE = 0.25
    POSE_FLICKER = 0.10  # a pose missing for less than this keeps its hold
    POSE_MODES = {"copy": ("Kopyala…", "Kopyalandı"), "paste": ("Yapıştır…", "Yapıştırıldı")}

    def __init__(self, mouse, sensitivity, side_pinches=True, shortcuts=True):
        self.mouse = mouse
        self.side_pinches = side_pinches
        self.shortcuts = shortcuts
        # Reading mode: the pointer and scrolling work, but no pinch starts a
        # click, a drag or a copy/paste (see update's clicks_enabled).
        self.reading = False
        self.gain = SENSITIVITY[sensitivity]
        self.thresholds = {}
        self.wheel = ScrollWheel(mouse)
        self.circle = CircleScroll()
        self.approach = deque(maxlen=120)
        self.shapes = deque(maxlen=40)
        self.sizes = deque(maxlen=40)
        self.trail = deque(maxlen=24)
        self.dragging = False
        self.reset()

    def reset(self):
        if self.dragging:
            self.mouse.left_up()
            self.dragging = False
        self.mode = "El bekleniyor"
        self.last_hand = None
        self.last_palm = None
        self.pinch = None
        self.depth_press = False
        self.overlap_press = False
        self.covered_press = False
        self.pinch_since = self.contact_at = 0.0
        self.near_miss = False
        self.last_tap_at = self.last_tap_up = None
        self.tap_registered = self.double_wait = False
        self.park_palm = None
        self.pose_name = self.pose_fired = None
        self.pose_since = self.pose_seen = 0.0
        self.pose_palm = None
        self.pose_cleared = False
        self.pinch_frames = 0
        self.clicked = False
        self.drag_target = None
        self.direct_press = False
        self.direct_motion = False
        self.pinch_firm = False
        self.holding = False
        self.pending_intent = None
        self.pinch_ready_at = [None, None]
        self.approach.clear()
        self.weak_hint = None
        self.anchor = None
        self.flat_hand_at = None
        self.index_pose_at = None
        self.scroll_guard_until = 0.0
        self.circle_after = 0.0
        self.scroll_owner = None
        self.exit_palm = None
        self.release_since = None
        self.pinch_interrupted = False
        self.clicked_at = None
        self.select_blocked = False
        self.shapes.clear()
        self.sizes.clear()
        self.trail.clear()
        self.circle.reset()

    def forming_fist(self, index, now):
        """Whether the hand is (becoming) a fist rather than pinching one finger."""
        others = self.PINCH_OTHERS[index]
        recent = [(states, scores) for when, states, scores in self.shapes if now - when <= self.FIST_WINDOW]
        if not recent:
            return False
        states, scores = recent[-1]
        if scores is not None:
            current = sum(scores[k] for k in others) / len(others)
            if current < self.FIST_STRAIGHTNESS:
                return True
            earlier = [sum(old[k] for k in others) / len(others) for _, old in recent if old is not None]
            if max(earlier) - current >= self.FIST_CURL:
                return True
        # Without 3D joints, use the projected finger states.
        was_open = max(sum(old[k] for k in others) for old, _ in recent)
        return was_open >= 2 and not any(states[k] for k in others)

    def _covering_press(self, index, gaps, spatial, now):
        """One pair closed alone while the palm kept its size in the image.

        Turning the whole hand sideways also slides the thumb over a fingertip,
        but it shrinks the projected palm (by 37-40 % in a model) and moves the
        other pair as well. Real side presses changed the palm by 3-8 %.
        """
        other = 1 - index
        recent = [(old[index], old[other]) for when, old, _ in self.approach if now - when <= 0.4]
        sizes = [size for when, size in self.sizes if now - when <= 0.4]
        if not recent or not sizes:
            return False
        peak, peak_other = max(recent)
        selective = (peak - gaps[index]) - abs(peak_other - gaps[other]) >= self.COVERED_SELECTIVITY
        if not selective and spatial[index] is not None and spatial[other] is not None:
            # Quick repeated side clicks reopen only part way (to ~0.45), and
            # the thumb's path also narrows the other projected gap by ~0.2.
            # When the 3D estimate clearly favors this pair and the other pair
            # stays wide open (now and at the peak, which rules out a frame
            # where the tracker swapped the pairs), the closing is selective.
            selective = (spatial[other] - spatial[index] >= self.COVERED_DEPTH_LEAD
                         and min(gaps[other], peak_other) >= self.COVERED_WIDE_OTHER
                         and peak - gaps[index] >= self.COVERED_CLOSING)
        steady = max(sizes) / min(sizes) - 1 <= self.COVERED_PALM_CHANGE
        return selective and steady

    def index_unfolding(self, now):
        """Whether the index finger was curled within the last moment."""
        return any(scores is not None and scores[0] < self.UNFOLD_STRAIGHTNESS
                   for when, _, scores in self.shapes if now - when <= self.UNFOLD_WINDOW)

    def set_sensitivity(self, sensitivity):
        self.gain = SENSITIVITY[sensitivity]

    def reverse_scroll(self):
        self.wheel.reversed = not self.wheel.reversed
        self.circle.reset()

    def target_changed(self):
        self.index_pose_at = None
        self.exit_palm = None
        self.circle.reset()
        self.weak_hint = self.pending_intent = None
        self.approach.clear()
        self.pinch_ready_at = [None, None]
        if not self.dragging and not self.clicked:
            self.pinch = None
            self.holding = False

    def missing(self, now):
        # Debounce reopening from consecutive observations, also when the
        # projected fingertips disappear between two apparent open samples.
        self.release_since = None
        timeout = self.DRAG_LOST_TIMEOUT if self.dragging or self.scroll_owner else self.LOST_TIMEOUT
        if self.last_hand is not None and now - self.last_hand >= timeout:
            self.reset()
        elif self.dragging:
            self.target = self.position
            # The dragged window waits where it is until the hand returns.
            self.trail.clear()
            self.trail.append((now - self.DRAG_DELAY, self.position))
            self.mode = "Sürükle · El bekleniyor"
            return
        elif self.pinch and not self.clicked:
            self.pinch_interrupted = True
        if self.index_pose_at is not None and now - self.index_pose_at > self.INDEX_POSE_GRACE:
            self.index_pose_at = None
            self.circle.reset()
        self.pinch_ready_at = [None, None]
        self.approach.clear()
        self.weak_hint = self.pending_intent = None
        self.exit_palm = None
        self.anchor = None
        self.mode = "El bekleniyor"

    def _move(self, point, now):
        if self.anchor is None:
            self.anchor = self.filtered = self.raw_point = point
            self.sampled_at = self.rendered_at = now
            self.motion_speed = 0.0
            self.position = self.target = self.mouse.position()
            self.trail.clear()
            self.trail.append((now, self.target))
            return
        elapsed = max(0.001, min(0.08, now - self.sampled_at))
        speed = math.dist(self.raw_point, point) / elapsed
        self.motion_speed += (1 - math.exp(-15 * elapsed)) * (speed - self.motion_speed)
        # Filter gently at rest and follow faster deliberate motion more closely.
        rate = 8 + min(27, 26 * self.motion_speed)
        weight = 1 - math.exp(-rate * elapsed)
        self.filtered = tuple(
            current + (target - current) * weight
            for current, target in zip(self.filtered, point)
        )
        self.raw_point = point
        self.sampled_at = now
        delta = tuple(new - old for new, old in zip(self.filtered, self.anchor))
        if math.hypot(*delta) >= 0.0015:
            gain = self.gain * (0.93 + min(2.25, self.motion_speed * 2.0))
            self.target = tuple(max(0.0, min(1.0, position + movement * gain))
                                for position, movement in zip(self.target, delta))
            self.anchor = self.filtered
        self.trail.append((now, self.target))
        self.advance_pointer(now)

    def _trail_point(self, now):
        """Where the pointer target was DRAG_DELAY ago, between the frames around then."""
        when = now - self.DRAG_DELAY
        previous = None
        for sample_time, point in self.trail:
            if sample_time >= when:
                if previous is None:
                    return point
                start_time, start = previous
                share = (when - start_time) / (sample_time - start_time) if sample_time > start_time else 1.0
                return tuple(a + (b - a) * share for a, b in zip(start, point))
            previous = sample_time, point
        # The next frame is late: wait at the newest known point.
        return self.trail[-1][1] if self.trail else self.target

    def advance_pointer(self, now):
        if self.anchor is None or now <= self.rendered_at:
            return
        elapsed = min(0.06, now - self.rendered_at)
        self.rendered_at = now
        # Windows moves a window dragged with a real button press itself, so
        # it shows the same judder as before unless the pointer runs smoothly.
        buffered_drag = self.dragging and (not self.direct_press or self.direct_motion)
        goal = self._trail_point(now) if buffered_drag else self.target
        if math.dist(goal, self.position) < 0.00025:
            return
        actual = self.mouse.position()
        if math.dist(actual, self.position) > 0.004:
            self.position = self.target = actual
            self.anchor = self.filtered if self.dragging else None
            self.trail.clear()
            self.trail.append((now - self.DRAG_DELAY, actual))
            self.circle.reset()
            return
        if buffered_drag:
            weight = 1 - math.exp(-elapsed / self.DRAG_SMOOTHING)
        else:
            weight = 1 - math.exp(-(26 + min(26, 24 * self.motion_speed)) * elapsed)
        self.position = tuple(current + (target - current) * weight
                              for current, target in zip(self.position, goal))
        self.mouse.move(*self.position)

    @staticmethod
    def _pinch_open(gap, distance_3d):
        return gap >= 0.49 or (gap >= 0.33 and distance_3d is not None and distance_3d >= 0.67)

    @staticmethod
    def _pinch_contact(gap, depth):
        if depth is None:
            return gap <= 0.36
        return (gap <= 0.40 and depth <= 0.57) or (gap <= 0.46 and depth <= 0.33)

    def _update_pinch(self, gap, depth, palm, scale, now):
        elapsed = now - self.pinch_since
        left = self.pinch == "left"
        rebound = gap - self.pinch_min
        depth_opening = depth is not None and self.min_depth is not None and depth - self.min_depth >= 0.12
        open_pinch = (gap >= self.release_gap or
                      (gap >= 0.34 and rebound >= 0.12 and depth_opening) or
                      (depth is None and gap >= 0.38 and rebound >= 0.17) or
                      (rebound >= 0.045 and self._pinch_open(gap, depth)) or
                      (rebound >= 0.035 and depth is not None and depth >= 0.68))
        if self.dragging and not self.depth_press and (not self.direct_press or self.direct_motion):
            # While a window moves, the hold loosens (gap up to ~0.45) and the
            # depth estimate jumps. In a recording that dropped 6 of 9 window
            # drags, each regrabbed 0.24-0.37 s later. Only a pinch that is
            # clearly open in the image ends a drag. A relaxed or calibrated
            # grip can itself be above 0.50, so also require actual reopening
            # relative to the tightest observed contact, not the entry frame.
            open_pinch = gap >= max(self.DRAG_OPEN_GAP, self.pinch_min + 0.10)
        self.pinch_min = min(self.pinch_min, gap)
        if depth is not None:
            self.min_depth = min(depth, self.min_depth) if self.min_depth is not None else depth
        depth_limit = max(0.68, self.thresholds.get(self.pinch, (0, 0))[1],
                          self.OVERLAP_DEPTH if self.overlap_press else 0)
        contact = (self._pinch_contact(gap, depth) or
                   gap <= self.contact_gap + 0.035 and (depth is None or depth <= depth_limit))
        wide_release = not self.depth_press and gap >= 0.58 and depth_opening and depth >= 0.60
        if (self.direct_press or self.double_wait or (self.dragging and self.clicked)) and open_pinch:
            # Keep Windows at the last visible position during release.
            # Catching up to the smoothing target can extend a selection.
            self.anchor = None
        steady_drag = self.dragging and (not self.direct_press or self.direct_motion)
        if steady_drag or ((self.clicked or self.direct_press or self.double_wait) and not wide_release):
            # Reopening in both views can rearm a second tap. A projected
            # distance spike alone should not duplicate an already sent click.
            if open_pinch:
                if self.release_since is None:
                    self.release_since = now
                wide = gap >= self.WIDE_OPEN_GAP and (depth is None or depth >= self.WIDE_OPEN_DEPTH)
                quick = wide or (not steady_drag and depth_opening and rebound >= 0.12)
                delay = 0.020 if quick else self.DRAG_RELEASE
                open_pinch = now - self.release_since >= delay
                if (self.direct_press or self.double_wait) and not open_pinch:
                    return
            else:
                self.release_since = None
        if open_pinch:
            tap = self.pinch_frames >= 2 and elapsed >= self.TAP_TIME
            if self.pinch_firm and elapsed >= 0.016:
                tap = True
            if self.double_wait:
                # The second tap of a double click: both clicks reach Windows now.
                self.double_wait = False
                self.last_tap_at = None
                self.mouse.click("left", double=True)
                self.mode = "Çift tık"
            elif self.dragging:
                self.mouse.left_up()
                self.dragging = False
                self.mode = "Sol tık" if self.direct_press and not self.direct_motion else "Sürükleme bitti"
            elif not self.holding and not self.clicked and tap:
                # A tap on a window title or scroll bar clicks on release.
                self._click(self.pinch, now)
                self.mode = "Sol tık" if self.pinch == "left" else "Sağ tık"
            else:
                self.mode = "Avuçla yönlendir"
            self._tap_released(palm, now)
            self.pinch = None
            self.clicked = False
            self.direct_press = False
            self.circle.reset()
            self.index_pose_at = None
            self.circle_after = now + 0.14
            self.approach.clear()
            self.weak_hint = None
            self.holding = False
            self.anchor = None
            return

        if contact:
            self.contact_at = now
        elif self.drag_target is None and not self.clicked and now - self.contact_at > self.NEAR_MISS_TIME:
            # A near miss can sit between contact and release indefinitely.
            # Drop that pending click and let the hand steer again. The same
            # pair has to reopen before it can start another click.
            self.pinch = None
            self.near_miss = True
            self.approach.clear()
            self.mode = "Avuçla yönlendir"
            return
        self.pinch_frames += int(contact)
        if contact and not self.clicked and self.pinch_frames >= 2 and elapsed >= 0.020:
            if self.drag_target is None:
                direct = getattr(self.mouse, "direct_press_available", None)
                if left and direct and direct():
                    self.drag_target = self.holding = True
                    if self._double_pending(now):
                        # The second tap of a double click waits for its
                        # release. Moving or holding on presses the button
                        # normally instead, so a click followed by a drag at
                        # the same spot drags rather than double-clicking.
                        self.double_wait = True
                        self._move(self.press_palm, self.pinch_since)
                    else:
                        self._tap_completes_double(now)
                        self.direct_press = self.dragging = self.mouse.left_down()
                        if self.direct_press:
                            self._move(self.press_palm, self.pinch_since)
                else:
                    # The second tap of a double clicks at once, also on a
                    # window title, which Windows then maximizes or restores.
                    self.drag_target = (left and not self._double_pending(now) and self.mouse.can_drag())
            if not self.drag_target:
                self._click(self.pinch, now)
                self.clicked = True
                self.clicked_at = now
        if self.clicked:
            if not (left and self._select(palm, scale, now)):
                self.mode = "Sol tık" if left else "Sağ tık"
            return

        dx, dy = palm[0] - self.press_palm[0], palm[1] - self.press_palm[1]
        travel = math.hypot(dx * self.hand_aspect, dy)
        if self.double_wait:
            if travel < self.DIRECT_DRAG_START * scale and elapsed <= self.DOUBLE_TAP_HOLD:
                self.mode = "Çift tık hazır"
                return
            # Not a double click after all: press where the pinch began.
            self.double_wait = False
            self.last_tap_at = None
            self.direct_press = self.dragging = self.mouse.left_down()
        if self.direct_press:
            if not self.direct_motion and travel >= self.DIRECT_DRAG_START * scale:
                # The dead zone is not caught up (with pointer acceleration
                # that would jump ~400 px): a selection or a dragged file
                # starts exactly where the button went down and follows the
                # hand from here on.
                self.direct_motion = True
                self.anchor = None
                self.last_tap_at = None  # a drag is not the first half of a double click
            if self.direct_motion:
                self._move(palm, now)
            self.mode = "Sürükle" if self.direct_motion else "Sol tuş basılı"
            return
        if not self.holding and (not left or not self.drag_target or elapsed < self.DRAG_HOLD
                                 or self.pinch_frames < 2 or travel < 0.27 * scale):
            self.mode = "Sol tık hazır" if left else "Sağ tık hazır"
            return
        if not self.holding:
            self.holding = True
            self.anchor = None
            self.last_tap_at = None
            self.dragging = self.mouse.left_down()
            if self.dragging:
                self._move(self.press_palm, now - 0.035)
        self.mode = "Sürükle" if self.dragging else "Taşımak için pencere başlığını tut"
        if self.dragging:
            self._move(palm, now)

    def _double_window(self):
        # Never shorter than twice the double-click time set in Windows.
        return max(self.DOUBLE_TAP_TIME, 2 * getattr(self.mouse, "double_click_time", 0.5))

    def _double_pending(self, now):
        """Whether a left tap now would be the second click of a double click."""
        if self.last_tap_at is None:
            return False
        since = self.last_tap_at if self.last_tap_up is None else self.last_tap_up
        return now - since <= self._double_window()

    def _tap_completes_double(self, now):
        """Record a left tap and tell whether it completes a double click.

        A third tap starts a new pair.
        """
        double = self._double_pending(now)
        self.last_tap_at = None if double else now
        self.last_tap_up = None
        self.tap_registered = not double
        return double

    def _tap_released(self, palm, now):
        """The pinch of a first left tap opened: the double-click time starts, the pointer parks."""
        if not self.tap_registered:
            return
        self.tap_registered = False
        if self.last_tap_at is None or now - self.last_tap_at > self.DOUBLE_TAP_HOLD:
            self.last_tap_at = None  # it dragged, or it was held like a button
            return
        self.last_tap_up = now
        self.park_palm = palm

    def _parked(self, palm, scale, now):
        """Keep the pointer on a left tap's point while a second tap would make a double click."""
        if self.park_palm is None:
            return False
        if self._double_pending(now):
            travel = math.hypot((palm[0] - self.park_palm[0]) * self.hand_aspect, palm[1] - self.park_palm[1])
            if travel < self.PARK_RADIUS * scale:
                self.anchor = None
                return True
            self.last_tap_at = None  # the hand moved on: the next tap is a new click
        self.park_palm = None
        return False

    def _click(self, button, now):
        if button != "left":
            self.last_tap_at = None
            self.mouse.click(button)
        elif self._tap_completes_double(now):
            self.mouse.click(button, double=True)
        else:
            self.mouse.click(button)

    def _select(self, palm, scale, now):
        """Hold a clicked left pinch still, then move: select from the click point.

        Returns whether the selection gesture owns this frame.
        """
        if self.dragging:
            self.mode = "Seçiliyor · Bırakınca biter"
            self._move(palm, now)
            return True
        if self.select_blocked or self.clicked_at is None:
            return False
        travel = math.hypot((palm[0] - self.press_palm[0]) * self.hand_aspect, palm[1] - self.press_palm[1])
        # The button press must not complete a double click with the click.
        hold = max(self.SELECT_HOLD, getattr(self.mouse, "double_click_time", 0.0) + 0.05)
        if now - self.clicked_at < hold:
            if travel > self.SELECT_STILL * scale:
                self.select_blocked = True  # the hand moved during the click
            return False
        if travel < self.SELECT_START * scale:
            self.mode = "Seçmek için elini taşı"
            return True
        press = getattr(self.mouse, "press", None)
        self.holding = True
        self.anchor = None
        self.last_tap_at = None
        self.dragging = bool(press and press())
        if not self.dragging:
            self.select_blocked = True
            return False
        self._move(self.press_palm, now - 0.035)
        self._move(palm, now)
        self.mode = "Seçiliyor · Bırakınca biter"
        return True

    def confirm_intent(self, hint, now):
        if hint is None or self.pending_intent != hint or self.pinch or self.scroll_owner:
            return False
        if not isinstance(hint, PinchHint) or self.weak_hint != hint:
            return False
        self._start_pinch(hint.button, now, False, *self.weak_press)
        self.pinch_since = hint.since
        self.pinch_frames = self.weak_frames
        return True

    def update(self, hand, now, scroll_enabled=True, assist_enabled=True, clicks_enabled=True):
        """Read one hand frame.

        clicks_enabled=False lets no new pinch start (reading mode away from
        ElMouse's own windows); a pinch that already started still finishes.
        """
        self.pending_intent = None
        scale = hand.palm_size
        spatial = hand.pinch_distances_3d()
        if scale < 0.038 or (self.pinch and self.depth_press and spatial[0] is None):
            self.missing(now)
            return
        timeout = self.DRAG_LOST_TIMEOUT if self.dragging or self.scroll_owner else self.LOST_TIMEOUT
        if self.last_hand is not None and (now - self.last_hand >= timeout or
                math.dist(self.last_palm, hand.palm) > 1.55 * scale):
            self.reset()
        lost_for = now - self.last_hand if self.last_hand is not None else 0.0
        self.last_hand = now
        self.last_palm = hand.palm
        self.hand_aspect = hand.aspect
        states = hand.finger_states(scale)
        fingers = sum(states)
        gaps = tuple(hand.distance(4, tip) / scale for tip in (8, 12))
        opened = tuple(self._pinch_open(gap, depth) for gap, depth in zip(gaps, spatial))
        scores = hand.finger_straightness()
        self.shapes.append((now, states, scores))
        self.sizes.append((now, scale))
        index_scroll = hand.index_scroll_pose(states, scores)
        if self.scroll_owner:
            self._locked_scroll(hand, states, scores, gaps, scale, now, scroll_enabled)
            return

        # Sample the trajectory before considering a pinch. While the finger is
        # drawing, its tip can briefly overlap the projected thumb in either view.
        pointing = (index_scroll and states == (True, False, False, False)
                    and (scores is None or scores[0] >= 0.87))
        may_trace = self.pinch is None or (not self.clicked and
                    (pointing or (self.pinch == "right" and opened[0])))
        unfolding = self.index_unfolding(now)
        if unfolding:
            self.circle.reset()
        tracing = (scroll_enabled and index_scroll and not self.holding and may_trace
                   and now >= self.circle_after and not unfolding)
        if tracing:
            direction = self.circle.update(hand.points[8], hand.aspect, scale, now)
            if direction or (pointing and self.circle.moving(scale)):
                self.scroll_owner = "circle"
                self.pinch = self.weak_hint = self.anchor = self.last_tap_at = None
                self.approach.clear()
                self.index_pose_at = now
                self._circle_step(direction)
                return
        if self.pinch:
            button = PINCH_BUTTONS.index(self.pinch)
            gap = spatial[button] if self.depth_press else gaps[button]
            lost_contact = self.pinch_interrupted and (lost_for > 0.125 or gap >= self.release_gap)
            # As the other fingers curl into the scroll pose, one frame can
            # resemble a pinch. Do not use a pointing frame as its confirmation.
            entering_scroll = (pointing and scores is not None and self.pinch_frames == 1
                               and not self.clicked and gap < self.release_gap)
            ambiguous = (self.depth_press and self.drag_target is None and not self.clicked and
                         (spatial[1 - button] - spatial[button] < 0.16 or gaps[button] > 0.80))
            if (self.covered_press or self.overlap_press) and self.drag_target is None and not self.clicked:
                other = 1 - button
                ambiguous = (gaps[other] <= max(self.AMBIGUOUS_OTHER_GAP, gaps[button] + 0.10)
                             or spatial[button] is None or spatial[other] is None
                             or spatial[other] + self.COVERED_DEPTH_TIE < spatial[button])
            # The other fingers curled during the press: the hand is closing.
            fist = not self.clicked and not self.holding and self.forming_fist(button, now)
            if lost_contact or entering_scroll or ambiguous or fist:
                self.pinch = None
                self.holding = False
            else:
                # A covered press ignores the uninformative depth estimate.
                depth = None if self.covered_press else spatial[button]
                self._update_pinch(gap, depth, hand.palm, scale, now)
            self.pinch_interrupted = False
            if self.pinch is None:
                self.pinch_ready_at = [now if separated and fingers else None for separated in opened]
                if not lost_contact and not entering_scroll and not ambiguous and not fist and not self.near_miss:
                    self.pinch_ready_at[button] = now
                self.approach.append((now, gaps, spatial))
            return

        # A copy or paste pose owns the frame: the pointer stays still and no
        # click can start while the thumb rests on the ring or little finger.
        if self._hold_shortcut(hand, self._shortcut_pose(hand, states, scores, gaps, scale), scale, now):
            self.approach.append((now, gaps, spatial))
            return

        if fingers == 4 and hand.distance(8, 20) <= 1.25 * scale:
            self.flat_hand_at = now
        flat_hand = self.flat_hand_at is not None and now - self.flat_hand_at < 0.11
        straight_palm = flat_hand and scores is not None and min(scores) > 0.94
        # A straight index and three folded fingers reserve the scroll pose even
        # before the trajectory contains enough points to identify a direction.
        drawing = (pointing and scores is not None) or (tracing and self.circle.bending(scale))
        if drawing and self.circle.moving(scale):
            self.scroll_guard_until = now + self.INDEX_POSE_GRACE
        drawing = drawing or (now < self.scroll_guard_until and fingers < 3)
        side_view = self.side_pinches and spatial[0] is not None and hand.palm_is_oblique()
        if clicks_enabled and self._try_pinch(gaps, spatial, opened, fingers, flat_hand, straight_palm,
                                              index_scroll, hand.palm, now, assist_enabled, drawing, side_view):
            return

        if index_scroll:
            self.index_pose_at = now
            self.anchor = None
            if not scroll_enabled:
                self.circle.reset()
            self.mode = "Kaydırma hazır · Yay çiz" if scroll_enabled else "Avucunu aç · İmleç"
            return
        if self.index_pose_at is not None:
            open_palm = fingers >= 3 and (scores is None or sum(score >= 0.86 for score in scores) >= 3)
            if not open_palm and now - self.index_pose_at <= self.INDEX_POSE_GRACE:
                self.mode = "Kaydırma hazır · Yay çiz"
                return
            self.index_pose_at = None
            self.circle.reset()

        if fingers >= 2:
            self.mode = "Avuçla yönlendir"
            if not self._parked(hand.palm, scale, now):
                self._move(hand.palm, now)
        else:
            self.mode = "Elini aç"
            self.anchor = None

    def _shortcut_pose(self, hand, states, scores, gaps, scale):
        """The copy or paste pose of this frame, or None.

        A paste lands wherever the keyboard focus is, so the thumb has to
        touch that fingertip in the image and roughly in depth, be nearer to it
        than to the neighbouring tip and away from the index and middle tips,
        and the other three fingers have to be extended and straight.
        """
        if self.reading or not self.shortcuts or scores is None or getattr(hand, "world", None) is None:
            return None
        if min(gaps) < self.POSE_OPEN_GAP:
            return None
        world = hand.world
        scale_3d = (math.dist(world[0], world[9]) + math.dist(world[5], world[17])) / 2
        if scale_3d < 0.02:
            return None
        for name, tip, finger in self.SHORTCUT_POSES:
            others = [k for k in range(4) if k != finger]
            if not all(states[k] for k in others) or min(scores[k] for k in others) < self.POSE_STRAIGHT:
                continue
            near, neighbour = hand.distance(4, tip), hand.distance(4, 20 if tip == 16 else 16)
            if near > self.POSE_CONTACT_2D * scale or near >= neighbour:
                continue
            if math.dist(world[4], world[tip]) <= self.POSE_CONTACT_3D * scale_3d:
                return name
        return None

    def _hold_shortcut(self, hand, pose, scale, now):
        """Send a copy/paste shortcut once its pose has been touched still for POSE_HOLD.

        Returns whether the pose owns this frame.
        """
        if self.pose_fired is not None:
            tip = dict((name, tip) for name, tip, _ in self.SHORTCUT_POSES)[self.pose_fired]
            if hand.distance(4, tip) >= self.POSE_REARM_GAP * scale:
                self.pose_cleared = True
        if pose is None:
            if self.pose_name is not None and now - self.pose_seen > self.POSE_FLICKER:
                self.pose_name = None
            if self.pose_fired is not None and self.pose_cleared and now - self.pose_seen >= self.POSE_RELEASE:
                self.pose_fired = None  # released: the same pose may fire again
            return False
        palm = hand.palm
        if pose != self.pose_name:
            self.pose_name, self.pose_since, self.pose_palm = pose, now, palm
        self.pose_seen = now
        self.anchor = None  # the pointer waits while the pose is held
        self.weak_hint = None
        self.last_tap_at = None
        travel = math.hypot((palm[0] - self.pose_palm[0]) * self.hand_aspect, palm[1] - self.pose_palm[1])
        if travel > self.POSE_STILL * scale:
            self.pose_since, self.pose_palm = now, palm  # moving: the hold starts over
        holding, done = self.POSE_MODES[pose]
        if self.pose_fired == pose:
            self.mode = done
        elif now - self.pose_since >= self.POSE_HOLD:
            send = getattr(self.mouse, "shortcut", None)
            if send is not None:
                send(pose)
            self.pose_fired = pose
            self.pose_cleared = False
            self.mode = done
        else:
            self.mode = holding
        return True

    def _circle_step(self, direction):
        if direction:
            self.wheel.emit(direction)
        self.mode = self.wheel.label(direction) if direction else "Yayla kaydır · Avucunu açarak çık"

    def _locked_scroll(self, hand, states, scores, gaps, scale, now, enabled):
        self.anchor = None
        open_palm = (states[0] and states[1] and sum(states) >= 3 and min(gaps) >= 0.47 and
                     (scores is None or sum(s >= 0.87 for s in scores) >= 3))
        if open_palm:
            if self.exit_palm is None:
                self.exit_palm = hand.palm, now
            point, since = self.exit_palm
            if now - since >= (0.035 if sum(states) == 4 else 0.09):
                self.scroll_owner = self.exit_palm = self.index_pose_at = None
                self.circle.reset()
                self.approach.clear()
                self.pinch_ready_at = [now, now]
                self.approach.append((now, gaps, hand.pinch_distances_3d()))
                self.mode = "Avuçla yönlendir"
                self._move(point, since)
                self._move(hand.palm, now)
            return
        self.exit_palm = None
        if not enabled:
            self.circle.reset()
            self.mode = "Kaydırma · Avucunu açarak çık"
        else:
            # Keep the same gesture when foreshortening changes the other fingers.
            two_extended = (states == (True, True, False, False)
                            and (scores is None or min(scores[:2]) >= 0.86))
            if not two_extended and (states[0] or (scores is not None and scores[0] >= 0.78)):
                self.index_pose_at = now
                self._circle_step(self.circle.update(hand.points[8], hand.aspect, scale, now))
            else:
                self.mode = "Yayla kaydır · Avucunu açarak çık"

    def _depth_pinch(self, gaps, spatial, now):
        # A sideways thumb can move toward the camera while its projection
        # barely changes. Require a previously open pair and selective closure
        # in metric space, plus plausible proximity in the image.
        index = 0 if spatial[0] < spatial[1] else 1
        other = 1 - index
        depth = spatial[index]
        contact_limit = min(0.44, self.thresholds.get(PINCH_BUTTONS[index], (0, 0.44))[1])
        if depth > contact_limit or spatial[other] - depth < 0.20 or gaps[index] > 0.75:
            return None
        for when, _, previous in reversed(self.approach):
            if now - when > 0.60:
                break
            if previous[index] is None or previous[other] is None:
                continue
            closing = previous[index] - depth
            if (previous[index] >= 0.65 and closing >= 0.23 and
                    closing - (previous[other] - spatial[other]) >= 0.13):
                return index
        return None

    def _try_pinch(self, gaps, spatial, opened, fingers, flat_hand, straight_palm, index_scroll,
                   palm, now, assist_enabled, drawing, side_view):
        while self.approach and now - self.approach[0][0] > self.PINCH_READY_TIME:
            self.approach.popleft()
        if side_view and not index_scroll and not drawing:
            index = self._depth_pinch(gaps, spatial, now)
            if index is not None and not self.forming_fist(index, now):
                self.approach.append((now, gaps, spatial))
                self.weak_hint = None
                self._start_pinch(PINCH_BUTTONS[index], now, False, spatial[index], palm, depth_press=True)
                return True
        candidates = []
        weak = []
        for index, (gap, depth) in enumerate(zip(gaps, spatial)):
            ready = self.pinch_ready_at[index]
            peak = max((entry[1][index] for entry in self.approach), default=gap)
            peak_depth = max((entry[2][index] for entry in self.approach
                              if entry[2][index] is not None), default=0)
            closing = peak - gap
            depth_closing = peak_depth - depth if depth is not None else 0
            if opened[index] and fingers:
                self.pinch_ready_at[index] = now
            elif fingers and gap >= 0.39 and any(
                    0.055 <= now - t <= 0.17 and abs(old[index] - gap) < 0.035
                    for t, old, _ in self.approach):
                self.pinch_ready_at[index] = now
            if ready is None or now - ready > self.PINCH_READY_TIME or closing < 0.07:
                continue
            firm = gap <= 0.28 and depth is not None and depth <= 0.38
            if drawing or self.forming_fist(index, now):
                continue
            other = 1 - index
            # Use concurrent motion of both pairs to reject a rolling flat hand.
            personal = PINCH_BUTTONS[index] in self.thresholds
            margin = 0.09 if personal else 0.13
            isolated = (not index_scroll and depth is not None and spatial[other] is not None
                        and gaps[other] - gap >= margin and spatial[other] - depth >= margin
                        and any(old_depth[index] is not None and old_depth[index] - depth >= (0.13 if personal else 0.17)
                                and old[index] - gap >= (0.16 if personal else 0.20)
                                and (old[index] - gap) - (old[other] - gaps[other]) >= margin
                                for t, old, old_depth in self.approach if now - t <= 0.60))
            limit_gap, limit_depth = self.thresholds.get(PINCH_BUTTONS[index], (0.555, 0.59))
            # At some angles the estimated depth cannot tell the two pairs apart
            # at all (both about 1.0) while the image shows one pair covered and
            # the other wide open. Then the image decides, as without 3D joints.
            # A rolling flat hand narrows both pairs, so it never qualifies.
            # The depth may also favor this pair, if it puts it reasonably
            # near: in a recorded side view it read 0.77-0.88 for this pair
            # against 1.17-1.29 for the other during 14 real left clicks, and
            # requiring a tie (or the 0.72 of an overlap) missed every one of
            # them. A thumb passing in front of the index on its way to the
            # middle finger read 1.02 against 1.38 and must not click.
            covered = (self.side_pinches and gap <= self.COVERED_GAP and closing >= self.COVERED_CLOSING
                       and gaps[other] >= self.COVERED_OTHER_GAP and depth is not None
                       and spatial[other] is not None and depth - spatial[other] <= self.COVERED_DEPTH_TIE
                       and (spatial[other] - depth <= self.COVERED_DEPTH_TIE or depth <= self.COVERED_DEPTH_NEAR)
                       and self._covering_press(index, gaps, spatial, now))
            if flat_hand and not covered and not (personal and isolated) and (fingers >= 3 or not firm) and not (
                    closing >= 0.22 and depth_closing >= 0.18 and spatial[1 - index] is not None
                    and spatial[1 - index] - depth >= 0.17):
                continue
            if straight_palm:
                # A palm pitching towards the camera narrows both projected gaps.
                # A thumb moving towards one straight fingertip narrows that gap more.
                other = 1 - index
                selective = any(
                    (old[index] - gap) - (old[other] - gaps[other]) >= 0.14
                    for t, old, _ in self.approach if now - t <= 0.40
                )
                if not selective:
                    continue
            if index == 1 and index_scroll and not firm:
                # A folded middle finger often rests against the thumb when pointing.
                continue
            strong = self._pinch_contact(gap, depth)
            adaptive = (gap <= 0.52 and closing >= max(0.16, 0.28 * peak)
                        and (depth is None and gap <= 0.44 or
                             depth is not None and depth <= 0.57 and depth_closing >= 0.09))
            # Seen from the side, the estimated 3D gap of a real contact stays at
            # 0.55-0.71 although the tips cover each other in the image. Accept
            # that only with a fast approach and the other pair clearly apart.
            overlap = (self.side_pinches and gap <= self.OVERLAP_GAP and depth is not None and depth <= self.OVERLAP_DEPTH
                       and closing >= self.OVERLAP_CLOSING and gaps[other] >= self.OVERLAP_OTHER_GAP
                       and spatial[other] is not None and spatial[other] - depth >= self.OVERLAP_OTHER_DEPTH)
            distance = gap if depth is None else 0.45 * gap + 0.55 * depth
            if isolated and gap <= limit_gap and depth <= limit_depth:
                adaptive = True
            if strong or adaptive or overlap or covered:
                kind = "" if strong or adaptive else "overlap" if overlap else "covered"
                candidates.append((distance, index, firm and not flat_hand, kind))
            elif (gap <= 0.60 and depth is not None and depth <= 0.68 and closing >= 0.17
                  and depth_closing >= 0.09 and gaps[1-index] - gap >= 0.09
                  and spatial[1-index] is not None and spatial[1-index] - depth >= 0.11):
                weak.append(index)
        self.approach.append((now, gaps, spatial))
        if not candidates:
            if assist_enabled and len(weak) == 1 and not self.circle.active:
                index = weak[0]
                if self.weak_hint is None or self.weak_hint.button != PINCH_BUTTONS[index]:
                    self.weak_hint = PinchHint(PINCH_BUTTONS[index], now)
                    self.weak_frames = 0
                self.weak_frames += 1
                self.pending_intent = self.weak_hint
                self.weak_press = gaps[index], palm
                self.mode = "Sol tık adayı" if index == 0 else "Sağ tık adayı"
                self.anchor = None
                return True
            self.weak_hint = None
            return False
        self.weak_hint = None
        if len(candidates) == 2 and abs(candidates[0][0] - candidates[1][0]) < 0.055:
            return False
        _, index, firm, kind = min(candidates)
        self._start_pinch(PINCH_BUTTONS[index], now, firm, gaps[index], palm, kind=kind)
        return True

    def _start_pinch(self, button, now, firm, gap, palm, depth_press=False, kind=""):
        self.pending_intent = None
        self.pinch = button
        self.depth_press = depth_press
        self.overlap_press = kind == "overlap"
        self.covered_press = kind == "covered"
        self.pinch_since = self.contact_at = now
        self.near_miss = False
        self.tap_registered = self.double_wait = False
        self.pinch_frames = 1
        self.clicked = False
        self.drag_target = None
        self.direct_press = self.direct_motion = False
        self.pinch_firm = firm
        self.press_palm = palm
        self.pinch_min = self.contact_gap = gap
        self.min_depth = self.approach[-1][2][PINCH_BUTTONS.index(button)]
        self.release_gap = max(0.48, gap + 0.115)
        self.holding = False
        self.release_since = None
        self.pinch_interrupted = False
        self.clicked_at = None
        self.select_blocked = False
        self.anchor = None
        self.circle.reset()
        self.mode = "Sol tık hazır" if button == "left" else "Sağ tık hazır"
