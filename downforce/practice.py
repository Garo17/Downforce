"""Background shakedown and competitive learning before the first session.

Only the worker touches the test cars. The race sheet reads finished results.
"""

from dataclasses import dataclass
from threading import Event, Thread
from time import perf_counter

from .duel import grid
from .neural import DT, Driver, Road, weights
from .route_learning import train_route
from .track import LapTimer


@dataclass(frozen=True)
class Trial:
    pace: float
    lap: float | None
    offroad: int
    contacts: int

    @property
    def clean(self):
        return self.lap is not None and not self.contacts and not self.offroad


class Practice:
    def __init__(self, track):
        grid(track)
        weights()
        self.road = Road(track)
        self.results = ()
        self.best = None
        self.route_policy = None
        self.training_seconds = 0.0
        self.error = ""
        self.done = Event()
        self.cancel = Event()

    def start(self):
        Thread(target=self.run, daemon=True, name="Rival practice").start()

    def run(self):
        try:
            # Tune the speed budget independently for each layout. A quicker
            # run is accepted only if every gate is scored and the car stays
            # on the asphalt. Back off after a failed attempt.
            pace = 1.0
            for _ in range(3):
                if self.cancel.is_set():
                    return
                trial = self._trial(pace)
                self.results += (trial,)
                if trial.clean:
                    if self.best is None or trial.lap < self.best.lap:
                        self.best = trial
                    if len(self.results) >= 2:
                        break
                    pace += 0.055
                elif self.best is not None:
                    break
                else:
                    pace *= 0.84
            if not self.best:
                valid = [r for r in self.results if r.lap is not None]
                self.best = min(valid, key=lambda r: (r.contacts, r.offroad, r.lap), default=None)
            if not self.cancel.is_set():
                started = perf_counter()
                self.route_policy = train_route(self.road, self.cancel)
                self.training_seconds = perf_counter() - started
        except (ValueError, ArithmeticError, OSError) as exc:
            self.error = str(exc)
        finally:
            self.done.set()

    def _trial(self, pace):
        track = self.road.track
        _, car = grid(track)
        # This probe supplies a stable circuit reference for saved forecasts.
        # The six cars in actual practice, qualifying and races use physical clutches.
        car.clutch = car.rack = None
        timer, driver = LapTimer(track), Driver(self.road, pace)
        contacts = offroad = 0
        # Bound work on impractical traces and tracks too large for a quick lap.
        for i in range(min(54000, int(120 * (12 + track.length / 12)))):
            if not i % 64 and self.cancel.is_set():
                break
            old = car.x, car.y
            car.step(DT, *driver.controls(car), track)
            timer.step(old, (car.x, car.y), DT, car.road_height)
            contacts += car.contact
            offroad += track.surface_at(car.x, car.y, car.road_height) != 1
            if timer.laps or timer.invalid or driver.recoveries > 1:
                break
        return Trial(pace, timer.last, offroad, contacts)
