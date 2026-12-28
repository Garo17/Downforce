"""Driving offences with evidence available to both live race modes."""

from dataclasses import dataclass

STRIKE_LIMIT = 3
WRONG_WAY_SPEED = 8.0  # m/s projected along the circuit
WRONG_WAY_WARNING = 15.0
WRONG_WAY_BLACK_FLAG = 45.0


@dataclass(frozen=True, slots=True)
class Offence:
    reason: str
    strikes: int
    black_flag: bool


def wrong_way_motion(old_xy, new_xy, tangent, dt):
    """Measure travel against the circuit, independent of the car's heading."""
    along = (new_xy[0] - old_xy[0]) * tangent[0] + (new_xy[1] - old_xy[1]) * tangent[1]
    threshold = WRONG_WAY_SPEED * dt
    return (-along if along <= -threshold else 0.0), along >= threshold


class Officiating:
    def __init__(self, size):
        self.strikes = [0] * size
        self.wrong_way = [0.0] * size
        self.wrong_way_reported = [False] * size

    def review(self, i, reverse_metres=0.0, *, forward=False, missed_checkpoint=False):
        if forward:
            self.wrong_way[i] = 0.0
            self.wrong_way_reported[i] = False
        elif reverse_metres:
            previous = self.wrong_way[i]
            distance = self.wrong_way[i] = min(WRONG_WAY_BLACK_FLAG, previous + reverse_metres)
            if previous < WRONG_WAY_BLACK_FLAG <= distance:
                if not self.wrong_way_reported[i]:
                    self._strike(i, "Wrong-way driving")
                self.wrong_way_reported[i] = True
                return Offence("Sustained wrong-way driving", self.strikes[i], True)
            if distance >= WRONG_WAY_WARNING and not self.wrong_way_reported[i]:
                self.wrong_way_reported[i] = True
                return self._strike(i, "Wrong-way driving")
        if missed_checkpoint:
            return self._strike(i, "Missed checkpoint")
        return None

    def _strike(self, i, reason):
        self.strikes[i] = min(STRIKE_LIMIT, self.strikes[i] + 1)
        return Offence(reason, self.strikes[i], self.strikes[i] == STRIKE_LIMIT)
