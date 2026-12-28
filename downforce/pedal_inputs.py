"""DF-89 foot and pedal motion at the simulation tick rate."""

PEDALS_REST = (0.0, 0.0, 0.0)


def _approach(value, target, dt, travel_time):
    step = dt / travel_time
    if abs(target - value) <= step:
        return target
    return value + (step if target > value else -step)


class PedalInputs:
    __slots__ = ("_launch_left", "_launch_ready", "_reach", "brake", "clutch", "manual", "throttle")

    def __init__(self, manual):
        self.manual = manual
        self.clutch, self.brake, self.throttle = PEDALS_REST
        self._reach = self._launch_left = 0.0
        self._launch_ready = True

    @property
    def pose(self):
        reach = self._reach
        return (self.clutch, self.brake, self.throttle), reach * reach * (3.0 - 2.0 * reach)

    def clutch_demand(self, car, dt, throttle):
        if not self.manual:
            return 0.0
        if car._shift_time:
            return 1.0
        clutch = car.clutch
        if clutch is not None:
            return 1.0 - clutch.engagement if (car.gear or clutch.stalled) and not clutch.failure else 0.0

        # The factory cars have no automatic clutch model. Give the first
        # pull-away after staging or neutral a progressive pedal release.
        if car.gear == 0:
            self._launch_ready = True
            self._launch_left = 0.0
        elif car.gear > 1:
            self._launch_ready = False
        elif self._launch_ready and throttle > 0.03:
            self._launch_ready = False
            self._launch_left = 0.30
        demand = min(1.0, self._launch_left / 0.23)
        self._launch_left = max(0.0, self._launch_left - dt)
        return demand

    def advance(self, dt, throttle, brake, clutch):
        self.throttle = _approach(self.throttle, float(throttle), dt, 0.055)
        self.brake = _approach(self.brake, float(brake), dt, 0.055)
        if self.manual:
            self.clutch = _approach(self.clutch, clutch, dt, 0.05 if clutch > self.clutch else 0.095)
            # Reach follows the decision to brake, independently of pedal travel.
            # A light touch still needs the same lateral motion as hard braking.
            if brake > 0.005:
                self._reach = _approach(self._reach, 1.0, dt, 0.085)
            else:
                self._reach = _approach(self._reach, 0.0, dt, 0.12)
