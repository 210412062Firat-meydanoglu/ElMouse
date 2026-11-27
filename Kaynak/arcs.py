from collections import deque
import math


class CircleScroll:
    """Recognize successive, signed sections of a finger path in image space."""

    IDLE = 0.28

    def __init__(self):
        self.samples = deque(maxlen=80)
        self.reset()

    def reset(self):
        self.samples.clear()
        self.active = False
        self.filtered = None
        self.moved_at = self.sampled_at = 0.0
        self.last_direction = 0

    def moving(self, scale):
        return (len(self.samples) >= 3 and self.samples[-1][0] - self.samples[0][0] >= 0.055
                and math.dist(self.samples[0][1], self.samples[-1][1]) >= 0.14 * scale)

    def bending(self, scale):
        if not self.moving(scale):
            return False
        recent = [p for t, p in self.samples if self.sampled_at - t <= 0.30]
        if len(recent) < 3:
            return False
        a, m, b = recent[0], recent[len(recent) // 2], recent[-1]
        u, v = (m[0] - a[0], m[1] - a[1]), (b[0] - m[0], b[1] - m[1])
        if min(math.hypot(*u), math.hypot(*v)) < 0.05 * scale:
            return False
        return abs(math.atan2(u[0]*v[1] - u[1]*v[0], u[0]*v[0] + u[1]*v[1])) >= 0.25

    @staticmethod
    def _direction(points, spans, length, scale, previous):
        # Equal travel intervals give each part of the arc the same vote,
        # even when the hand slows down in the middle of the gesture.
        xs, ys = zip(*points)
        if math.hypot(max(xs) - min(xs), max(ys) - min(ys)) < 0.18 * scale:
            return 0
        knots = [points[0]]
        crossed = 0.0
        for a, b, span in zip(points, points[1:], spans):
            while len(knots) < 4 and crossed + span >= len(knots) * length / 4:
                weight = (len(knots) * length / 4 - crossed) / span
                knots.append(tuple(x + (y - x) * weight for x, y in zip(a, b)))
            crossed += span
        knots.append(points[-1])
        vectors = [(bx - ax, by - ay) for (ax, ay), (bx, by) in zip(knots, knots[1:])]
        if min(math.hypot(*v) for v in vectors) < 0.70 * length / 4:
            return 0
        bends = [math.atan2(ax * by - ay * bx, ax * bx + ay * by)
                 for (ax, ay), (bx, by) in zip(vectors, vectors[1:])]
        turn = sum(bends)
        sign = 1 if turn > 0 else -1
        signed = sorted(sign * angle for angle in bends)
        turn_needed = 1.40 if previous == -sign else 0.94
        if (abs(turn) < turn_needed or signed[0] < -0.16 or signed[1] < 0.12
                or signed[2] > min(1.64, 0.81 * abs(turn))):
            return 0
        # A sharp single corner can fall between knots and look rounded.
        # Reject a path that is well explained by two straight segments.
        def line_distance(p, a, b):
            dx, dy = b[0] - a[0], b[1] - a[1]
            return abs(dx * (p[1] - a[1]) - dy * (p[0] - a[0])) / max(math.hypot(dx, dy), 1e-8)

        corner = max(range(1, len(points) - 1),
                     key=lambda i: line_distance(points[i], points[0], points[-1]))
        deviation = max(max(line_distance(p, points[0], points[corner]) for p in points[:corner + 1]),
                        max(line_distance(p, points[corner], points[-1]) for p in points[corner:]))
        if len(points) >= 6:
            # A sharp corner can occur in the gap between two camera samples.
            for split in (corner, corner + 1):
                if 2 <= split <= len(points) - 2:
                    leg_error = max(
                        max(line_distance(p, points[0], points[split - 1]) for p in points[:split]),
                        max(line_distance(p, points[split], points[-1]) for p in points[split:]),
                    )
                    if leg_error < max(0.008 * scale, 0.018 * length):
                        return 0
        return sign if deviation >= 0.014 * length else 0

    def update(self, tip, aspect, scale, now):
        point = tip[0] * aspect, tip[1]
        if self.filtered is not None and (now - self.moved_at > self.IDLE
                                          or math.dist(point, self.filtered) > 0.85 * scale):
            self.reset()
        if self.filtered is None:
            self.filtered = point
        else:
            weight = 1 - math.exp(-44 * max(0.001, now - self.sampled_at))
            self.filtered = tuple(x + (y - x) * weight for x, y in zip(self.filtered, point))
        self.sampled_at = now
        while self.samples and now - self.samples[0][0] > 1.95:
            self.samples.popleft()
        if self.samples and math.dist(self.samples[-1][1], self.filtered) < 0.030 * scale:
            return 0
        self.moved_at = now
        self.samples.append((now, self.filtered))
        points = [p for _, p in self.samples]
        if len(points) < 4:
            return 0
        spans = [math.dist(a, b) for a, b in zip(points, points[1:])]
        remaining = sum(spans)
        # Try suffixes so a straight lead-in or a reversal does not poison the next arc.
        for start in range(0, len(points) - 3, 2):
            if now - self.samples[start][0] < 0.085 or remaining < 0.245 * scale:
                break
            # A line has equal travel and endpoint distance. Only resample a
            # suffix into bend angles once it has curved away from its chord.
            if remaining <= 3.4 * scale and math.dist(points[start], points[-1]) < 0.99 * remaining:
                direction = self._direction(points[start:], spans[start:], remaining, scale, self.last_direction)
                if direction:
                    self.samples.clear()
                    self.samples.append((now, self.filtered))
                    self.active = True
                    self.last_direction = direction
                    return -direction  # Positive camera Y points down.
            remaining -= spans[start] + spans[start + 1]
        return 0
