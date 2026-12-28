"""Stint plans, fuel rules and pit-lane timing."""

import math
from dataclasses import dataclass, replace

from . import production, set_plan, tyre_staging, wheel_jam
from .classification import DT
from .damage import (
    CORNERS,
    ENGINE_JOBS,
    REPAIR_TIME,
    WING_JOBS,
    fitted_wings,
    repair_time,
    valid_work,
)
from .internals import CRITICAL
from .pressure import valid_setup
from .stint import CAPACITY, TYRES, WET, Stint, burn_rate, race_fuel

ENTRY = 4.0
EXIT = 4.0
MAX_STOPS = 4


@dataclass
class Stop:
    """Lap 0 is the grid. Fuel is the desired load, never an amount to dump."""

    lap: int
    compound: int | None
    fuel: int
    setup: int | tuple[float, float, float, float] = 1
    repairs: tuple[str, ...] = ()
    set_id: str | None = None


def plan(laps, kind=0, turbo=None):
    """Suggested splits. At 50 laps these include the two original trial plans."""
    if kind == 0:
        lengths = [25] * (laps // 25) + ([laps % 25] if laps % 25 else [])
        tyres = [0] * len(lengths)
    elif kind == 1:
        lengths = [20] * (laps // 20) + ([laps % 20] if laps % 20 else [])
        tyres = [1] * len(lengths)
        if lengths[-1] <= 10 and len(lengths) > 1:
            tyres[-1] = 2
    else:
        # An attack on short races or five sprints in a 50-lap race.
        lengths = [10] * (laps // 10) + ([laps % 10] if laps % 10 else [])
        tyres = [2] * len(lengths)
    result = []
    start = 0
    for length, rubber in zip(lengths, tyres):
        result.append(Stop(start, rubber, load_for(length, turbo=turbo)))
        start += length
    return result


def load_for(length, mixture=1, turbo=None, *, spec_fuel=1.0):
    return min(CAPACITY, math.ceil(length * burn_rate(1, mixture, turbo) * spec_fuel * 1.07 + 0.6))


def weather_plan(laps, forecast, car=0, turbo=None):
    """Estimate the crossing laps, allowing for slower wet laps and pit losses."""
    windows = [(0, forecast.wet_start)]
    for t, arriving in forecast.events:
        delay = (8 if arriving else 51) / forecast.rate
        estimate = (t + delay) / (forecast.lap_seconds * (1.02 if arriving else 1.07))
        stop = max(1, round(estimate) + (car % 2) * (1 if arriving else -1))
        if stop < laps - 1 and stop > windows[-1][0] and (arriving or laps - stop >= 3):
            windows.append((stop, arriving))
    stops = []
    for k, (start, wet) in enumerate(windows):
        end = windows[k + 1][0] if k + 1 < len(windows) else laps
        # Even splits avoid a single short stint at the end of a long shower.
        cap = (20 if car % 2 else 21) if wet else (20 if car % 2 else 25)
        count = math.ceil((end - start) / cap)
        for j in range(count):
            a = start + round((end - start) * j / count) + (car % 2 if j else 0)
            b = start + round((end - start) * (j + 1) / count) + (car % 2 if j + 1 < count else 0)
            compound = WET if wet else 2 if b - a <= 10 else 1 if b - a <= 20 else 0
            stops.append(Stop(a, compound, load_for(b - a, turbo=turbo)))
    return stops


def one_tank(rows):
    """Fill on the grid only. Subsequent calls retain their tyre and repair work."""
    return [replace(s, fuel=CAPACITY if s.lap == 0 else 0) for s in rows]


def suggestions(laps, forecast=None, turbo=None, era=None):
    if era:
        turbo = era.engines[0].turbo
    if forecast and (forecast.wet_start or (forecast.events and laps >= 6)):
        rows = [weather_plan(laps, forecast, i, turbo) for i in range(2)]
    else:
        # Give the second car a different window, particularly for long races.
        rows = [plan(laps, 2 if laps <= 10 else 0, turbo), plan(laps, 1, turbo)]
    return [one_tank(r) for r in rows] if race_fuel(era, laps, turbo) else rows


def service_time(compound, added):
    # Changing four wheels and pumping fuel sequentially in a shared stall.
    return 1.5 + (5.5 if compound is not None else 0) + max(0, added) * 0.19


def tyre_seconds(compound, refuelling):
    """For both pit cameras, divide crew setup time between scheduled tasks."""
    if compound is None:
        return 0.0
    return service_time(compound, 0) - (service_time(None, 0) / 2 if refuelling else 0)


@dataclass
class Receipt:
    lap: int
    compound: int | None
    added: float
    wait: float
    loss: float
    fuel: float
    wear: float
    repairs: tuple[str, ...] = ()
    repair_seconds: float = 0.0
    tyre_wait: float = 0.0
    wrong_car: bool = False
    intended_tyres: tuple[int, str] | None = None
    set_id: str | None = None
    jam: wheel_jam.Jam | None = None


@dataclass
class Visit:
    stop: Stop
    arrived: float
    wait: float
    service: float
    added: float
    wear: float
    old_compound: int
    old_fuel: float
    phase: str = "in"
    progress: float = 0.0
    remaining: float = ENTRY
    fitted: bool = False
    repair_seconds: float = 0.0
    old_puncture: str | None = None
    black_flag: bool = False
    tyre_wait: float = 0.0
    wrong_car: bool = False
    intended_tyres: tuple[int, str] | None = None
    jam: wheel_jam.Jam | None = None


class PitLane:
    """One crew per constructor. Guided stops use the circuit's mapped lane.
    Other circuits branch virtually at the timing line. Both keep race time.
    """

    def __init__(self, gp, plans, mixes):
        self.gp = gp
        self.route = None
        # A custom grid/direction need not cross Victoria Park on the pit lap.
        if (getattr(gp.track, "adelaide", False) and not gp.track.reverse
                and gp.track.route[0] == tuple(gp.track._base[0])):
            from .adelaide_lane import PitRoute

            self.route = PitRoute(gp)
        self.plans = []
        self.visits = [None] * 6
        self.preparations = [None] * 6
        self.tyre_mismatches = [None] * 6
        self.history = [[] for _ in range(6)]
        self.free = [0.0] * 3
        self.fuel_warning = [0] * 6
        self.wear_warning = [0] * 6
        self.rubber_warning = [0, 0]
        self.pressure_warning = [0, 0]
        self.stack_warning = [False] * 6
        self.stints = []
        fc = gp.weather.forecast
        era = getattr(gp, "era", None)
        turbo = gp.cars[0].turbo
        team = plans if plans is not None else suggestions(gp.laps, fc, turbo.spec if turbo else None, era)
        for i, car in enumerate(gp.cars):
            spec = car.turbo.spec if car.turbo else None
            allowance = race_fuel(era, gp.laps, spec)
            rows = team[i] if i < 2 else plan(gp.laps, (1, 0, 0, 1)[i - 2], spec)
            if i >= 2 and fc.wet_start:
                rows = weather_plan(gp.laps, fc, i, spec)
            if allowance:
                rows = one_tank(rows)
            if any(not valid_setup(row.setup) for row in rows):
                raise ValueError("Unknown tyre pressure.")
            start = rows[0]
            if start.compound not in range(len(TYRES)):
                raise ValueError("Choose a grid compound.")
            if i < 2:
                fitted = set_plan.validate(gp.allocation, i, rows, gp.laps)[0]
            else:
                length = rows[1].lap if len(rows) > 1 else gp.laps
                fitted = gp.allocation.choose(i, start.compound, "race", laps=length)
                if fitted is None:
                    fitted = set_plan.alternative(gp.allocation, i, start.compound, length, fc.wet_start)
                    if fitted is None:
                        raise ValueError("No serviceable tyres for the grid.")
            mix = mixes[i] if i < 2 and mixes else 1
            stint = Stint(fitted.compound, start.fuel, start.setup, mix, allowance=allowance,
                          tyre_supplier=getattr(car, "tyre_supplier", None))
            gp.allocation.fit(i, stint, fitted.code, "race")
            stint.sample_water(gp.weather, car, 0)
            stint.apply(car)
            self.stints.append(stint)
            self.plans.append([replace(s) for s in rows[1:]])

    def next_lap(self, i):
        return self.gp.race.timers[i].laps + 1

    def crew_view(self, i):
        """Stay on the circuit camera during the physical approach and exit."""
        visit = self.visits[i]
        if visit and (visit.black_flag or i in self.gp.black_flag_returns):
            return None
        return visit if not self.route or (visit and visit.phase in ("queue", "service")) else None

    def to_line(self, i):
        gp = self.gp
        completed = gp.race.timers[i].laps
        return max(0, (completed + 1) - gp.race.distance[i] / gp.track.length)

    def target(self, i):
        return self.plans[i][0].lap if self.plans[i] else self.gp.laps

    def need(self, i, lap=None):
        """Distance to a crossing, defaulting to the next legal chance to refuel."""
        if lap is None and self.stints[i].allowance:
            lap = self.gp.laps
        return self.to_line(i) + (self.target(i) if lap is None else lap) - self.next_lap(i)

    def short(self, i):
        """Check rival fuel at standard pace, independently of a current lift."""
        s = self.stints[i]
        turbo = self.gp.cars[i].turbo
        demand = burn_rate(1, 1, turbo.spec if turbo else None)
        return s.fuel < self.need(i) * 1.035 * demand * s.fuel_scale * s.spec_fuel

    def mix(self, i, mode):
        if i in (0, 1) and i in self.gp.race.active and mode in (0, 1, 2):
            self.stints[i].mixture = mode
            self.stints[i].apply(self.gp.cars[i])
            self.fuel_warning[i] = 0

    def schedule(self, i, stops):
        if i not in (0, 1) or i not in self.gp.race.active or self.visits[i]:
            return
        if len(stops) > MAX_STOPS:
            raise ValueError("Too many stops in this plan.")
        last = self.next_lap(i) - 1
        for stop in stops:
            if "Steering servo" in stop.repairs and not self.gp.cars[i].rack.powered:
                raise ValueError("This car uses manual steering.")
            if "Hydraulic pump" in stop.repairs and not self.gp.cars[i].hydraulics.powered:
                raise ValueError("This car uses pedal cylinders.")
            if not valid_work(stop.repairs):
                raise ValueError("Unknown, repeated or overlapping repair.")
            if set(WING_JOBS).intersection(stop.repairs).difference(fitted_wings(self.gp.cars[i].wing)):
                raise ValueError("This car does not have that wing fitted.")
            if stop.compound not in (None, 0, 1, 2, WET) or not valid_setup(stop.setup):
                raise ValueError("Unknown tyre compound or pressure.")
            if not last < stop.lap < self.gp.laps or not 0 <= stop.fuel <= CAPACITY:
                raise ValueError("Choose a future stop before the finish.")
            last = stop.lap
        set_plan.validate(self.gp.allocation, i, stops, self.gp.laps)
        self.plans[i] = one_tank(stops) if self.stints[i].allowance else [replace(s) for s in stops]
        if self.route and stops and stops[0].lap == self.next_lap(i):
            from .adelaide_lane import DECISION

            if self.to_line(i) * self.gp.track.length <= -DECISION:
                # A late call cannot make the driver cut through the divider.
                rows = self.plans[i]
                if stops[0].lap + 1 < (rows[1].lap if len(rows) > 1 else self.gp.laps):
                    rows[0].lap += 1
                else:
                    rows.pop(0)
                self.gp.post(f"{i + 7:02}  Past pit entry, staying out this lap", "pit")
                return
        self.fuel_warning[i] = 0
        self.wear_warning[i] = 0
        self.gp.post(
            f"{i + 7:02}  " + (f"Box on lap {stops[0].lap}" if stops else "Staying out"),
            "team",
        )
        if stops and self.plans[1 - i] and stops[0].lap == self.target(1 - i):
            self.gp.post("Both cars due, crew may queue", "pit")

    def tyre_choice(self, i, stop, later):
        gp, stock = self.gp, self.gp.allocation
        tyre = set_plan.project(stock, i, [stop, *later], gp.laps)[0]
        if (i >= 2 or gp.intel and gp.intel.delegate) and (tyre is None or tyre.life < 0.20):
            distance = (later[0].lap if later else gp.laps) - stop.lap
            tyre = set_plan.alternative(stock, i, stop.compound, distance, stop.compound == WET)
        return tyre

    def resolve_tyres(self, i, box):
        """Apply the player's response to a reported wrong-set release."""
        if i not in (0, 1) or self.tyre_mismatches[i] is None:
            return "No wrong-set decision pending."
        mismatch = self.tyre_mismatches[i]
        if not box:
            self.tyre_mismatches[i] = None
            self.gp.post(f"{7 + i:02}  Staying out on {TYRES[mismatch.actual_compound]}", "team")
            return "Staying out on the fitted set."
        if (self.visits[i] or i not in self.gp.race.active or i in self.gp.black_flags
                or self.gp.race.winner is not None):
            return "Car unavailable for a new pit call."
        lap = self.next_lap(i)
        if self.route:
            from .adelaide_lane import DECISION

            if self.to_line(i) * self.gp.track.length <= -DECISION:
                lap += 1
        if lap >= self.gp.laps:
            return "Pit entry is closed before the finish."
        rows = self.plans[i][:]
        existing = next((j for j, stop in enumerate(rows) if stop.lap == lap), None)
        compound, code = mismatch.intended_compound, mismatch.intended_set_id
        if existing is None:
            rows.append(Stop(lap, compound, 0, self.stints[i].setup, set_id=code))
            rows.sort(key=lambda stop: stop.lap)
        else:
            rows[existing] = replace(rows[existing], compound=compound, set_id=code)
        try:
            self.schedule(i, rows)
        except ValueError as exc:
            return str(exc)
        self.tyre_mismatches[i] = None
        return f"Box on lap {lap} for {TYRES[compound]} {code}."

    def resolve_wheel_jam(self, i, keep):
        """Choose the backup or retain the secured set before any wheel comes off."""
        gp = self.gp
        visit = self.visits[i] if i in (0, 1) else None
        if not visit or not visit.jam or not visit.jam.pending or visit.fitted:
            return False, "No jammed wheel decision pending."
        if not keep and not wheel_jam.safe_to_release(gp, i):
            return False, "Current wheels or tyres are unsafe. Finish the change."
        jam = visit.jam
        jam.pending = False
        if keep:
            jam.decision = "keep"
            return True, "Crew sent for the backup gun."
        jam.decision = "release"
        report = gp.crews[i // 2].latest(i)
        wheel_end = (report.service - report.delay) * (
            visit.repair_seconds + tyre_seconds(visit.stop.compound, visit.added > 0)
        ) / report.base
        jam.skipped = wheel_end - report.trigger + report.delay - wheel_jam.RETRY - wheel_jam.SECURE
        report.skipped = jam.skipped
        visit.remaining = max(0.0, visit.remaining - jam.skipped)
        tyre_staging.cancel(self, i, gp.race.elapsed)
        self._shorten_booking(i, report.start + report.service, jam.skipped)
        gp.post(f"{7 + i:02}  Retaining current tyres after the wheel check", "pit")
        return True, "Release after the wheel check and any fuel work."

    def _shorten_booking(self, i, previous_end, saved):
        """Give the queued teammate the earlier box time without skipping trolley prep."""
        gp = self.gp
        team = i // 2
        other = i ^ 1
        following = self.visits[other]
        if not following:
            self.free[team] -= saved
            return
        if following.phase not in ("in", "queue") or not following.wait:
            return
        entry = self.route.entry_time(other) if self.route else ENTRY
        arrival = following.arrived + entry
        wait = max(0.0, previous_end - saved - arrival)
        now = gp.race.elapsed
        if self.route and (wait or arrival <= now):
            wait = max(wait, now - arrival) + 2
        following.wait = min(following.wait, wait)
        start = arrival + following.wait
        prepared = self.preparations[other]
        following.tyre_wait = max(0.0, prepared.ready_at - start) if prepared and following.stop.set_id else 0.0
        report = gp.crews[team].latest(other)
        if report and not following.black_flag and report.lap == following.stop.lap:
            report.wait = following.wait
            report.start = start + following.tyre_wait
        self.free[team] = start + following.tyre_wait + following.service

    def _arrive(self, i, stop, *, wrong_car=False):
        gp = self.gp
        # Lock the physical set at pit entry, before calculating service
        # time. An unplanned stop must not manufacture another set of wets.
        if stop.compound is not None:
            tyre = self.tyre_choice(i, stop, self.plans[i])
            if tyre is None:
                stop = replace(stop, compound=None, set_id=None)
                gp.post(f"{7 + i:02}  No spare available, keeping tyres", "alert")
            else:
                stop = replace(stop, compound=tyre.compound, set_id=tyre.code)
        # Lock at the fork on a mapped lane, at the line on virtual circuits.
        t = gp.race.elapsed if self.route else gp.race.elapsed - gp.race.timers[i].elapsed
        entry = self.route.entry_time(i) if self.route else ENTRY
        st = self.stints[i]
        if st.allowance:
            stop = replace(stop, fuel=0)
        added = max(0, stop.fuel - st.fuel)
        extra = repair_time(stop.repairs)
        duration = service_time(stop.compound, added) + extra
        wait = max(0, self.free[i // 2] - (t + entry))
        if self.route and wait:
            wait += 2  # roll from the queue line into the garage bay
        prep = tyre_staging.prepare(self, i, stop, gp.race.elapsed)
        intended_tyres = None
        if prep and prep.delivered_set_id != stop.set_id:
            delivery = prep.moves[-1]
            reserved = {row.set_id for row in self.plans[i]}
            if self.gp.allocation.choose(i, delivery.compound, "race", code=delivery.set_id, exclude=reserved):
                intended_tyres = stop.compound, stop.set_id
                stop = replace(stop, compound=delivery.compound, set_id=delivery.set_id)
            else:
                prep = tyre_staging.prepare(self, i, stop, gp.race.elapsed, check_set=True)
        start = t + entry + wait
        tyre_wait = max(0.0, prep.ready_at - start) if prep else 0.0
        jam = None
        if gp.crews:
            crew = gp.crews[i // 2]
            crew.book(gp, i, stop, start + tyre_wait, wait, duration, added, extra)
            report = crew.latest(i)
            jam = wheel_jam.book(gp, i, stop, report, added, extra)
            duration = report.service
        self.free[i // 2] = start + tyre_wait + duration
        if i < 2 and wait >= 1.0:
            gp.politics.pit_wait(gp, i)
        self.visits[i] = Visit(
            stop, t, wait, duration, added, st.wear, st.compound, st.fuel,
            remaining=entry, repair_seconds=extra, tyre_wait=tyre_wait, wrong_car=wrong_car,
            intended_tyres=intended_tyres, jam=jam,
        )
        # Vehicle steps are suspended until release. Clear the old charge.
        if gp.cars[i].turbo:
            gp.cars[i].turbo.reset()
        ordered = intended_tyres[1] if intended_tyres else stop.set_id
        gp.post(f"{7 + i:02}  In pits on lap {stop.lap}" + (f"  /  {ordered}" if ordered else ""), "pit")
        if wrong_car:
            gp.post(f"{7 + i:02}  Wrong car boxed. {7 + (i ^ 1):02}'s set stays ready", "pit")

    def _black_flag_entry(self, i, lap):
        gp = self.gp
        if self.visits[i]:
            return
        order = gp.black_flags[i]
        scheduled = self.plans[i] and self.plans[i][0].lap == lap
        if i == gp.human and not order.box_requested and not scheduled:
            gp._miss_black_flag_entry(i)
            return
        now = gp.race.elapsed
        entry = self.route.entry_time(i) if self.route else ENTRY
        wait = max(0, self.free[i // 2] - now - entry)
        if self.route and wait:
            wait += 2  # Roll from the queue to the garage after the other car.
        self.free[i // 2] = now + entry + wait
        stint = self.stints[i]
        stop = Stop(lap, None, 0, stint.setup)
        self.visits[i] = Visit(
            stop, now, wait, 0, 0, stint.wear, stint.compound, stint.fuel,
            remaining=entry, black_flag=True,
        )
        if gp.cars[i].turbo:
            gp.cars[i].turbo.reset()
        gp.post(f"{i + 7:02}  Entering pits under black flag", "pit")

    def crossing(self, i, lap=None):
        gp = self.gp
        if lap is None:
            lap = gp.race.timers[i].laps
        if i in gp.black_flags:
            self._black_flag_entry(i, lap)
            return
        if lap >= gp.laps or gp.race.winner is not None:
            return
        rows = self.plans[i]
        st = self.stints[i]
        if i >= 2 or gp.intel and gp.intel.delegate:
            # Unattended teams also handle urgent failures at the pit entry.
            # Leave the principal's live bookings entirely under their control.
            # Stay out on tired rubber for the last few laps. With only
            # one lap left, a lean finish also beats an unnecessary splash.
            reserve = 1.38 if gp.laps - lap > 1 else 1.05
            urgent = (not st.allowance and st.fuel < reserve) or (
                st.tread.peak > 0.97 and gp.laps - lap >= 5
            )
            w = gp.weather
            wet = w.wet
            if w.enabled:
                # Respond to the observed film and incoming rain. A short
                # final dash may cost less than visiting the pit box.
                remaining = gp.laps - lap
                wet = w.water > (0.21 if st.compound == WET else 0.30 + 0.08 * (i % 2))
                if w.rain > 0.62 and w.water > 0.12:
                    wet = True
                # A strategist may already have booked wets for an arriving
                # shower. The worn slicks can still be on a dry part of the lap.
                if rows and rows[0].lap == lap and rows[0].compound == WET and w.rain > .03:
                    wet = True
                change = wet != (st.compound == WET)
                if change and (remaining >= 4 or (wet and remaining >= 2 and w.rain > 0.5)):
                    urgent = True
                    # Replace the scheduled stint if it would immediately
                    # send us back in, then cover the next fuel window.
                    while rows and rows[0].lap <= lap + 4:
                        rows.pop(0)
            health = gp.health[i]
            left = gp.laps - lap
            # Risk a short final sprint on a worn part. A flat or rapidly
            # worsening fault demands an earlier stop.
            # The engine gauge includes the supplier warning. Price the
            # actual block and the replaceable component independently.
            damage = health.damage.copy()
            damage["Engine"] -= health.defect_share
            work = tuple(
                p
                for p, d in damage.items()
                if d >= 0.78
                or (p == "Oil" and (gp.cars[i].lube.leak or gp.cars[i].lube.level < 0.60))
                or (p == "Brakes" and max(gp.cars[i].brakes.crack) >= 0.04)
                or (left > 1 and (d >= 0.60 or (p != "Engine" and p == health.suspect and d >= 0.30)))
            )
            if "Engine" not in work:
                car = gp.cars[i]
                wear = {**car.internals.wear, "Bearings": car.lube.bearing_wear}
                jobs = tuple(
                    p for p in ENGINE_JOBS
                    if wear[p] >= (CRITICAL if left > 1 else 0.84)
                    or (left > 1 and p == health.engine_defect and health.fault.origin != "Design")
                )
                if car.ignition:
                    if car.ignition.plug_wear >= 0.78:
                        jobs += ("Plugs",)
                    if car.ignition.electrics >= 0.75:
                        jobs += ("Electrics",)
                work += ("Engine",) if repair_time(jobs) >= REPAIR_TIME["Engine"] else jobs
            delivery = gp.cars[i].delivery
            if max(delivery.wear, delivery.reserve_wear) >= 0.8:
                work += ("Fuel pump",)
            rack = gp.cars[i].rack
            if rack.wear >= 0.7 or abs(rack.bent) > 0.25:
                work += ("Steering rack",)
            if rack.powered and rack.servo >= 0.7:
                work += ("Steering servo",)
            circuit = gp.cars[i].hydraulics
            lines = max(circuit.leak, *circuit.brake_leak) > 0.01
            pump = circuit.powered and max(circuit.wear, circuit.accumulator) >= 0.72
            if lines:
                work += ("Hydraulic lines",)
            if pump:
                work += ("Hydraulic pump",)
            if not lines and not pump and (circuit.fluid < 0.3 or circuit.contamination > 0.65):
                work += ("Hydraulic fluid",)
            system = gp.cars[i].electrical
            if system.charge < 0.10 or system.health < 0.40:
                work += ("Battery",)
            if system.charging_wear >= 0.78 or system.isolated:
                work += ("Alternator",)
            urgent = urgent or bool(work) or bool(health.puncture) or self.tyre_stop(i)
            if urgent and (not rows or rows[0].lap > lap):
                if rows and rows[0].lap - lap <= 3:
                    rows[0].lap = lap
                else:
                    distance = self.target(i) - lap
                    rows.insert(0, Stop(lap, 2 if distance <= 10 else 0, load_for(distance)))
            if rows and rows[0].lap == lap:
                rows[0].repairs = work
                target = rows[1].lap if len(rows) > 1 else gp.laps
                turbo = gp.cars[i].turbo
                rows[0].fuel = 0 if st.allowance else load_for(
                    target - lap, turbo=turbo.spec if turbo else None, spec_fuel=st.spec_fuel
                )
                if w.enabled or rows[0].compound is None and (health.puncture or self.tyre_stop(i)):
                    n = target - lap
                    rows[0].compound = WET if wet else 2 if n <= 10 else 1 if n <= 20 else 0
        if rows and rows[0].lap == lap:
            self._arrive(i, rows.pop(0))
        elif tyre_staging.wrong_call(self, i, lap):
            self._arrive(i, Stop(lap, None, 0, st.setup), wrong_car=True)

    def _safe(self, i):
        """Keep a clear gap both ahead of and behind the merge point."""
        gp = self.gp
        car = gp.cars[i]
        dx, dy = gp.track.gates[0].forward
        for j in gp.race.active:
            if j == i or self.visits[j] is not None:
                continue
            other = gp.cars[j]
            x, y = other.x - car.x, other.y - car.y
            if abs(x * dy - y * dx) > 6:
                continue
            speed = (other.vx - car.vx) * dx + (other.vy - car.vy) * dy
            if -12 - max(0, speed) * 1.3 < x * dx + y * dy < 12 + max(0, -speed) * 1.3:
                return False
        return True

    def tick(self):
        gp = self.gp
        now = gp.race.elapsed
        tyre_staging.update(self)
        for i in gp.race.active:
            v = self.visits[i]
            if not v:
                continue
            # The guided lane and virtual stop both suspend driver inputs.
            gp.cars[i].advance_pedals(DT, 0.0, 0.0, clutch=0.0)
            gp.last_progress[i] = now
            s = self.stints[i]
            age = now - v.arrived
            entry = self.route.entry_time(i) if self.route else ENTRY
            if self.route and v.phase in ("in", "queue"):
                self.route.approach(i, v, age)
            if age < entry:
                v.progress = age / entry
                v.remaining = entry - age
                continue
            age -= entry
            if age < v.wait:
                if v.black_flag:
                    v.phase, v.progress, v.remaining = "queue", age / v.wait, v.wait - age
                    continue
                eta = gp.crews[i // 2].visible_wait(i, v.wait) if gp.crews else v.wait
                if v.phase != "queue":
                    gp.post(f"{7 + i:02}  Queued ~{eta:.1f}s for crew", "pit")
                v.phase, v.progress, v.remaining = "queue", age / v.wait, max(0, eta - age)
                continue
            if i in gp.black_flags and v.phase not in ("out", "merge"):
                gp.cars[i].vx = gp.cars[i].vy = 0
                gp._disqualify(i, returned=True)
                continue
            age -= v.wait
            if age < v.tyre_wait:
                if v.phase != "service":
                    gp.post(f"{7 + i:02}  Waiting for tyres  +{v.tyre_wait:.1f}s", "pit")
                report = gp.crews[i // 2].latest(i) if gp.crews else None
                hidden = report.delay if report and not report.revealed else 0
                v.phase, v.progress = "service", 0.0
                v.remaining = v.tyre_wait - age + v.service - hidden
                continue
            age -= v.tyre_wait
            if v.jam:
                if not v.fitted:
                    wheel_jam.offer_decision(gp, i, v, gp.crews[i // 2].latest(i), age)
                age += v.jam.skipped
            work, remaining = age / v.service, v.service - age
            if gp.crews and not v.fitted:
                work, remaining = gp.crews[i // 2].update(gp, i, v, age)
            if age < v.service:
                v.phase, v.progress, v.remaining = "service", work, remaining
                continue
            retained = v.jam and v.jam.decision == "release"
            compound = None if retained else v.stop.compound
            if not v.fitted:
                if compound is not None:
                    # The discarded set stays on the apron during departure.
                    v.old_puncture = gp.health[i].puncture
                    gp.allocation.store(i, s, "race")
                gp.health[i].service(
                    gp.cars[i], v.stop.repairs, compound is not None, v.stop.lap,
                    ambient=gp.climate.ambient,
                )
                if v.stop.repairs:
                    gp.reliability.note(i, "Repaired " + ", ".join(v.stop.repairs), False)
                    production.equip(gp, i, announce=True)
                # The pump was booked for a fixed quantity on arrival. Fuel
                # spent idling in the queue cannot be recovered free of charge.
                target = s.fuel + v.added if gp.campaign else v.stop.fuel
                s.service(compound, target, v.stop.setup)
                if compound is not None:
                    gp.allocation.fit(i, s, v.stop.set_id, "race")
                    self.tyre_mismatches[i] = None
                    gp.cars[i].brakes.rim[:] = [gp.climate.ambient] * 4
                    gp.cars[i].pickup = (0.0,) * 4
                    if gp.crews and gp.reliability.mode != "off":
                        gp.cars[i].loose_wheel = gp.crews[i // 2].missed_wheel(gp.seed, i, v.stop.lap)
                s.apply(gp.cars[i])
                v.fitted = True
                self.fuel_warning[i] = 0
                if compound is not None:
                    self.wear_warning[i] = 0
                    if i < 2:
                        self.rubber_warning[i] = 0
                        self.pressure_warning[i] = 0
            age -= v.service
            wheel_lost = False
            if self.route:
                merged = self.route.depart(i, v)
                wheel_lost = gp.reliability.loose_on_release(i)
                if not (merged or wheel_lost):
                    continue
            elif age < EXIT:
                v.phase, v.progress, v.remaining = "out", age / EXIT, EXIT - age
                continue
            elif not self._safe(i):
                v.phase, v.progress, v.remaining = "merge", 1.0, 0.0
                continue
            self.visits[i] = None
            self.history[i].append(
                Receipt(
                    v.stop.lap,
                    compound,
                    v.added,
                    v.wait,
                    now - v.arrived,
                    s.fuel,
                    v.wear,
                    v.stop.repairs,
                    v.repair_seconds,
                    v.tyre_wait,
                    v.wrong_car,
                    v.intended_tyres if compound is not None else None,
                    v.stop.set_id if compound is not None else None,
                    v.jam,
                )
            )
            if wheel_lost:
                continue
            label = (
                TYRES[s.compound]
                if compound is not None
                else "Retained tyres" if retained
                else "Repaired"
                if v.stop.repairs
                else "Wrong car" if v.wrong_car else "Stop" if s.allowance else "Fuel only"
            )
            duration = now - v.arrived
            detail = f"{duration:.1f}s in lane" if self.route else f"+{duration:.1f}s"
            gp.post(f"{7 + i:02}  {label}   {detail}", "pit")
            if v.intended_tyres and compound is not None:
                compound, code = v.intended_tyres
                self.tyre_mismatches[i] = tyre_staging.TyreMismatch(
                    v.stop.lap, compound, code, v.stop.compound, v.stop.set_id,
                )
                gp.post(
                    f"{7 + i:02}  Wrong tyres fitted. {TYRES[s.compound]} on car, ordered {TYRES[compound]}",
                    "alert" if i < 2 else "pit",
                )
            if i in gp.black_flags and gp.race.flag_reached(i):
                gp._disqualify(i)
            elif s.fuel <= 0:
                self.empty(i)

    def empty(self, i):
        gp = self.gp
        gp.reasons[i] = "Out of fuel"
        gp.race.retire(i)

    def tyre_stop(self, i):
        """A rival can manage grain with pace. Severe permanent damage needs fresh tyres."""
        r = self.stints[i].rubber
        return (
            max(r.blister) >= 0.65
            or max(r.spots) >= 0.65
            or (
                self.gp.reliability.mode != "off"
                and (max(r.risk) >= 0.75 or any(self.stints[i].pressure.leak))
            )
        )

    def _pressure_alerts(self, i):
        """Report each corner once per set. A leak can supersede a pressure warning."""
        gp = self.gp
        pressure = self.stints[i].pressure
        for k, corner in enumerate(CORNERS):
            if gp.health[i].puncture == corner:
                continue
            if gp.reliability.mode != "off" and pressure.leak[k]:
                bit, issue = 16 << k, "air leak, box now"
            elif concern := pressure.concern(k):
                bit, issue = 1 << k, f"{concern} pressure"
            else:
                continue
            if not self.pressure_warning[i] & bit:
                gp.post(f"{7 + i:02}  {corner} {issue}  {pressure.psi[k]:.1f} PSI", "alert")
                self.pressure_warning[i] |= bit

    def _rubber_alerts(self, i):
        gp = self.gp
        r = self.stints[i].rubber
        # Only graining clears on track. Leave a dead band to avoid repeat calls.
        if max(r.grain) < 0.10:
            self.rubber_warning[i] &= ~1
        for bit, values, threshold, message in (
            (1, r.grain, 0.20, "graining"),
            (2, r.blister, 0.20, "blistering"),
            (4, r.spots, 0.20, "flat spot"),
            (8, r.risk, 0.75, "puncture risk, box"),
        ):
            if self.rubber_warning[i] & bit:
                continue
            if bit == 8 and (gp.reliability.mode == "off" or gp.health[i].puncture):
                continue
            peak = max(values)
            if peak >= threshold:
                j = values.index(peak)
                if len(values) == 12:
                    corner, band = divmod(j, 3)
                    wheel = CORNERS[corner] + " " + ("inner", "middle", "outer")[band]
                else:
                    wheel = CORNERS[j]
                gp.post(f"{7 + i:02}  {wheel} {message}", "alert")
                self.rubber_warning[i] |= bit

    def warnings(self):
        gp = self.gp
        for i in (0, 1):
            if self.visits[i] or i not in gp.race.active:
                continue
            s = self.stints[i]
            need = self.need(i)
            reach = s.fuel / max(0.1, s.burn)
            warning = 2 if reach < 1 and reach < need else 1 if reach + 0.03 < need else 0
            if warning > self.fuel_warning[i]:
                gp.post(
                    f"{7 + i:02}  " + ("Fuel critical" if warning == 2 else "Short on fuel"),
                    "alert",
                )
            self.fuel_warning[i] = warning if reach < need + 0.25 else 0
            self._rubber_alerts(i)
            self._pressure_alerts(i)
            # The set average can hide a bare shoulder. Keep the same two
            # radio thresholds, but point the engineer to the limiting strip.
            peak = s.tread.peak
            level = 2 if peak >= 1 else 1 if peak >= 0.84 else 0
            if level > self.wear_warning[i]:
                wheel, band = divmod(s.tread.wear.index(peak), 3)
                corner = ("FL", "FR", "RL", "RR")[wheel]
                strip = ("inner", "middle", "outer")[band]
                status = "worn out" if level == 2 else "fading"
                gp.post(f"{7 + i:02}  {corner} {strip} {status}", "alert")
            self.wear_warning[i] = level
            if self.plans[i] and self.plans[i][0].lap == self.next_lap(i) and not self.stack_warning[i]:
                gp.post(f"{i + 7:02}  Box at end of lap", "pit")
                self.stack_warning[i] = True
            if self.target(i) != self.next_lap(i) or not self.plans[i]:
                self.stack_warning[i] = False
