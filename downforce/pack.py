"""Six-car starts and shared traffic observations for GP1 neural drivers."""

from itertools import combinations

from pygame import Vector2 as Vec

from .driver_learning import adapt
from .driver_variation import driver_seed
from .duel import _slot, resolve
from .launch import SPRINT
from .neural import DT, Driver, clip
from .track import Track
from .vehicle import Car


def grid(track: Track) -> list[Car]:
    """Construct the grid in qualifying order, following bends behind pole."""
    if not track.spawn or not track.gates:
        raise ValueError("Mark the start and direction before placing the grid.")
    route = track.route
    step = track.length / len(route)
    # Try three staggered rows before falling back to a single file. Centre
    # corrections handle the half-pixel offset of even-width painted roads.
    for width, pitch in ((1.85, 10), (1.45, 9), (1.15, 8), (0, 6)):
        cars = []
        for place in range(6):
            behind = place // 2 * pitch + place % 2 * 3 if width else place * pitch
            j = round((4 + behind) / step)
            if j >= len(route) // 2:
                break
            axis = Vec(route[-j + 2]) - route[-j - 2]
            if axis.length_squared() < 1e-8:
                break
            axis.normalize_ip()
            across = Vec(-axis.y, axis.x)
            offset = width if place % 2 else -width
            for correction in (0, 0.25, -0.25):
                centre = Vec(route[-j]) + across * (offset + correction)
                car = _slot(track, centre, axis)
                if car is not None:
                    break
            if car is None or any(resolve(track, other, car) for other in cars):
                break
            cars.append(car)
        if len(cars) == 6:
            return cars
    raise ValueError("No room for six cars. Try a longer start straight.")


class _Racer(Driver):
    """Feed a road-relative lane, closing risk and traffic speed to the network."""

    def __init__(self, road, car, skill, *, variation_seed=None):
        super().__init__(road, skill, variation_seed=variation_seed)
        self.index = road.nearest(car)
        self.locate(car)
        self.side = 1 if self.offset > 0 else -1
        self.lane = self.offset
        self.cooldown = 0
        self.target = self.risk = 0.0
        self.ceiling = float("inf")

    def locate(self, car):
        i = self.index = self.road.nearest(car, self.index)
        dx, dy = self.road.tangent[i]
        x, y = self.road.points[i]
        u, v = car.x - x, car.y - y
        self.position = i + u * dx + v * dy
        self.offset = v * dx - u * dy
        self.speed_along = car.vx * dx + car.vy * dy

    def _traffic(self, car, other, j):
        # Ease across the road, especially under braking. A sudden 3.7 m
        # change of aim can overload the rear tyres at the next turn-in.
        rate = clip(0.15 - 0.002 * car.speed, 0.065, 0.14)
        return self.lane + clip(self.target - self.lane, -rate, rate), self.risk

    def wants_pass(self, car, rival, gap, style):
        """Compare the network's pedal response to following and pulling out.

        Geometry and orders decide if the lane is available. A driver already
        braking for the corner may get no advantage from taking it.
        """
        if self.learning is None and self.route_policy is None:
            return True  # preserve the original exhibition traffic plan
        v = max(0, self.speed_along)
        road = self.road
        j = (self.index + max(11, round(.70 * v))) % road.n
        dx, dy = road.tangent[self.index]
        u, w = road.tangent[j]
        bearing = 2 * (dx * w - dy * u)
        speed = clip(v / 25 - 1, -1, 1.2)
        gear = min(car.gear, 3) - 2
        load = min(1.6, abs(car.yaw_rate * v / 9.81))
        # Project the gap one second ahead. Closing traffic can call for
        # lift-off or braking before a lane change would actually finish.
        free = road.limits[(self.index + 6) % road.n] * self.pace
        closing = max(0, v - rival.speed_along)
        margin = gap - closing - 8 - .10 * v
        follow = min(free, rival.speed_along + .65 * margin)
        risk = clip((closing * .80 + closing ** 2 / 14 - margin) / 5, 0, 1)
        if follow == free and not risk:
            return False
        held = bearing, speed, clip((follow - v) / 10, -1, 1), gear, load, risk
        clear = bearing, speed, clip((free - v) / 10, -1, 1), gear, load, 0.0
        arm = self.driving_style(held, True)
        gas, brake, _ = self.policy(adapt(held, arm))
        open_gas, open_brake, _ = self.policy(adapt(clear, arm))
        margin = (.08, .04, .02)[style] * (1.0, 1.5, .75)[arm]
        return open_gas - gas + brake - open_brake > margin

    def observe(self, car, other):
        bearing, speed, delta, gear, load, risk = super().observe(car, other)
        brakes = car.brakes
        hydraulic = getattr(car, "hydraulics", None)
        margin = 1 - min(hydraulic.brake_factor) if hydraulic else 0.0
        if brakes and (brakes.margin > 0.02 or brakes.coast or margin > 0.02):
            # Seek the lower speed limit further down the braking ramp.
            # This moves the braking point without changing the steering aim.
            extra = max(0.0, car.speed) * (0.65 * brakes.margin + 0.18 * brakes.coast + margin)
            j = (self.index + 6 + round(extra)) % self.road.n
            ahead = self.road.limits[j] * self.pace
            delta = min(delta, max(-1, (ahead - car.speed) / 10))
        delta = min(delta, max(-1, (self.ceiling - car.speed) / 10))
        return bearing, speed, delta, gear, load, risk

    def controls(self, car, other=None):
        gas, brake, steer = super().controls(car, other)
        if car.brakes and car.brakes.coast and car.speed > 12 and not self.reversing:
            # Start coasting before the normal braking zone. Never cancel
            # a commanded brake application or an evasive steering input.
            j = (self.index + 6 + round(car.speed * 0.65)) % self.road.n
            if self.road.limits[j] * self.pace < car.speed:
                self.gas = gas = gas * (1 - 0.65 * car.brakes.coast)
        return gas, brake, steer


class Pack:
    """Cars, pace and tactics are indexed by driver, independent of grid slots."""

    def __init__(self, road, cars, skills, *, variation_seed=None):
        self.road = road
        self.cars = cars
        # Keep the same driver's inputs independent of grid position and race RNG.
        self.drivers = [
            _Racer(road, car, skill, variation_seed=driver_seed(variation_seed, i))
            for i, (car, skill) in enumerate(zip(cars, skills, strict=True))
        ]
        self.ticks = 0

    def _plan(self, i, active, tactics, style=1):
        me, n = self.drivers[i], self.road.n
        neighbours = []
        for k in active:
            if k != i:
                other = self.drivers[k]
                # Use arc length so cars on adjacent sections of a hairpin
                # cannot trigger one another's braking or passing decisions.
                gap = (other.position - me.position + n / 2) % n - n / 2
                if -36 < gap < 52:
                    neighbours.append((gap, k, other))

        me.target = me.risk = 0.0
        me.ceiling = float("inf")
        me.cooldown = max(0, me.cooldown - 1)
        if not neighbours:
            return

        nearest = min(abs(gap) for gap, _, _ in neighbours)
        width = min(1.85, self.road.space(me.index, me.side))
        # Reserve a lane until clear of cars alongside. A switch needs room
        # both ahead and behind, including a fast car coming up the other side.
        blocked = any(
            -12 - max(0, rival.speed_along - me.speed_along) < gap < 12
            and (rival.side != me.side or rival.offset * me.side < -0.5)
            for gap, _, rival in neighbours
        )
        if (
            not blocked
            and not me.cooldown
            and (me.speed_along < 28 or me.brake < 0.04)
            and self.road.space(me.index, -me.side) > 1.25
        ):
            switch = False
            if tactics[i] == "yield":
                switch = any(
                    k == i ^ 1 and gap < 0 and rival.side == me.side
                    for gap, k, rival in neighbours
                )
            elif (
                tactics[i] == "defend"
                or (style == 2 and tactics[i] == "race"
                    and not any(0 < gap < 15 and rival.side == me.side for gap, _, rival in neighbours))
            ) and any(-28 < gap < -9 for gap, _, _ in neighbours):
                a, b = (
                    self.road.tangent[me.index],
                    self.road.tangent[(me.index + 35) % n],
                )
                switch = (a[0] * b[1] - a[1] * b[0]) * me.side < -0.12
            else:
                switch = any(
                    5 < gap < 27
                    and rival.side == me.side
                    and not (tactics[i] == "hold" and k == i ^ 1)
                    and (
                        me.pace > rival.pace + (0.023, 0.003, 0.0)[style]
                        or me.speed_along > rival.speed_along + (2.0, 1.5, 0.9)[style]
                    )
                    and me.wants_pass(self.cars[i], rival, gap, style)
                    for gap, k, rival in neighbours
                )
            if switch:
                me.side *= -1
                me.cooldown = 90  # three seconds at the 30 Hz observation rate
                width = min(1.85, self.road.space(me.index, me.side))
        me.target = me.side * width * clip((35 - nearest) / 12, 0, 1)

        for gap, k, other in neighbours:
            if gap <= 0:
                continue
            hold = tactics[i] == "hold" and k == i ^ 1
            if (
                not hold
                and me.side != other.side
                and abs(me.offset - other.offset) > 2.55
            ):
                continue
            closing = max(0, me.speed_along - other.speed_along)
            following = (9.0, 8.0, 7.5)[style] + 0.10 * max(0, me.speed_along)
            approach = 0.80 * (gap - following) - 0.30 * closing
            me.ceiling = min(me.ceiling, other.speed_along + approach)
            safe = 6.0 + closing * 0.80 + closing * closing / 14
            me.risk = max(me.risk, clip((safe - gap) / 5, 0, 1))

    def _line(self, i, run):
        """Look ahead with both tyres. Traffic reservations take priority."""
        me, car = self.drivers[i], self.cars[i]
        road, surface, weather = self.road, run.surface, run.weather
        j = (me.index + max(11, round(0.7 * me.speed_along))) % road.n
        x, y = road.points[j]
        dx, dy = road.tangent[j]

        def score(offset):
            left, right = offset - car.HALF_TRACK, offset + car.HALF_TRACK
            value = 0.0
            for side in (left, right):
                u, v = x - dy * side, y + dx * side
                value += surface.grip_at(u, v, weather)
                # Keep the advantage of a drying line if the alternative
                # through a pool would cost more than wet rubber.
                if weather.enabled:
                    value -= 0.18 * weather.water_at(u, v)
            return value * 0.5

        base = score(me.target)
        # Slow for pickup even when a rival blocks the better line.
        me.pace *= 1 + 0.40 * (base - 1 - 0.065 * max(car.pickup)
                              + (0.18 * weather.water_at(x, y) if weather.enabled else 0))
        if me.target or me.risk or me.speed_along < 7:
            return
        best = base + 0.007
        for side in (me.side, -me.side):
            offset = side * (1.9 if weather.wet else 1.25)
            value = score(offset)
            if value <= best:
                continue
            if min(road.space(j, side), road.space(me.index, side)) < abs(offset):
                continue
            best, me.target = value, offset

    def step(self, active, paces, tactics, *, human=None, inputs=(0, 0, 0), run=None):
        """Observe first, then integrate all cars and resolve unordered pairs."""
        active = sorted(active)
        launch = getattr(run, "launch", None)
        opening = launch is not None and launch.armed and self.ticks < SPRINT
        for i in active:
            self.drivers[i].pace = paces[i]
        if self.ticks % 4 == 0:
            for i in active:
                self.drivers[i].locate(self.cars[i])
            for i in active:
                if i == human:
                    # Traffic reacts to where the player really is on the road.
                    self.drivers[i].side = 1 if self.drivers[i].offset > 0 else -1
                else:
                    style = launch.rows[i].plan.style if opening else 1
                    mind = self.cars[i].mind
                    if mind and not opening and tactics[i] == "race":
                        style = mind.style
                        if run is not None and hasattr(run, "relationships"):
                            style = run.relationships.style(i, style)
                            if i < 2 and run.relationships.battle[i] == 1 - i:
                                style = run.politics.style(i, style)
                    self._plan(i, active, tactics, style)
                    if run is not None:
                        self._line(i, run)
        self.ticks += 1
        commands = []
        for i in active:
            driver = self.drivers[i]
            if i == human:
                driver.gas, driver.brake, driver.steer = inputs
                commands.append(inputs)
            else:
                commands.append(driver.controls(self.cars[i]))
        for i, command in zip(active, commands):
            if i != human and opening and self.ticks <= 360:
                launch.drive(run, i, command, self.ticks - 1)
            else:
                self.cars[i].step(DT, *command, self.road.track, run=run)
        if run is not None and self.ticks % 4 == 0:
            for i in active:
                run.surface.pass_car(self.cars[i], run.stints[i].compound, run.weather, 4 * DT)
        return [
            (i, j)
            for i, j in combinations(active, 2)
            if resolve(self.road.track, self.cars[i], self.cars[j])
        ]
