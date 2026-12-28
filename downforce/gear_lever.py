"""DF-89 lever and paddle animations, in simulation seconds."""

from .engine_specs import is_1989

_REACH, _THROW, _HOLD, _RETURN = 0.10, 0.065, 0.10, 0.155
_CONTACT, _PULL, _PADDLE_HOLD = 0.024, 0.045, 0.065
_RELEASE, _REGRIP = 0.085, 0.095
_PADDLES_REST = (0.0, 0.0)


def _is_1989(car):
    return is_1989(car.engine_spec) or getattr(car.wing, "year", None) == 1989


def _fitted_paddles(car):
    return car.gear_setup.paddles if car.gear_setup is not None else car.factory_paddles


def manual_1989(car):
    return not _fitted_paddles(car) and _is_1989(car)


def paddle_1989(car):
    return _fitted_paddles(car) and _is_1989(car)


def _gate(gear):
    """Fore/aft position of the lever, with neutral halfway between rows."""
    if not gear:
        return 0.0
    return 1.0 if gear > 0 and gear % 2 else -1.0


def _ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


class LeverShift:
    def __init__(self, old, gear, previous):
        # Time zero is contact with the knob. During a string of downshifts
        # resume from the current hand position, even midway back to the rim.
        self.time = -_REACH * (1.0 - previous.travel) if previous else -_REACH
        self.start = previous.throw if previous else _gate(old)
        self.end = _gate(gear)

    @property
    def travel(self):
        if self.time < 0:
            return 1.0 + self.time / _REACH
        return 1.0 - max(0.0, self.time - _HOLD) / _RETURN

    @property
    def throw(self):
        return self.start + (self.end - self.start) * _ease(self.time / _THROW)

    def advance(self, dt, gear, cut):
        self.time += dt
        # Keep the hand on the knob through a missed gate and the clutch's
        # automatic retry. A successful retry moves the lever out of neutral.
        if cut > 0:
            self.time = min(self.time, _HOLD)
        if _gate(gear) != self.end:
            self.start, self.end = self.throw, _gate(gear)
            self.time = min(self.time, 0.0)
        return self.time < _HOLD + _RETURN


def lever_pose(car):
    """Snapshot for both the driving camera and trackside driver rigs."""
    if not manual_1989(car):
        return False, 0.0, 0.0
    shift = car.lever_shift
    if shift is None:
        return True, 0.0, _gate(car.gear)
    return True, _ease(shift.travel), shift.throw


class PaddleShift:
    def __init__(self, previous):
        self.time = 0.0
        # A second shift can interrupt either the spring return of the
        # blade or the fingers closing around the wheel.
        self.start = previous.pull if previous is not None else 0.0
        self.start_reach = previous.reach if previous is not None else 0.0
        self.contact = _CONTACT * (1 - self.start_reach)

    @property
    def reach(self):
        if self.time < self.contact:
            return self.start_reach + (1 - self.start_reach) * _ease(self.time / self.contact)
        return 1.0 - _ease((self.time - _PADDLE_HOLD - _RELEASE) / _REGRIP)

    @property
    def pull(self):
        if self.time < _PULL:
            return self.start + (1.0 - self.start) * _ease((self.time - self.contact) / (_PULL - self.contact))
        return 1.0 - _ease((self.time - _PADDLE_HOLD) / _RELEASE)

    def advance(self, dt):
        self.time += dt
        return self.time < _PADDLE_HOLD + _RELEASE + _REGRIP


def paddle_pose(car):
    """Fitted status, blade pulls and finger reaches, each left/down then right/up."""
    if not paddle_1989(car):
        return False, _PADDLES_REST, _PADDLES_REST
    left, right = car._paddle_shifts
    if left is None and right is None:
        return True, _PADDLES_REST, _PADDLES_REST
    pull = (left.pull if left else 0.0, right.pull if right else 0.0)
    reach = (left.reach if left else 0.0, right.reach if right else 0.0)
    return True, pull, reach
