"""Paced, non-competitive formation lap on the circuit's actual centreline."""

import math

from .classification import DT
from .stint import LIFE, WET


class FormationLap:
    """The marshal controls the pace. A staggered release opens space for weaving."""

    DELAY = 42  # ticks between cars
    RAMP = 5.0

    def __init__(self, gp, tick=0):
        self.road = gp.pack.road
        self.length = gp.track.length
        # The cosine ramps each cover half as much ground as the cruising phase.
        self.duration = max(2 * self.RAMP, self.length / 19 + self.RAMP)
        self.cruise = self.length / (self.duration - self.RAMP)
        self.travel_ticks = math.ceil(self.duration / DT)
        self.end = self.travel_ticks + self.DELAY * (len(gp.cars) - 1)
        if type(tick) is not int or not 0 <= tick <= self.end:
            raise ValueError("Invalid formation lap clock.")
        self.tick = tick
        self.slots = [
            (gp.start.index(i), self.road.nearest(c), c.x, c.y, c.heading, c.road_height)
            for i, c in enumerate(gp.cars)
        ]

    @property
    def active(self):
        return self.tick < self.end

    @property
    def progress(self):
        return self.tick / self.end

    def _motion(self, t):
        """Return metres travelled and forward speed, starting and ending at rest."""
        ramp = self.RAMP
        time = min(t, self.duration - t)
        if time < ramp:
            theta = time * math.pi / ramp
            arc = self.cruise * 0.5 * (time - ramp * math.sin(theta) / math.pi)
            s = arc if t < ramp else self.length - arc
            return s, self.cruise * 0.5 * (1 - math.cos(theta))
        return self.cruise * (t - ramp / 2), self.cruise

    def _pose(self, car, slot, distance, speed, style):
        place, origin, x0, y0, heading, _ = slot
        road = self.road
        # Blend each slot's surveyed position back into the line, including on bends.
        index = origin + distance * road.n / self.length
        k = int(index)
        u = index - k
        a, b = k % road.n, (k + 1) % road.n
        x, y = road.points[a]
        tx, ty = road.tangent[a]
        x += (road.points[b][0] - x) * u
        y += (road.points[b][1] - y) * u
        tx += (road.tangent[b][0] - tx) * u
        ty += (road.tangent[b][1] - ty) * u
        blend = min(1.0, distance / 32, (self.length - distance) / 32)
        blend *= blend * (3 - 2 * blend)
        phase = 2 * math.pi * distance / 56 + place * math.pi
        weave = (0.10, 0.40, 0.75)[style] * math.sin(phase) * blend
        car.x = x + (x0 - road.points[origin][0]) * (1 - blend) - ty * weave
        car.y = y + (y0 - road.points[origin][1]) * (1 - blend) + tx * weave
        angle = math.atan2(ty, tx) + (0.01, 0.045, 0.084)[style] * math.cos(phase)
        car.heading = heading + math.remainder(angle - heading, math.tau) * blend
        car.vx = math.cos(car.heading) * speed
        car.vy = math.sin(car.heading) * speed
        car.steering = -weave * 0.032
        car.wheel_spin = (car.wheel_spin + speed * DT / 0.33) % math.tau
        car.rpm = max(car.IDLE_RPM, min(0.91, speed / car.REDLINE_SPEED[1]) * car.REDLINE_RPM)
        track = road.track
        if track.decks:
            car.road_height = track.driving_height(car.x, car.y, car.road_height)
        if "height" in track.layers:
            car.pitch = math.atan2(track.height_at(x + tx, y + ty) - track.height_at(x - tx, y - ty), 2)

    def step(self, gp):
        self.tick += 1
        for i, car in enumerate(gp.cars):
            slot = self.slots[i]
            tick = self.tick - slot[0] * self.DELAY
            st = gp.stints[i]
            if tick <= 0 or tick >= self.travel_ticks:
                if tick == self.travel_ticks:
                    car.x, car.y, car.heading, car.road_height = slot[2:]
                    car.steering = car.vx = car.vy = car.pitch = 0.0
                    car.rpm = float(car.IDLE_RPM)
                st.in_lane(car, failures=False, climate=gp.climate)
                continue
            distance, speed = self._motion(tick * DT)
            style = gp.launch.rows[i].plan.style
            self._pose(car, slot, distance, speed, style)
            laps = speed * DT / self.length
            movement = min(1, speed / 14)
            st.sample_water(gp.weather, car, speed)
            water = st.water
            if st.compound == WET:
                target = (70, 82, 92)[style] - 14 * water
            else:
                target = (72, 87, 99)[style] - 26 * water
            target = 32 + (target - 32) * movement
            # Weaving works the fitted tyres without the sustained load of a racing lap.
            rate = (0.12, 0.22, 0.36)[style] * laps / LIFE[st.compound]
            st._tyres(car, movement, target, 1 - 0.4 * water, rate, laps, False, gp.climate)
            st.fuel = max(0, st.fuel - laps * (0.28, 0.34, 0.42)[style] * st.fuel_scale)
            st.age += laps
            st.km += speed * DT / 1000
            if tick % 12 == 0:
                st.sample_cycle()
            st.apply(car)
        if not self.active:
            for i, car in enumerate(gp.cars):
                gp.stints[i].set_water(gp.weather.water, 0)
                gp.stints[i].apply(car)
            gp.post("Grid set. Watch the lights.", "team")
