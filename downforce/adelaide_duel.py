"""Two-car Adelaide racecraft. Check the other car before taking a new line."""

from math import remainder

from .adelaide_1989 import Car1989, Driver1989
from .driver_variation import driver_seed
from .neural import clip

# Metres round the clockwise circuit from its original start line.
STAGGER = 14
BRABHAM_START = 1850
BRAKING_ZONE = 2530
HAIRPIN_EXIT = 2740


class Racer:
    """Keep a specialist driver's trained line and controls when in clear air."""

    def __init__(self, driver, reference):
        self.driver = driver
        self.reference = reference
        self.line = driver.offsets
        self.left = [min(-2.65, v) for v in self.line]
        self.right = [max(1.85, v) for v in self.line]
        self.full = driver.targets
        # The tighter inside radius calls for a couple of metres more braking.
        # Keep the outside car's braking and both full-power exits unchanged.
        self.inside = self.full.copy()
        for k in range(2500, 2710):
            self.inside[k] = min(self.full[k], self.full[k + 2])
        self.positions = [None, None]
        self.side = 0
        self.gas = 0.0
        self.check = 0.0

    def __getattr__(self, name):
        return getattr(self.driver, name)

    def position(self, car, slot):
        # Interpolate along the local tangent for a continuous bumper gap.
        road = self.driver.road
        i = self.positions[slot] = road.nearest(car, self.positions[slot])
        x, y = road.points[i]
        dx, dy = road.tangent[i]
        return i + dx * (car.x - x) + dy * (car.y - y)

    def plan(self, car, other):
        self.check = 0.0
        self.follow = False
        if other is None:
            self.side = 0
            return
        i, j = self.position(car, 0), self.position(other, 1)
        gap = remainder(j - i, self.driver.road.n)
        midpoint = (i + gap * 0.5) % self.driver.road.n
        # Once the pursuer pulls right, both cars hold their respective lanes
        # even if the lead changes under braking. Leave room through the apex.
        if self.side:
            if abs(gap) > 30 or (midpoint > HAIRPIN_EXIT and abs(gap) > 6):
                self.side = 0
        elif abs(gap) < 25 and BRABHAM_START <= midpoint < BRAKING_ZONE:
            self.side = 1 if gap > 0 else -1
        if 0 < gap < 35 and not self.side:
            # In the chicane and the short city blocks, queue on the safer
            # original line. Ease off when closing faster than space permits.
            self.follow = i < 1100
            closing = car.speed - other.speed
            margin = gap - 8.4 - 0.065 * car.speed
            self.check = clip((closing - 1.5 * margin) * 0.16, 0, 1)

    def controls(self, car, other=None):
        if self.driver.ticks % 4 == 0:
            self.plan(car, other)
            if self.follow:
                self.driver.offsets = self.reference.offsets
                self.driver.targets = self.reference.targets
            else:
                self.driver.targets = self.inside if self.side == 1 else self.full
                self.driver.offsets = (
                    self.left
                    if self.side < 0
                    else self.right
                    if self.side
                    else self.line
                )
        gas, brake, steer = self.driver.controls(car)
        self.gas = gas * max(0, 1 - self.check * 3)
        return self.gas, max(brake, self.check), steer


def pair(road, attack_class=Driver1989, *, variation_seed=None):
    """Start #07 on the second row with #09 on pole."""
    track = road.track
    x, y, heading = track.spawn
    dx, dy = track.gates[0].forward
    car = Car1989(x - dx * STAGGER - dy * 1.6, y - dy * STAGGER + dx * 1.6, heading)
    rival = Car1989(x + dy * 1.6, y - dx * 1.6, heading, number=9)
    reference = Driver1989(road)
    return (
        car,
        rival,
        Racer(attack_class(road, variation_seed=driver_seed(variation_seed, 0)), reference),
        Racer(Driver1989(road, variation_seed=driver_seed(variation_seed, 2)), reference),
    )
