"""One wall penalty per physical encounter, independent of contact jitter."""

from math import cos, sin

from downforce.vehicle import _barriers

CLEARANCE = 0.5
RULE = "separate-by-0.50m-v1"


def clear_of_walls(track, car):
    """Test the full body against the same barrier pixels as vehicle._wall_overlap.

    A separating axis with a half-metre gap proves separation. Check both
    world axes and both body axes, including when the car is sideways.
    """
    walls = _barriers(track, car.x, car.y, 2.6 + CLEARANCE, car.road_height)
    if not walls:
        return True
    c, s = cos(car.heading), sin(car.heading)
    x, y = car.x + 0.35 * c, car.y + 0.35 * s
    reach_x = 0.25 + abs(c) * 2.05 + abs(s) * 0.88 + CLEARANCE
    reach_y = 0.25 + abs(s) * 2.05 + abs(c) * 0.88 + CLEARANCE
    pixel = 0.25 * (abs(c) + abs(s))
    for bx, by in walls:
        dx, dy = x - bx, y - by
        if abs(dx) >= reach_x or abs(dy) >= reach_y:
            continue
        if abs(c * dx + s * dy) >= 2.05 + pixel + CLEARANCE:
            continue
        if abs(c * dy - s * dx) >= 0.88 + pixel + CLEARANCE:
            continue
        # When a pair of corners is closest, the actual gap can exceed
        # either projected gap. Check the distances in both local frames.
        along, across = c * dx + s * dy, c * dy - s * dx
        if (
            abs(dx) < reach_x - CLEARANCE
            and abs(dy) < reach_y - CLEARANCE
            and abs(along) < 2.05 + pixel
            and abs(across) < 0.88 + pixel
        ):
            return False
        for sign_x in (-1, 1):
            for sign_y in (-1, 1):
                wx, wy = dx + sign_x * 0.25, dy + sign_y * 0.25
                a = max(0, abs(c * wx + s * wy) - 2.05)
                b = max(0, abs(c * wy - s * wx) - 0.88)
                if a * a + b * b < CLEARANCE**2 - 1e-12:
                    return False
                lx, ly = sign_x * 2.05, sign_y * 0.88
                a = max(0, abs(dx + c * lx - s * ly) - 0.25)
                b = max(0, abs(dy + s * lx + c * ly) - 0.25)
                if a * a + b * b < CLEARANCE**2 - 1e-12:
                    return False
    return True


class WallPenalties:
    """Race-local state. Only call for cars which were still racing this tick."""

    def __init__(self, track, size=26):
        self.track = track
        self.counts = [0] * size
        self.raw = [0] * size
        self._touching = [False] * size
        self._latched = [False] * size

    def tick(self, i, car):
        touching = bool(car.contact)
        if touching:
            if not self._touching[i]:
                self.raw[i] += 1
            if not self._latched[i]:
                self.counts[i] += 1
                self._latched[i] = True
        elif self._latched[i] and clear_of_walls(self.track, car):
            self._latched[i] = False
        self._touching[i] = touching
