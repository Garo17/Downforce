"""Traffic, timing and classification for a full field of DF-89s at Adelaide."""

from collections import deque
from math import atan2, remainder, sqrt
from typing import NamedTuple

from . import driver_variation, grid_racecraft, wheel_loss, wheel_recovery
from .adelaide_1989 import Car1989
from .adelaide_driver import supports
from .adelaide_lane import CRUISE, DECISION, PitLine
from .driver_gestures import note_contact
from .duel import resolve
from .grid_memory import Memory
from .grid_policy import (
    DECISION_TICKS,
    MAX_DELAY_TICKS,
    REFERENCE_MS,
    Observation,
    Pilot,
)
from .grid_senses import DISCRETE, Field, Sensors
from .incidents import HARD_CRASH_SPEED as CRASH_SPEED
from .incidents import measured_contact
from .neural import DT, Road
from .race_control import Director
from .track import LapTimer

STAGGER = 8
POLE = 5
STEERING_RATE = 2.0
# Rear-impact closing speed in m/s for engine failure.
ENGINE_SPEED = 23.0
STRANDED_TICKS = round(10 / DT)
# Entries are car numbers. Index by number minus seven throughout the simulation.
ENTRIES = (
    9,
    16,
    14,
    8,
    12,
    15,
    18,
    21,
    10,
    17,
    22,
    23,
    11,
    7,
    24,
    13,
    26,
    20,
    19,
    28,
    29,
    25,
    30,
    31,
    27,
    32,
)
SIZE = len(ENTRIES)


def grid(track, entries=None, *, steering_rate=STEERING_RATE):
    """Place two staggered columns along the pit straight, in starting order."""
    if not supports(track):
        raise ValueError("Select the clockwise 1995 Adelaide circuit")
    cars = []
    for slot, number in enumerate(ENTRIES if entries is None else entries):
        i = -POLE - STAGGER * slot
        x, y = track.route[i]
        ax, ay = track.route[i - 3]
        bx, by = track.route[i + 3]
        dx, dy = bx - ax, by - ay
        lane = (2.0 if slot % 2 else -2.0) / (dx * dx + dy * dy) ** 0.5
        car = Car1989(x - lane * dy, y + lane * dx, atan2(dy, dx), number=number)
        car.steering_rate_scale = steering_rate
        cars.append(car)
    return cars


class Pass(NamedTuple):
    time: float
    driver: int
    rival: int
    distance: float


class GridRace:
    """Green lights to last finisher. Each call advances all cars by 1/120 s."""

    def __init__(
        self, track, laps=3, *, observation_ms=None, personal=True,
        recurrent=None, entries=None, reinforced=True, steering_rate=STEERING_RATE,
        variation_seed=None,
    ):
        entries = ENTRIES if entries is None else tuple(entries)
        if sorted(entries) != sorted(ENTRIES):
            raise ValueError("Expected one starting slot for every DF-89 entry")
        if observation_ms not in (None, 0, REFERENCE_MS):
            raise ValueError("Use per-driver delays or a 0 or 100 ms reference run")
        self.observation_ms = observation_ms
        self.personal = personal
        self._history = deque(maxlen=1 + MAX_DELAY_TICKS)
        self.fields = self._observations = None
        self.track, self.laps = track, laps
        self.road = Road(track)
        if recurrent is None:
            recurrent = personal and observation_ms != 0
        self.memory = Memory(reinforced=reinforced) if recurrent else None
        self.sensors = Sensors(self.road) if recurrent else None
        self.distance = self.road.n
        self.order = [number - 7 for number in entries]
        starts = [self.order.index(i) for i in range(SIZE)]
        self.steering_rate = steering_rate
        slots = grid(track, entries, steering_rate=steering_rate)
        self.cars = [slots[pos] for pos in starts]
        self.progress = [-POLE - pos * STAGGER for pos in starts]
        self.indices = [s % self.distance for s in self.progress]
        self.pilots = [
            Pilot(
                self.road, i, observation_ms=observation_ms, personal=personal,
                variation_seed=driver_variation.driver_seed(variation_seed, i),
            )
            for i in range(SIZE)
        ]
        self.timers = [LapTimer(track) for _ in self.cars]
        self.finish = [None] * SIZE
        # Keep all entry arrays indexed by car number. Finishers drive on.
        self.active = tuple(range(SIZE))
        self.retired = set()
        self.crashes = set()
        self.retired_at = {}
        self.pit_returns = set()
        self.pit_disqualifications = set()
        self.pit_line = PitLine(track)
        self.wall_calls = {}
        self.reasons = [None] * SIZE
        self._marker = self.progress.copy()
        self._moved = [0] * SIZE
        self.winner = None
        self.finished = False
        self.ticks = self.contacts = self.invalid = 0
        self.elapsed = 0.0
        self.wheel_pickups = ()
        self.npc_hits = ()
        self.passes = []
        self._ahead = [set(self.order[:pos]) for pos in starts]
        self._last_hit = {}
        self.duels = {}
        self.director = Director(SIZE)

    def _observe(self, decision):
        road = self.road
        # Intermediate samples are for the drivers only. Keep timing and
        # progress checks on the original decision clock.
        progress = self.progress if decision else self.progress.copy()
        for k in self.active:
            car = self.cars[k]
            i = road.nearest(car, self.indices[k])
            x, y = road.points[i]
            dx, dy = road.tangent[i]
            s = i + dx * (car.x - x) + dy * (car.y - y)
            progress[k] += remainder(s - progress[k], road.n)
            if not decision:
                continue
            self.indices[k] = i
            # A car can be wedged against a barrier with spinning wheels.
            # Require a car length of net progress to reset the rescue clock.
            if self.progress[k] >= self._marker[k] + 4.6:
                self._marker[k] = self.progress[k]
                self._moved[k] = self.ticks
        self._history.appendleft(self._snapshot(progress))

    def _rank(self, i):
        if self.finish[i] is not None:
            return 0, self.finish[i]
        if self.reasons[i] == "Disqualified":
            return 3, -self.progress[i]
        return (2 if i in self.retired else 1), -self.progress[i]

    def _standings(self):
        """Keep restricted drivers in order while still classifying DNFs and finishers."""
        held = self.director.restricted
        if self.director.queue:
            # Stable sort only the classifications during a full-course hold.
            self.order.sort(key=lambda i: (1, 0) if i in self.active and self.finish[i] is None else self._rank(i))
        elif held:
            waiting = [i for i in self.order if i in held and i in self.active and self.finish[i] is None]
            self.order.sort(key=self._rank)
            slots = [k for k, i in enumerate(self.order) if i in waiting]
            for k, driver in zip(slots, waiting, strict=True):
                self.order[k] = driver
        else:
            self.order.sort(key=self._rank)

    def retire(self, i, reason):
        """Freeze the result and free the car's lane without awarding a pass."""
        if i not in self.active or self.finish[i] is not None:
            return
        self.retired.add(i)
        self.retired_at[i] = self.elapsed
        self.reasons[i] = reason
        self.director.black_flags.pop(i, None)
        self.pit_returns.discard(i)
        self.active = tuple(j for j in self.active if j != i)
        self._ahead[i].clear()
        for j in self.active:
            self._ahead[j].discard(i)
        self._release_duel(i)
        car = self.cars[i]
        if car.impact and car.impact.speed >= CRASH_SPEED:
            car.secure_after_crash()
        else:
            car.vx = car.vy = car.yaw_rate = 0.0
        self._standings()
        self.finished = all(self.finish[j] is not None for j in self.active)

    def _release_duel(self, i):
        for attacker, leader in tuple(self.duels.items()):
            if i in (attacker, leader):
                del self.duels[attacker]
                self.pilots[attacker].mode = None
                self.pilots[attacker].lane = self.pilots[leader].lane = 0

    def _return_to_pits(self, i):
        car = self.cars[i]
        along, lateral = self.pit_line.project(car)
        # Each car has room to park clear of the pit lane and the other cars.
        box = -172 + 6 * i
        speed = max(0, car.vx * self.pit_line.dx + car.vy * self.pit_line.dy)
        target = 0 if self.director.stopped else min(CRUISE, sqrt(16 * max(0, box - along)))
        for other in self.pit_returns - {i}:
            ahead, _ = self.pit_line.project(self.cars[other])
            if 0 < ahead - along < 35:
                target = min(target, sqrt(16 * max(0, ahead - along - 6)))
        speed = max(speed - 8 * DT, min(target, speed + 8 * DT))
        station = min(box, along + speed * DT)
        offset = self.pit_line.approach_offset(station, along, lateral, box)
        self.pit_line.move(car, station, offset)
        if station >= box:
            self.pit_disqualifications.add(i)
            self.retire(i, "Disqualified")

    def _classify(self):
        self._standings()
        # A nose ahead changes live timing. Record only passes clear by a car length.
        for i, ahead in enumerate(self._ahead):
            if self.finish[i] is not None or i in self.pit_returns:
                continue
            for j in tuple(ahead):
                if (
                    self.finish[j] is None
                    and j not in self.pit_returns
                    and i not in self.director.restricted
                    and j not in self.director.restricted
                    and self.progress[i] - self.progress[j] >= 4.6
                ):
                    self.passes.append(Pass(self.elapsed, i, j, self.progress[i]))
                    ahead.remove(j)
                    self._ahead[j].add(i)

    def _snapshot(self, progress):
        return tuple(map(Observation.capture, self.cars, progress, self.pilots))

    def snapshot_at(self, ticks_ago):
        """Before green the field was stationary. Hold the initial positions."""
        return self._history[min(ticks_ago, len(self._history) - 1)]

    def _read_fields(self):
        # Sort traffic once for each distinct observation time, excluding DNFs.
        ages = [min(p.delay_ticks, self.ticks) for p in self.pilots]
        racing = self.racing
        fields = {age: Field(self.snapshot_at(age), racing, self.distance) for age in set(ages)}
        self.fields = tuple(fields[age] for age in ages)
        self._observations = tuple(view.cars[i] for i, view in enumerate(self.fields))

    @property
    def observations(self):
        """Each driver's own delayed observation at their last decision."""
        return self._observations or self._snapshot(self.progress)

    @property
    def racing(self):
        return tuple(i for i in self.active if i not in self.pit_returns) if self.pit_returns else self.active

    def _traffic(self):
        """Use each driver's view, then arbitrate simultaneous lane requests."""
        n = self.distance
        pilots = self.pilots
        racing = self.racing
        if len(racing) < 2:
            for i in racing:
                pilots[i].check = pilots[i].queue = 0.0
                pilots[i].closing_risk = False
            return
        fields = self.fields or (Field(self.observations, racing, n),) * SIZE
        # Break ties in track order from the oldest view available to everyone.
        order = fields[max(racing, key=lambda i: pilots[i].delay_ticks)].order
        lift = [0.0] * SIZE
        restricted = self.director.restricted

        def hold(i, j, observer):
            s = fields[observer].s
            gap = remainder(s[j] - s[i], n)
            (perceived,) = driver_variation.vary(
                pilots[observer].variation_seed, self.ticks, "traffic", (gap,)
            )
            keep, inside, outside = grid_racecraft.hold(
                (s[i] + gap / 2) % n, perceived, pilots[i].mode
            )
            return gap, perceived, keep, inside if observer == i else outside

        for i, j in tuple(self.duels.items()):
            attacker = pilots[i]
            # Each driver judges their own lift. Keep the lanes separate
            # until both drivers have seen the manoeuvre end.
            gap, perceived, keep, lift[i] = hold(i, j, i)
            other_gap, _, other_keep, lift[j] = hold(i, j, j)
            keep = keep or other_keep
            if i in restricted or j in restricted:
                # The driver behind yields. Remain in separate lanes until
                # the two cars are safely clear of one another.
                keep = min(abs(gap), abs(other_gap)) < 9.5
                lift[i] = lift[j] = 0
            elif attacker.ticks < attacker.yield_until or (
                perceived >= 0 and attacker.intent and attacker.intent.abandon > 0.5
            ):
                # The previous decision can cancel a run. Keep the separate
                # lanes until clear and allow a short pause before retrying.
                attacker.yield_until = attacker.ticks + round(0.4 / DT)
                keep = min(abs(gap), abs(other_gap)) < 9.5
                lift[i], lift[j] = (0.23 if gap > -4.6 else 0), 0
            if not keep:
                pilots[i].lane = pilots[j].lane = 0
                pilots[i].mode = None
                del self.duels[i]

        inputs = []
        for i in order:
            view = fields[i]
            s, cars, j = view.s, view.cars, view.ahead[i]
            gap = (s[j] - s[i]) % n
            inputs.append(
                pilots[i].challenge_inputs(
                    (s[i] + gap / 2) % n,
                    pilots[i].challenge_gap(gap),
                    cars[i].speed - cars[j].speed,
                    (s[view.ahead[j]] - s[j]) % n,
                )
            )
        modes = grid_racecraft.challenges(inputs)
        for i, mode in zip(order, modes):
            j = fields[i].ahead[i]
            if (
                mode
                and pilots[i].ticks >= pilots[i].yield_until
                and not pilots[i].lane
                and not pilots[j].lane
                and i not in restricted
                and j not in restricted
            ):
                self.duels[i] = j
                pilots[i].mode = mode
                pilots[i].lane, pilots[j].lane = 1, -1
        for i in order:
            view = fields[i]
            s, cars, j = view.s, view.cars, view.ahead[i]
            # Look past a car in the opposite lane at the queue ahead.
            if pilots[i].lane * pilots[j].lane < 0:
                j = view.ahead[j]
                if j == i:
                    pilots[i].check, pilots[i].queue = lift[i], 0.0
                    pilots[i].closing_risk = False
                    continue
            pilots[i].observe_traffic(
                s[i], (s[j] - s[i]) % n, cars[i], cars[j], lift[i]
            )

    def _collisions(self):
        # Sweep in world space so a car leaving its line still collides.
        touching = set()
        world = sorted(self.active, key=lambda i: self.cars[i].x)
        for pos, i in enumerate(world):
            car = self.cars[i]
            for j in world[pos + 1 :]:
                other = self.cars[j]
                if other.x - car.x > 5.2:
                    break
                if abs(car.y - other.y) <= 5.2 and resolve(self.track, car, other):
                    touching.update((i, j))
                    pair = min(i, j), max(i, j)
                    if self.elapsed - self._last_hit.get(pair, -1) > 0.35:
                        self.contacts += 1
                        note_contact(car, self.elapsed)
                        note_contact(other, self.elapsed)
                    self._last_hit[pair] = self.elapsed
        return touching

    def step(self, *, dispatch=None):
        if self.finished:
            return
        self.director.advance(self)
        # Sample at 120 Hz before anyone acts, but still decide at 30 Hz.
        decision = self.ticks % DECISION_TICKS == 0
        self._observe(decision)
        if decision:
            self.director.plan(self)
            self._classify()
            self._read_fields()
            self._traffic()
            if self.memory is not None:
                field = self.observations
                racing = self.racing
                rows = self.sensors.read(field, self.pilots, racing, fields=self.fields)
                for i in racing:
                    rows[i] = driver_variation.vary(
                        self.pilots[i].variation_seed, self.ticks, "memory", rows[i], fixed=DISCRETE
                    )
                plans = self.memory.step(rows, racing)
                for i in racing:
                    self.pilots[i].anticipate(plans[i], field[i].speed)
        observations = self.observations
        self.ticks += 1
        self.elapsed = self.ticks * DT
        old = [(c.x, c.y) for c in self.cars]
        moving = self.active
        for i in self.active:
            pilot, car = self.pilots[i], self.cars[i]
            if i in self.pit_returns:
                self._return_to_pits(i)
            else:
                car.step(DT, *pilot.controls(car, observations[i]), self.track)
        touching = self._collisions() or set()
        for hit in wheel_loss.collide(self.track, self.cars, self.active, self.elapsed, old=old):
            touching.add(hit.driver)
            car = self.cars[hit.driver]
            if car.puncture is None:
                car.puncture = hit.puncture
        # Finishers keep driving, but freeze their individual timing at the flag.
        for i in self.active:
            if self.finish[i] is not None:
                continue
            car = self.cars[i]
            if car.impact and car.impact.speed >= CRASH_SPEED:
                wheel_loss.crash(car, measured_contact(car, car.impact), self.elapsed)
                engine = car.impact.end == "rear" and car.impact.speed >= ENGINE_SPEED
                self.crashes.add(i)
                self.retire(i, "Engine failure" if engine else "Accident")
                continue
            if i in self.pit_returns:
                continue
            timer = self.timers[i]
            position = car.x, car.y
            started = timer.active
            event = timer.step(old[i], position, DT, car.road_height)
            if event == "invalid":
                self.invalid += 1
            already_flagged = i in self.director.black_flags
            self.director.review(
                self, i, old[i], position, self.road.tangent[self.indices[i]],
                contact=i in touching or car.contact, missed_checkpoint=timer.missed_checkpoint,
            )
            if i in self.director.black_flags and self._black_flag_step(i, old[i], position, started and already_flagged):
                continue
            if timer.laps == self.laps:
                self.finish[i] = self.elapsed - timer.elapsed
                self._classify()
                self.winner = self.order[0]
                self.finished = all(self.finish[j] is not None for j in self.active)
            elif self.director.stopped:
                self._moved[i] = self.ticks
            elif self.ticks - self._moved[i] >= STRANDED_TICKS:
                self.retire(i, "Stranded")
        from .recovery import cleanup_bodies, recall_cleanup

        self.wheel_pickups, self.npc_hits, strikes = wheel_recovery.advance(
            self.track, self.cars, self.active, self.elapsed, self.wheel_pickups, self.npc_hits,
            old=old, moving=moving, other_workers=cleanup_bodies(self.track, dispatch, self.elapsed),
        )
        recall_cleanup(dispatch, strikes, self.elapsed)

    def _black_flag_step(self, i, old, position, started):
        control = self.director
        crossing = self.track.gates[0].crossing(old, position)
        if started and crossing and crossing[1] and not control.stopped:
            control.black_flags[i] -= 1
        if self.timers[i].laps == self.laps or not control.black_flags[i]:
            self.retire(i, "Disqualified")
            return True
        if not control.stopped and self.indices[i] > self.distance + DECISION - 10:
            previous, _ = self.pit_line.project_xy(*old)
            along, _ = self.pit_line.project(self.cars[i])
            if previous < DECISION <= along:
                self.pit_returns.add(i)
                self._release_duel(i)
        return False
