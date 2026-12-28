"""DF-89 telemetry for the recurrent policy. All distances are in metres."""

from math import cos, hypot, remainder, sin

import numpy as np

INPUTS = (
    "speed",
    "side_speed",
    "yaw",
    "long_g",
    "lat_g",
    "rpm",
    "gear",
    "rev_fraction",
    "wheelspin",
    "slip",
    "wheel_angle",
    "shift_cut",
    "gas",
    "brake",
    "steer",
    "roll",
    *(
        f"{wheel}_{key}"
        for wheel in ("fl", "fr", "rl", "rr")
        for key in ("load", "lateral", "longitudinal", "bump", "offroad")
    ),
    "mass",
    "power",
    "inertia",
    "downforce",
    "drag",
    "shift_time",
    "top_gear",
    "top_speed",
    "cross_track",
    "heading_error",
    "left_wall",
    "right_wall",
    *(f"{key}_{m}" for m in (10, 30, 65, 120) for key in ("turn", "clearance")),
    *(
        f"{slot}_{key}"
        for slot in ("front", "rear", "left", "right")
        for key in ("distance", "across", "closing", "deceleration")
    ),
    "line",
    "lane",
    "pressure",
    "queue",
    "time_to_collision",
    "braking_margin",
    "second_distance",
    "second_closing",
    "second_deceleration",
    "left_lateral_closing",
    "right_lateral_closing",
    "predicted_left_wall",
    "predicted_right_wall",
    "steering_rate",
    "front_grip_reserve",
    "rear_grip_reserve",
)

# Discrete states must remain valid even when live sensor readings vary.
DISCRETE = frozenset(
    i
    for i, name in enumerate(INPUTS)
    if name in ("gear", "top_gear", "lane") or name.endswith("_offroad")
)

_ANGLE = INPUTS.index("wheel_angle")
_FRONT = INPUTS.index("fl_load")
_REAR = INPUTS.index("rl_load")
_WHEEL = INPUTS.index("fr_load") - _FRONT


def _reserve(values, axle):
    """Unused fraction of each tyre's friction circle, weighted by normal load."""
    right = axle + _WHEEL
    left_load, right_load = values[axle], values[right]
    load = left_load + right_load
    if load <= 0:
        return 0.0
    left_demand = hypot(values[axle + 1], values[axle + 2])
    right_demand = hypot(values[right + 1], values[right + 2])
    return (
        left_load * max(0.0, 1 - left_demand) + right_load * max(0.0, 1 - right_demand)
    ) / load


def _approach(gap, speed, ahead, reaction):
    """Time at current closing rate and room to stop if the leader brakes."""
    # The contact boxes are 4.1 m long. Assume both cars can decelerate at
    # 16 m/s² on the straight, with the follower reacting one observation late.
    space = max(0.0, gap - 4.1)
    closing = speed - ahead
    ttc = min(1.0, space / (5 * closing)) if closing > 0 else 1.0
    margin = space - speed * reaction + (ahead * ahead - speed * speed) / 32
    return ttc, max(-1.0, min(1.0, margin / 50))


def instruments(car, pilot):
    """Read the four tyre contact patches and controls before the next command."""
    side = car.vy * cos(car.heading) - car.vx * sin(car.heading)
    top = max(car.REDLINE_SPEED)
    values = [
        car.speed / 80,
        side / 4,
        car.yaw_rate,
        car._long_g / 2,
        car._lat_g / 2,
        car.rpm / car.REDLINE_RPM,
        car.gear / 7,
        car.speed / max(1, car.REDLINE_SPEED[car.gear]),
        car._spin,
        car.slip,
        car.steering * 4,
        car._shift_time * 10,
        pilot.gas,
        pilot.brake,
        pilot.steer,
        car.roll * 12,
    ]
    for _, load, lateral, longitudinal, _, bump, runoff, *_ in car._contacts:
        values.extend((load / 3000, lateral, longitudinal, bump * 40, float(runoff)))
    if not car._contacts:
        values.extend((0.5, 0, 0, 0, 0) * 4)
    values.extend(
        (
            (car.MASS - 577) / 3,
            (car.POWER - 460000) / 25000,
            (car.YAW_INERTIA - 720) / 45,
            (car.wing.load - 1) * 35,
            (car.wing.drag_coefficient - 0.23) * 150,
            (car.SHIFT_TIME - 0.1) * 40,
            top - 6,
            (car.REDLINE_SPEED[top] - 88) / 2,
        )
    )
    return tuple(values)


class Field:
    """A single instant shared by drivers with the same reaction delay."""

    def __init__(self, cars, active, distance):
        self.cars = cars
        self.s = [car.progress % distance for car in cars]
        self.order = sorted(active, key=self.s.__getitem__, reverse=True)
        self.ahead = {i: self.order[k - 1] for k, i in enumerate(self.order)}
        self.behind = {j: i for i, j in self.ahead.items()}


class Sensors:
    """Cache static road geometry, then evaluate it at the observed position."""

    def __init__(self, road):
        from .grid_policy import DECISION_TICKS, DT
        from .track import BARRIER, PX_PER_M

        self.road = road
        self.period = DECISION_TICKS * DT
        self._previous = None
        self._rates = {}
        tangent = np.asarray(road.tangent)
        normal = tangent[:, ::-1] * (-1, 1)
        cells = road.track.cells
        height, width = cells.shape
        rays = np.arange(0.5, 32.5, 0.5)
        limits = []
        for direction in (-1, 1):
            xy = (
                np.asarray(road.points)[:, None]
                + direction * normal[:, None] * rays[None, :, None]
            )
            x, y = (xy * PX_PER_M).astype(int).transpose(2, 0, 1)
            hits = cells[y.clip(0, height - 1), x.clip(0, width - 1)] == BARRIER
            hits[:, -1] = True
            limits.append(rays[hits.argmax(axis=1)])
        self.left, self.right = (x.tolist() for x in limits)
        preview = []
        for m in (10, 30, 65, 120):
            ahead = np.roll(tangent, -m, axis=0)
            preview.extend(
                ((normal * ahead).sum(axis=1), np.roll(sum(limits), -m) / 24)
            )
        self.preview = np.column_stack(preview).tolist()

    def _walls(self, c, forward):
        """Estimate clearance 0.4 s after the observation at constant yaw rate."""
        dt = 0.4
        j = round(c.progress + dt * forward) % self.road.n
        x, y = self.road.points[j]
        dx, dy = self.road.tangent[j]
        # Integrate along the mid-turn velocity, then project the car's
        # oriented 4.1 × 1.76 m contact box onto the future road normal.
        turn = dt * c.yaw_rate
        cs, sn = cos(turn / 2), sin(turn / 2)
        px = c.x + dt * (cs * c.vx - sn * c.vy)
        py = c.y + dt * (sn * c.vx + cs * c.vy)
        cs, sn = cos(c.heading + turn), sin(c.heading + turn)
        side = dx * sn - dy * cs
        centre = dx * (py - y) - dy * (px - x) + 0.35 * side
        width = 2.05 * abs(side) + 0.88 * abs(dx * cs + dy * sn)
        return (self.left[j] + centre - width) / 12, (
            self.right[j] - centre - width
        ) / 12

    def _motion(self, c):
        j = round(c.progress) % self.road.n
        x, y = self.road.points[j]
        dx, dy = self.road.tangent[j]
        return (
            dx * (c.y - y) - dy * (c.x - x),
            dx * c.vx + dy * c.vy,
            dx * c.vy - dy * c.vx,
        )

    def read(self, cars, pilots, active, *, fields=None):
        """Read each driver's instruments and rivals at the same instant."""
        road = self.road
        if fields is None:
            fields = [Field(cars, active, road.n)] * len(cars)
        # Only advance steering history when a new delayed sample arrives.
        # The initial stationary field is presented repeatedly until the
        # driver's history fills. Wheel angle is encoded as radians × 4.
        if cars is not self._previous:
            old = self._previous
            self._rates = {
                i: (cars[i].instruments[_ANGLE] - old[i].instruments[_ANGLE])
                / (8 * self.period)
                if old is not None
                else 0.0
                for i in active
            }
            self._previous = cars
        rows = [(0.0,) * len(INPUTS)] * len(cars)
        for i in active:
            c, p, field = cars[i], pilots[i], fields[i]
            j = round(c.progress) % road.n
            dx, dy = road.tangent[j]
            offset, forward, lateral = self._motion(c)
            rows[i] = [
                *c.instruments,
                offset / 6,
                (dx * sin(c.heading) - dy * cos(c.heading)) * 4,
                (self.left[j] + offset) / 12,
                (self.right[j] - offset) / 12,
                *self.preview[j],
            ]
            slots = [None] * 4
            second = (0.0, 0.0, 0.0)
            ttc = margin = 1.0
            squeezing = [0.0, 0.0]
            for step, neighbour in ((-1, field.behind), (1, field.ahead)):
                j = i
                for _ in range(1, len(active)):
                    j = neighbour[j]
                    other = field.cars[j]
                    gap = remainder(other.progress - c.progress, road.n)
                    if gap * step < 0 or abs(gap) > 100:
                        break
                    other_offset, other_forward, other_lateral = self._motion(other)
                    across = other_offset - offset
                    slot = (
                        (2 if across < 0 else 3)
                        if abs(gap) < 6 and abs(across) > 1
                        else int(step < 0)
                    )
                    # Once the original forward search would have stopped,
                    # look for a second leader without changing any old slot.
                    if step > 0 and slots[0] is not None:
                        if slot != 0:
                            continue
                        second = (
                            gap / 50,
                            (forward - other_forward) / 12,
                            -other.long_g / 2,
                        )
                        break
                    if slots[slot] is None or abs(gap) < abs(slots[slot][0] * 50):
                        slots[slot] = (
                            gap / 50,
                            across / 6,
                            (c.speed - other.speed) / 12,
                            -other.long_g / 2,
                        )
                        if slot == 0:
                            ttc, margin = _approach(
                                gap, max(0.0, forward), max(0.0, other_forward), p.delay
                            )
                        elif slot >= 2:
                            # Positive when that side's gap is shrinking.
                            relative = other_lateral - lateral
                            squeezing[slot - 2] = (
                                relative if slot == 2 else -relative
                            ) / 4
                    if slot == 1:
                        break
            for other in slots:
                rows[i].extend(other or (0, 0, 0, 0))
            rows[i].extend((p.offset / 5, p.lane, p.check, p.queue))
            rows[i].extend(
                (
                    ttc,
                    margin,
                    *second,
                    *squeezing,
                    *self._walls(c, forward),
                    self._rates.get(i, 0.0),
                    _reserve(c.instruments, _FRONT),
                    _reserve(c.instruments, _REAR),
                )
            )
        return rows
