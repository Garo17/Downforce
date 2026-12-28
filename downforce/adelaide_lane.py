"""Guided GP transit along Victoria Park's separate, timed pit lane.

Use signed distance along the pit straight from the timing line so the
race still sees every intermediate timing crossing.
Solo drivers steer the same paved route themselves.
"""

import math

from .neural import DT

DECISION = -294
BOXES = (-152, -96, -40)
CRUISE = 20.0
RAMP = 2.5
REJOIN = 136


def _blend(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


class PitLine:
    """World coordinates and approach line shared by Adelaide's two grids."""

    def __init__(self, track):
        line = track.gates[0]
        self.x, self.y = line.center
        self.dx, self.dy = line.forward

    def project(self, car):
        return self.project_xy(car.x, car.y)

    def project_xy(self, x, y):
        x, y = x - self.x, y - self.y
        return x * self.dx + y * self.dy, y * self.dx - x * self.dy

    @staticmethod
    def approach_offset(station, previous, lateral, box):
        if station < -220:
            a = _blend((previous - DECISION) / 74)
            b = _blend((station - DECISION) / 74)
            return 11 + (lateral - 11) * (1 - b) / max(1e-8, 1 - a)
        return 11 + 4.5 * _blend((station - box + 47) / 36)

    def move(self, car, station, offset):
        x = self.x + station * self.dx - offset * self.dy
        y = self.y + station * self.dy + offset * self.dx
        car.vx, car.vy = (x - car.x) / DT, (y - car.y) / DT
        car.x, car.y = x, y
        speed = math.hypot(car.vx, car.vy)
        if speed > 0.01:
            car.heading = math.atan2(car.vy, car.vx)
        car.yaw_rate = car.steering = car.slip = 0.0
        car.pitch *= 0.96
        car.roll *= 0.96
        car.gear = 1
        car.rpm = max(car.IDLE_RPM, car.REDLINE_RPM * speed / car.REDLINE_SPEED[1])
        car.wheel_spin = (car.wheel_spin + speed * DT / 0.33) % math.tau
        car.contact, car.impact, car.strikes = False, None, ()


class PitRoute(PitLine):
    def __init__(self, gp):
        super().__init__(gp.track)
        self.gp = gp

    def decisions(self, previous):
        """The decision is on hairpin exit, before the apron starts to widen."""
        gp = self.gp
        due = []
        for i in gp.race.active:
            t = gp.race.timers[i]
            mark = (t.laps + 1) * gp.track.length + DECISION
            if t.active and not t.invalid and previous[i] < mark <= gp.race.distance[i]:
                due.append(i)
        for i in sorted(due, key=lambda j: -gp.race.distance[j]):
            gp.pits.crossing(i, gp.race.timers[i].laps + 1)

    def _move(self, i, station, offset):
        car = self.gp.cars[i]
        self.move(car, station, offset)
        driver = self.gp.pack.drivers[i]
        driver.index = round(station) % len(self.gp.track.route)
        driver.locate(car)

    def entry_time(self, i):
        return (BOXES[i // 2] - DECISION) / CRUISE + RAMP / 2

    def approach(self, i, visit, age):
        age += DT
        box = BOXES[i // 2]
        remaining = self.entry_time(i) - age
        if remaining < 0 and not visit.wait:
            self._move(i, box, 15.5)
            return
        # Brake to a standstill over 25 m. A second team car waits one
        # car length back, then rolls forward as the first clears the box.
        target = box - (9 if visit.wait else 0)
        remaining = max(0, remaining - (box - target) / CRUISE)
        if remaining < RAMP:
            s = target - CRUISE * remaining**2 / (2 * RAMP)
        else:
            s = target - CRUISE * (remaining - RAMP / 2)
        if visit.wait:
            left = self.entry_time(i) + visit.wait - age
            s += 9 * _blend(1 - left / 2)
        previous, lateral = self.project(self.gp.cars[i])
        # Blend from the driver's actual exit line without snapping sideways.
        self._move(i, s, self.approach_offset(s, previous, lateral, box))

    def _clear(self, i, station, speed):
        # Yield in the separated lane if a car would be alongside us
        # when the two paths meet. Allow for acceleration from a hold.
        eta = (REJOIN - station) / CRUISE + max(0, 1 - speed / CRUISE) ** 2 * RAMP / 2
        for j in self.gp.race.active:
            if j == i:
                continue
            other = self.gp.cars[j]
            along, across = self.project(other)
            if not -280 < along < 160 or abs(across) > 8:
                continue
            future = along + eta * (other.vx * self.dx + other.vy * self.dy)
            if REJOIN - 35 < future < REJOIN + 18:
                return False
        return True

    def depart(self, i, visit):
        car = self.gp.cars[i]
        station, _ = self.project(car)
        box = BOXES[i // 2]
        speed = max(0, car.vx * self.dx + car.vy * self.dy)
        target = CRUISE
        if 28 < station < 63 and not self._clear(i, station, speed):
            target = math.sqrt(16 * max(0, 60 - station))
        # Do not release two cars into the same strip of fast lane.
        for j, other in enumerate(self.gp.pits.visits):
            if j == i or not other:
                continue
            ahead, lateral = self.project(self.gp.cars[j])
            if lateral < 14 and 0 < ahead - station < 32:
                target = min(target, math.sqrt(16 * max(0, ahead - station - 8)))
        speed = max(speed - 8 * DT, min(target, speed + 8 * DT, CRUISE))
        s = min(REJOIN, station + speed * DT)
        d = 15.5 - 4.5 * _blend((s - box) / 30) - 8.3 * _blend((s - 57) / (REJOIN - 57))
        self._move(i, s, d)
        visit.progress = (s - box) / (REJOIN - box)
        visit.remaining = (REJOIN - s) / CRUISE
        visit.phase = "merge" if speed < 0.1 and s > 45 else "out"
        if s < REJOIN:
            return False
        car.vx, car.vy = speed * self.dx, speed * self.dy
        driver = self.gp.pack.drivers[i]
        driver.lane, driver.side = d, 1
        driver.locate(car)
        return True
