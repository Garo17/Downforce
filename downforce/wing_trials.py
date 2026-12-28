"""Matched dry flying laps for the drawing office, using the live neural driver.

Run a fresh car each time. Vary the wing or a single prototype. Fuel and tyres are
held at their reference values so differences in consumption and wear on the
out lap cannot influence the measurement.
"""

from dataclasses import dataclass
from functools import lru_cache
from math import dist, hypot
from pathlib import Path
from time import perf_counter

from .aerodynamics import Wing
from .championship import CALENDAR
from .neural import DT, Driver, Road
from .stint import Stint
from .track import LapTimer, Track
from .vehicle import Car

SAMPLES = 120


@dataclass(frozen=True)
class Measurement:
    """Lap and sector seconds, speeds in km/h. Trace spans the start and finish lines."""

    lap: float
    top: float
    corner: float
    sectors: tuple[float, float, float]
    trace: tuple[float, ...] = ()


@lru_cache(maxsize=3)
def _course(path):
    # Fixed calendar geometry only. Each lap has its own car, clock and controls.
    return _layout(Track(path))


def _layout(track):
    road = Road(track)
    # Use the same 14-metre span as the driver's braking horizon. Mark bends
    # by centreline radius < 180 m, independent of either car's speed or yaw.
    bends = tuple(
        dist(road.tangent[i - 7], road.tangent[(i + 7) % road.n]) > 14 / 180 for i in range(road.n)
    )
    return road, bends


class _Run:
    def __init__(self, course, design, entry, wing, floor):
        self.road, self.bends = course
        self.timer = LapTimer(self.road.track)
        n = len(self.timer.gates)
        self.splits = (round(n / 3), round(2 * n / 3))
        self.stamps = []
        self.car = Car(*self.road.track.spawn)
        design.fit(self.car)
        self.car.wing = wing
        if floor is not None:
            self.car.fit_floor(floor)
        # Standard-pressure softs at a constant 85 C, standard mixture, four units.
        reference = Stint(1, 4)
        reference.temp = 85
        reference.apply(self.car)
        self.driver = Driver(self.road, entry.skill * self.car.corner_factor * reference.pace_factor)
        self.top = self.bend_sum = self.distance = 0.0
        self.bend_ticks = self.ticks = 0
        self.trace = []
        self._last_progress = self._last_speed = 0.0

    def _sample(self, i, speed):
        # Project onto the same one-metre centreline as the neural driver. A
        # quicker run reaches each sample earlier but at the same circuit point.
        x, y = self.road.points[i]
        dx, dy = self.road.tangent[i]
        progress = (i + (self.car.x - x) * dx + (self.car.y - y) * dy) / self.road.n
        progress += round(self._last_progress - progress)  # unwrap at the line
        if self.timer.laps == 2:
            progress = 1.0
        if not self.trace:
            self.trace.append(speed)
        target = len(self.trace) / (SAMPLES - 1)
        if target <= progress and len(self.trace) < SAMPLES:
            fraction = (target - self._last_progress) / (progress - self._last_progress)
            self.trace.append(self._last_speed + fraction * (speed - self._last_speed))
        self._last_progress = progress
        self._last_speed = speed

    def step(self):
        car, timer = self.car, self.timer
        old = car.x, car.y
        car.step(DT, *self.driver.controls(car), self.road.track)
        xy = car.x, car.y
        self.ticks += 1
        self.distance += dist(old, xy)
        if car.contact or self.driver.recoveries or self.ticks * DT > 240:
            raise ValueError("Test interrupted. Try a different wing setting or circuit.")
        before = timer.next_gate
        flying = timer.laps == 1
        event = timer.step(old, xy, DT)
        if timer.invalid or event == "invalid":
            raise ValueError("Test driver missed a checkpoint. Try another setup.")
        if not flying:
            return None
        speed = 3.6 * hypot(car.vx, car.vy)
        self.top = max(self.top, speed)
        i = self.road.nearest(car, self.driver.index)
        self._sample(i, speed)
        if self.bends[i]:
            self.bend_sum += speed
            self.bend_ticks += 1
        if before != timer.next_gate and before in self.splits:
            fraction, _ = timer.gates[before].crossing(old, xy)
            self.stamps.append(timer.elapsed - (1 - fraction) * DT)
        if timer.laps == 2:
            if not self.bend_ticks or len(self.stamps) != 2 or len(self.trace) != SAMPLES:
                raise ValueError("Incomplete test telemetry.")
            a, b = self.stamps
            sectors = (a, b - a, timer.last - b)
            return Measurement(
                timer.last, self.top, self.bend_sum / self.bend_ticks, sectors, tuple(self.trace)
            )
        return None


class Trial:
    """Run reference and candidate laps with the same driver and road."""

    def __init__(self, assets, track_name, design, driver, wing, *, selected=None,
                 reference=None, floor=None, candidate_design=None):
        self.candidate_design = design if candidate_design is None else candidate_design
        if selected is None and track_name not in CALENDAR:
            raise ValueError("Choose a championship circuit for the test.")
        if reference is not None and not isinstance(reference, Wing):
            raise ValueError("Supply a reference wing setup or None.")
        self.track_name = track_name
        self.design, self.driver, self.wing = design, driver, wing
        self.reference, self.floor = reference, floor
        self._course = (
            _layout(selected) if selected is not None else _course(Path(assets) / (track_name + ".png"))
        )
        self._run = _Run(self._course, design, driver, Wing() if reference is None else reference, floor)
        # The legacy names still refer to the first and second measurements.
        self.bare = self.fitted = None
        self.cancelled = False

    @property
    def done(self):
        return self.cancelled or self.fitted is not None

    @property
    def status(self):
        if self.done:
            return "Cancelled" if self.cancelled else "Complete"
        if self.reference is None:
            car = "Wing test" if self.bare else "Bare car"
        else:
            car = "B candidate" if self.bare else "A reference"
        phase = "Flying lap" if self._run.timer.laps else "Out lap"
        return f"{car}  /  {phase}"

    @property
    def progress(self):
        if self.fitted:
            return 1.0
        fraction = self._run.distance / (2 * self._run.road.track.length)
        return (0.5 if self.bare else 0.0) + 0.5 * min(0.999, fraction)

    def cancel(self):
        if not self.done:
            self.cancelled = True

    def run_slice(self, seconds=0.026):
        """Advance whole physics ticks only. The time budget affects drawing, never results."""
        until = perf_counter() + seconds
        while not self.done:
            for _ in range(16):
                result = self._run.step()
                if result is not None:
                    if self.bare is None:
                        self.bare = result
                        self._run = _Run(self._course, self.candidate_design, self.driver, self.wing, self.floor)
                    else:
                        self.fitted = result
                        return True
            if perf_counter() >= until:
                break
        return self.done
