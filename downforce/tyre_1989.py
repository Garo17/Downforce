"""Visual tread history for the 1989 field. No feedback to the tyre solver."""

from math import hypot
from typing import NamedTuple

Strip = tuple[float, float, float]
NEW: Strip = (0.0, 0.0, 0.0)


class Tyre(NamedTuple):
    """An immutable snapshot, ordered from the inboard to the outboard shoulder."""

    wear: Strip = NEW
    grain: Strip = NEW
    blister: Strip = NEW
    spot: float = 0.0
    pickup: float = 0.0


FRESH = (Tyre(),) * 4


def fitted_tyres(fitted, pickup=(0.0,) * 4):
    """Both live stints and stored sets expose the same twelve strips."""
    rubber = fitted.rubber
    return tuple(
        Tyre(
            tuple(fitted.tread.wear[j : j + 3]),
            tuple(rubber.grain[j : j + 3]),
            tuple(rubber.blister[j : j + 3]),
            rubber.spots[i],
            pickup[i],
        )
        for i, j in enumerate(range(0, 12, 3))
    )


def contact_flex(contacts):
    """Resolve combined demand on the same friction circle as Car.step."""
    result = []
    for speed, load, side, drive, *_ in contacts:
        # A stationary car has brake demand but no sustained road shear.
        scale = min(1.0, abs(speed) / 3.0) / max(1.0, hypot(side, drive)) if load > 0 else 0.0
        result.append((side * scale, drive * scale))
    return tuple(result)


def lock_amount(contact, standalone):
    """Visual lock strength from the braking demand at a loaded tyre."""
    speed, load, _, drive, brake, _, grass, flat, _ = contact
    if brake <= 0.02 or abs(speed) <= 10 or load <= 0 or grass or flat:
        return 0.0
    braking = -drive if speed >= 0 else drive
    threshold = 1.45 if standalone else 1.135
    return max(0.0, min(1.0, (braking - threshold) / 0.5))


class Scrub:
    """Adelaide hot laps and sprints have wheel contacts but no GP tyre stints."""

    __slots__ = ("lock", "spots", "wear")

    def __init__(self):
        self.wear = [0.0] * 12
        self.lock = [0.0] * 4
        self.spots = [0.0] * 4

    def advance(self, contacts, metres, dt):
        # Calibrated to show a used set over a short Adelaide sprint. Work is
        # per metre so neither replay speed nor frame rate can age a tyre.
        for i, (speed, load, side, drive, brake, _, grass, flat, _) in enumerate(contacts):
            if flat or load <= 0 or not metres:
                self.lock[i] = 0.0
                continue
            load_factor = min(1.65, load / (1450 if i < 2 else 1850))
            lateral = min(1.0, max(-1.0, side))
            work = 0.54 + 0.52 * abs(lateral) + 0.32 * min(1.5, abs(drive))
            depth = metres * load_factor * work / 14500
            # A left tyre working through a right turn loads its outer edge.
            bias = (0.38 if i % 2 else -0.38) * lateral
            j = 3 * i
            self.wear[j] = min(1.0, self.wear[j] + depth * (1.05 + bias))
            self.wear[j + 1] = min(1.0, self.wear[j + 1] + depth * 0.94)
            self.wear[j + 2] = min(1.0, self.wear[j + 2] + depth * (1.01 - bias))
            # The sprint cars run a higher brake multiplier. Reserve visible
            # flat spots for sustained slides beyond ordinary hard braking.
            braking = -drive if speed >= 0 else drive
            if brake > 0.02 and braking > 1.45 and abs(speed) > 10 and not grass:
                self.lock[i] += dt
                if self.lock[i] > 0.32:
                    gouge = min(1.0, braking - 1.35) * load_factor
                    self.spots[i] = min(1.0, self.spots[i] + metres * 0.012 * gouge)
            else:
                self.lock[i] = 0.0

    def sample(self, pickup):
        return tuple(
            Tyre(tuple(self.wear[j : j + 3]), spot=self.spots[i], pickup=pickup[i])
            for i, j in enumerate(range(0, 12, 3))
        )
