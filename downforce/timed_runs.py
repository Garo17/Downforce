"""Six independent clocks on one circuit for practice and qualifying."""

import math
import random
from collections import deque
from dataclasses import replace

from . import (
    combustion,
    electrical,
    engine_life,
    fuel_delivery,
    hydraulics,
    personnel,
    physiology,
    production,
    psychology,
    steering,
    wheel_loss,
    wheel_recovery,
)
from .aerodynamics import fit_wings
from .allocation import Allocation
from .brake_setup import check_pair as check_brakes
from .brakes import fit_brakes
from .classification import _gate_tiles
from .damage import CORNERS, MODES
from .engine_specs import fit_engines
from .engineering import prepare_grid
from .evolution import Surface
from .gear_setup import GearSetup, fit_gears
from .grand_prix import FIELD, TEAMS, familiarity, starting_order
from .ground_effect import fit_floors
from .incidents import measured_contact
from .neural import DT
from .pack import Pack, grid
from .pressure import valid_setup
from .set_plan import timed_choice
from .spectator_events import SpectatorEvents
from .stint import FUEL_PER_BAR, TYRES, WET, Stint
from .sunlight import Climate
from .suspension import fit_suspensions
from .thermal import fit_cooling, sample
from .timed_checkpoint import NEUTRAL, Journal
from .track import LapTimer
from .weather import Weather, make_forecast


def timing_order(times, seed):
    """Compare best laps at full precision, then next-best laps, then entry order."""

    def key(i):
        # A missing tiebreak lap loses to any valid time, including a slow one.
        return sorted(t for t in times[i] if t is not None) + [math.inf]

    return sorted(starting_order(seed), key=key)


class TimedRun:
    """Launch from staggered slots. Each car must complete its own flying laps.

    All times use the race clock's seconds and an interpolated forward crossing.
    Invalid attempts consume a slot when the car next crosses the line. Finishing
    one car never shortens another car's run.
    """

    def __init__(
        self,
        practice,
        seed,
        qualifying=False,
        laps=3,
        setups=None,
        learned=None,
        human=None,
        *,
        weather="dry",
        reliability="normal",
        field=FIELD,
        teams=TEAMS,
        designs=None,
        hardware=None,
        wings=None,
        team_engine=None,
        era=None,
        ground=None,
        suspension=None,
        brake_setup=None,
        gear_setup=None,
        cooling_setup=None,
        oil_setup=None,
        fuel_setup=None,
        electrical_setup=None,
        hydraulic_setup=None,
        steering_setup=None,
        fitness_setup=None,
        mind_setup=None,
        personnel_setup=None,
        allocation=None,
        surface=None,
        release=None,
        picks=None,
        start_hour=None,
        engines=None,
        training=None,
        world_setup=None,
        delegate=False,
        record=False,
    ):
        if practice.error:
            raise ValueError(practice.error)
        if weather not in ("dry", "rain"):
            raise ValueError("Choose dry or steady rain for a timed run.")
        if human is not None and (qualifying or human not in (0, 1)):
            raise ValueError("Only your team's cars can be driven in practice.")
        if not qualifying and laps not in (1, 3, 5, 10):
            raise ValueError("Choose 1, 3, 5 or 10 flying laps.")
        if reliability not in MODES:
            raise ValueError("Unknown reliability setting")
        self.reliability = reliability
        self.world_setup = world_setup
        self.human = human
        self.seed = seed
        self.qualifying = qualifying
        self.laps = 3 if qualifying else laps
        self.learned = [0] * 6 if learned is None else list(learned)
        if len(self.learned) != 6:
            raise ValueError("Supply practice lap counts for six drivers.")
        self.track = practice.road.track
        from .intervention import for_track

        self.rescue = for_track(self.track)
        self.weather = Weather(self.track, make_forecast(weather, seed, self.laps + 1, practice))
        self.climate = Climate(self.weather, (13 if qualifying else 9) if start_hour is None else start_hour)
        self.surface = surface.copy() if surface is not None else Surface(self.track)
        self.scale = min(1.0, practice.best.pace) if practice.best else 0.76
        self._tiles = _gate_tiles(self.track.gates)
        n = len(self.track.gates)
        self._split = round(n / 3), round(2 * n / 3)
        self._rng = [random.Random(seed ^ (0x196707 + i)) for i in range(6)]
        self._offset = [0.0] * 6
        self._effective = [1.0] * 6
        self._tactics = ["race"] * 6
        self.wheel_obstructions = ()
        self.wheel_pickups = ()
        self.npc_hits = ()

        # Warm-up and reserve fuel are included. Nothing comes out of the GP tank.
        default = (2, 1, 2) if qualifying else (1, 1, 1)
        if self.weather.wet:
            default = (WET, 1, default[2])
        specs = [default, default] if setups is None else list(setups)
        if len(specs) != 2 or any(
            len(s) != 3 or s[0] not in range(len(TYRES)) or not valid_setup(s[1]) or s[2] not in range(3)
            for s in specs
        ):
            raise ValueError("Set compound, pressure and pace for both of your cars.")
        if qualifying or self.weather.wet:
            specs.extend([default] * 4)
        else:
            specs.extend([(1, 1, 1), (2, 1, 1), (1, 0, 1), (0, 1, 1)])
        fuel = math.ceil((self.laps + 1) * 1.25 + 0.5)
        self.stints = [Stint(tyre, fuel, pressure) for tyre, pressure, _ in specs]
        self.pace = [pace for _, _, pace in specs]
        self.allocation = allocation.copy() if allocation is not None else Allocation()
        self._banked = False
        session = "qualifying" if qualifying else "practice"
        picks = [None, None] if picks is None else picks
        if len(picks) != 2:
            raise ValueError("Choose tyres for both cars.")
        held = set()
        for i, stint in enumerate(self.stints):
            code = picks[i] if i < 2 else None
            tyre = timed_choice(self.allocation, i, stint.compound, session, code, self.laps + 1)
            if tyre is None:
                held.add(i)
                continue
            if tyre.compound != stint.compound:
                stint.service(tyre.compound, fuel, stint.setup)
            self.allocation.fit(i, stint, tyre.code, session)

        # Keep the seeded rival order and the same physical spacing on the
        # road. Only the departure slots change, never a driver's lap timer.
        self.release = (0, 0) if release is None else tuple(release)
        if len(self.release) != 2 or any(type(v) is not int or v not in range(3) for v in self.release):
            raise ValueError("Choose Early, Normal or Late for each car.")
        rivals = [i for i in starting_order(seed) if i >= 2]
        if qualifying:
            early, normal, late = (
                [i for i, choice in enumerate(self.release) if choice == slot] for slot in range(3)
            )
            queue = early + rivals[:2] + normal + rivals[2:] + late
        else:
            first = human if human is not None else 0
            queue = [first, 1 - first] + rivals
        slots = grid(self.track)
        self.cars = [slots[queue.index(i)] for i in range(6)]
        self.field, self.teams, self.designs = prepare_grid(self.cars, field, teams, designs)
        self.wings = fit_wings(self.cars, wings)
        production.install(self, hardware)
        self.era = era
        check_brakes(brake_setup)
        self.brake_setup = brake_setup
        self.brake_failures = reliability != "off"
        fit_brakes(self)
        fit_gears(self, gear_setup, reliability)
        fit_cooling(self, cooling_setup, oil_setup)
        self.team_engine = fit_engines(self.cars, team_engine, era, self.world_setup)
        engine_life.install(self, engines, "Qualifying" if qualifying else "Practice", delegate=delegate)
        if era and era.year == 1989:
            for car in self.cars:
                car.estimated_coolant = 85.0
        self.ground = ground
        self.floors = fit_floors(self.cars, ground, era)
        self.suspension = fit_suspensions(self.cars, suspension)
        fuel_delivery.fit(self, fuel_setup)
        electrical.fit(self, electrical_setup)
        hydraulics.fit(self, hydraulic_setup)
        steering.fit(self, steering_setup)
        physiology.fit(self, fitness_setup)
        psychology.fit(self, mind_setup)
        self.personnel = personnel.Crew.read(personnel_setup) if personnel_setup is not None else None
        if self.world_setup:
            from .paddock.world import fit
            fit(self)
        for tyre, car in zip(self.stints, self.cars):
            if car.turbo:
                # Budget for the out lap and qualifying pulls at full boost.
                tyre.fuel = math.ceil(fuel * (1 + FUEL_PER_BAR * car.turbo.spec.boost))
            if self.weather.enabled:
                tyre.sample_water(self.weather, car, 0)
            tyre.apply(car)
        self.best_gears = [None, None]
        self.pack = Pack(
            practice.road, self.cars, [e.skill for e in self.field], variation_seed=seed
        )
        from . import race_learning

        race_learning.install(self, practice, training)
        self.timers = [LapTimer(self.track) for _ in self.cars]
        self.sectors = [[None] * 3 for _ in self.cars]
        self.times = [[] for _ in self.cars]
        self.best = [None] * 6
        self.order = starting_order(seed)
        self.status = ["WAIT"] * 6
        self.reasons = [""] * 6
        self.elapsed = 0.0
        self.spectator_events = SpectatorEvents()
        self.contacts = 0
        self.active = set()
        self._queue = deque(i for i in queue if i not in held)
        for i in held:
            self.status[i] = "STOP"
            self.reasons[i] = "Tyres saved for race"
        nominal = practice.best.lap if practice.best else self.track.length / 25
        self._interval = max(2, min(5, nominal / 8))
        self.late_at = nominal * 1.5
        self._last_line = [0.0] * 6
        self._limit = max(120, 5 * nominal)
        if self._queue:
            self._release()
        self.journal = Journal(self) if record else None

    def restore_grid(self, report):
        """Rebuild the classified grid without driving qualifying a second time."""
        times, status, reasons = report["times"], report["status"], report["reasons"]
        if not self.qualifying or not all(isinstance(a, list) and len(a) == 6 for a in (times, status, reasons)):
            raise ValueError("Invalid qualifying grid.")
        for row, flag, reason in zip(times, status, reasons, strict=True):
            if not (isinstance(row, list) and isinstance(reason, str)
                    and (flag == "DONE" and len(row) == 3 or flag == "STOP" and len(row) < 3)
                    and all(t is None or (type(t) in (float, int) and math.isfinite(t) and t > 0) for t in row)):
                raise ValueError("Invalid qualifying result.")
        self.times, self.status, self.reasons = times, status, reasons
        self.best = [min((t for t in row if t is not None), default=None) for row in times]
        self.order = timing_order(times, self.seed)
        self.active.clear()
        self._queue.clear()

    def finish_sets(self):
        """Return each physical set once. Keep the hot stint intact for the report."""
        if self._banked:
            return
        session = "qualifying" if self.qualifying else "practice"
        for i, stint in enumerate(self.stints):
            if self.allocation.fitted[i] is not None:
                self.allocation.store(i, stint, session)
        for i in range(len(self.cars)):
            engine_life.capture(self, i)
        self._banked = True

    @property
    def done(self):
        return not self._queue and not self.active

    def finish(self):
        """Recall the field from practice without charging incomplete attempts."""
        if self.qualifying:
            return
        for i in (*self.active, *self._queue):
            self.status[i] = "DONE"
        self.active.clear()
        self._queue.clear()
        self.finish_sets()

    def _slot_time(self, i, earliest):
        if self.qualifying and i < 2 and self.release[i] == 2:
            return max(earliest, self.late_at)
        return earliest

    def release_wait(self, i):
        """Estimate the queue without trying to predict gaps in passing traffic."""
        if not self._queue:
            return 0.0
        earliest = max(self.elapsed, self._next_release)
        for driver in self._queue:
            earliest = self._slot_time(driver, earliest)
            if driver == i:
                return earliest - self.elapsed
            earliest += self._interval
        return 0.0

    def _release(self):
        i = self._queue[0]
        slot = self.cars[i]
        # Hold for a stalled car or traffic coming back around on a short circuit.
        for j in self.active:
            c = self.cars[j]
            dx, dy = slot.x - c.x, slot.y - c.y
            along = dx * c.vx + dy * c.vy
            if math.hypot(dx, dy) < (max(10, c.speed * 1.5) if along > 0 else 8):
                return
        self.active.add(self._queue.popleft())
        self.status[i] = "OUT"
        self._last_line[i] = self.elapsed
        if self._queue:
            # If everyone stops, the empty-track rule in step() releases
            # the next car at once, regardless of its scheduled time.
            self._next_release = self._slot_time(self._queue[0], self.elapsed + self._interval)

    def _crossing(self, i, valid):
        timer = self.timers[i]
        if self.status[i] == "OUT":
            # Require a complete out lap. The fraction of the crossing tick
            # already on the clock belongs to the first flying lap.
            if not valid:
                return
            self.status[i] = "FLY"
            timer.best = timer.last = None
            timer.laps = 0
        else:
            lap = timer.last if valid else None
            self.cars[i].mind.lap(valid, valid and (self.best[i] is None or lap < self.best[i]))
            self.times[i].append(lap)
            if valid:
                split = self.sectors[i]
                split[2] = lap - split[0] - split[1]
                if i < 2 and (self.best[i] is None or lap < self.best[i]):
                    car = self.cars[i]
                    self.best_gears[i] = replace(
                        car.gear_setup or GearSetup(), mode=car.clutch.mode, bite=car.clutch.bite
                    )
                self.best[i] = timer.best
                self.order = timing_order(self.times, self.seed)
            else:
                self.sectors[i] = [None] * 3
            if len(self.times[i]) == self.laps:
                self.status[i] = "DONE"
                self.active.remove(i)
        self._last_line[i] = self.elapsed
        scatter = self.field[i].scatter
        self._offset[i] = self._rng[i].uniform(-scatter, scatter)

    def _time(self, i, old):
        c, timer = self.cars[i], self.timers[i]
        new = c.x, c.y
        # Same broad phase as race timing. Still sweep every large displacement.
        if (math.floor(c.x * 0.25), math.floor(c.y * 0.25)) not in self._tiles and math.dist(
            old, new
        ) <= 1:
            if timer.active:
                timer.elapsed += DT
            return
        previous = timer.next_gate
        event = timer.step(old, new, DT, c.road_height)
        if event in ("best", "lap"):
            self._crossing(i, True)
        elif event and not timer.invalid:
            # First passage, restart after an invalid lap, or the finish line
            # itself revealed a missed final gate. Charge the attempt only once.
            self._crossing(i, False)
        elif self.status[i] == "FLY" and not timer.invalid and previous != timer.next_gate:
            end = timer.next_gate or len(timer.gates)
            for j, gate in enumerate(self._split):
                if previous <= gate < end:
                    fraction, _ = timer.gates[gate].crossing(old, new)
                    stamp = timer.elapsed - (1 - fraction) * DT
                    self.sectors[i][j] = stamp - (self.sectors[i][0] if j else 0)

    def _run_pace(self, i):
        car = self.cars[i]
        if car.thermal.protected or car.lube.protected or car.internals.severity >= 0.65:
            return 0
        # On hot asphalt an all-out warm-up can wear through a supersoft
        # shoulder before the last flyer. Keep the booked pace for timed laps.
        if self.qualifying and self.status[i] == "OUT" and self.climate.road >= 35:
            return min(1, self.pace[i])
        return self.pace[i]

    def _orders(self):
        for i in self.active:
            learned = self.learned[i]
            if not self.qualifying:
                learned += self.timers[i].laps
            target = (self.field[i].skill + self._offset[i]) * (0.895, 1.0, 1.034)[self._run_pace(i)]
            self._effective[i] = (
                self.scale
                * (1 - 0.11 * self.cars[i].brakes.coast)
                * self.cars[i].corner_factor
                * self.cars[i].mind.pace_factor
                * (1 - 0.065 * self.cars[i].physio.impairment)
                * min(1.045, target * familiarity(learned) * self.stints[i].pace_factor)
            )
            if self.wheel_obstructions:
                self._effective[i] = min(0.64, self._effective[i])
            self._tactics[i] = "hold" if self.wheel_obstructions else "race"

    def order_driver(self, command, i, value):
        """Apply a command at the current tick, including commands before a save."""
        if self.status[i] in ("DONE", "STOP"):
            return False
        if command == "pace":
            if i == self.human:
                return False
            self.pace[i] = value
        elif command == "shift":
            if self.human != i or i not in self.active:
                return False
            self.cars[i].shift(value)
        elif command == "mode":
            self.cars[i].clutch.mode = value
        elif command == "bite":
            self.cars[i].clutch.bite = value
        elif command == "engine":
            if self.engines is None:
                return False
            engine_life.set_mode(self, i, value)
        elif command in ("mixture", "ignition"):
            if self.engines is None or i not in self.active:
                return False
            combustion.apply_trim(self.engines, self, i, command, value)
        else:
            raise ValueError("Unknown timed session command.")
        if self.journal is not None:
            self.journal.order(self.pack.ticks, command, i, value)
        return True

    def step(self, inputs=NEUTRAL):
        if self.done:
            return
        if self._queue and (not self.active or self.elapsed >= self._next_release):
            self._release()
        if self.journal is not None:
            self.journal.step(inputs if self.human in self.active else NEUTRAL)
        if self.weather.enabled and self.pack.ticks % 30 == 0:
            interval = self.elapsed - self.weather.elapsed
            self.weather.update(self.elapsed)
            self.surface.wash(self.weather, interval)
        if self.pack.ticks % 120 == 0:
            self.climate.update(self.elapsed)
            for car in self.cars:
                car.clutch.ambient = self.climate.ambient
        if self.pack.ticks % 12 == 0:
            if self.weather.enabled:
                for i in self.active:
                    c = self.cars[i]
                    self.stints[i].sample_water(self.weather, c, abs(c.speed))
                    self.stints[i].apply(c)
            self._orders()
        old = {i: (self.cars[i].x, self.cars[i].y) for i in self.active}
        contacts = self.pack.step(
            self.active, self._effective, self._tactics, human=self.human, inputs=inputs, run=self
        )
        self.contacts += len(contacts)
        if self.training is not None:
            from . import race_learning

            race_learning.score(self, self.active, contacts)
        self.elapsed += DT
        if self.reliability != "off":
            for hit in wheel_loss.collide(self.track, self.cars, self.active, self.elapsed, old=old):
                if hit.puncture:
                    self.stints[hit.driver].rubber.risk[CORNERS.index(hit.puncture)] = 1.0
        self.spectator_events.impacts(self.elapsed, self.cars, self.active)
        if self.rescue:
            self.rescue.follow(self.elapsed, tuple((i, self.cars[i]) for i in self.active))
        if self.pack.ticks % 12 == 0:
            for i in old:
                sample(self, i, old, self._run_pace(i), failures=self.reliability != "off")
        for i, xy in old.items():
            self.stints[i].step(
                self.cars[i], self.track, self.pack.drivers[i], self._run_pace(i),
                failures=self.reliability != "off", climate=self.climate,
            )
            if self.weather.enabled:
                self.weather.pass_car(self.cars[i])
            risk = self.stints[i].rubber.risk
            car = self.cars[i]
            if self.reliability != "off" and car.impact and wheel_loss.crash(
                car, measured_contact(car, car.impact), self.elapsed,
                wet=self.stints[i].compound == WET,
            ):
                car.secure_after_crash()
                self.reasons[i] = f"{car.wheel_loss.corner} wheel lost in crash"
                engine_life.capture(self, i, self.reasons[i])
                self.status[i] = "STOP"
                self.active.remove(i)
                continue
            failure = car.internals.failure or car.lube.failure or car.thermal.failure or car.clutch.failure
            if car.ignition:
                failure = failure or car.ignition.failure
            failure = (failure or car.rack.failure or car.hydraulics.failure or car.electrical.failure
                       or car.delivery.failure)
            if car.engine_unit and car.engine_unit.block >= 1:
                failure = failure or "Engine failure"
            if self.reliability != "off" and (car.brakes.failed or failure or car.gear_wear >= 1):
                self.reasons[i] = "Brake failure" if car.brakes.failed else failure or "Gearbox failure"
                engine_life.capture(self, i, self.reasons[i])
                self.status[i] = "STOP"
                self.active.remove(i)
                continue
            if self.reliability != "off" and 1.0 in risk:
                # End this attempt before scoring the lap. Earlier times stand.
                wheel = CORNERS[risk.index(1.0)]
                self.stints[i].pressure.flat(wheel)
                self.stints[i].apply_tread(self.cars[i])
                self.cars[i].puncture = wheel
                self.reasons[i] = f"{wheel} puncture"
                self.status[i] = "STOP"
                self.active.remove(i)
                continue
            self._time(i, xy)
            if i in self.active and (
                self.stints[i].fuel <= 0 or self.elapsed - self._last_line[i] > self._limit
            ):
                self.reasons[i] = "No fuel" if self.stints[i].fuel <= 0 else "Time limit"
                self.status[i] = "STOP"
                self.active.remove(i)
        self.wheel_pickups, self.npc_hits, _ = wheel_recovery.advance(
            self.track, self.cars, self.active, self.elapsed, self.wheel_pickups, self.npc_hits,
            old=old, moving=old,
        )
        self.wheel_obstructions = wheel_recovery.warnings(
            self.track, self.cars, self.elapsed, self.wheel_pickups, self.npc_hits,
        )
        if self.done:
            self.finish_sets()
