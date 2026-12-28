"""Pit-wall forecasts. All weights, horizons and uncertainties are game calibrations.

A read never draws from the simulation RNG or books work. Drivers and rivals
share the estimator, but only automatic teams commit without a manager's click.
"""
from copy import copy
from dataclasses import dataclass, replace
from math import floor
from random import Random

from . import mechanics, set_plan, strategists
from .damage import repair_time
from .stint import WET, Stint, burn_rate, race_fuel
from .strategy import ENTRY, EXIT, MAX_STOPS, Stop, load_for, service_time

TOOLS = ("Pit boards", "Timing computer", "Telemetry", "Race simulation")
# Useful weather horizon (laps), timing uncertainty (s), review interval (s).
EQUIPMENT = ((1, 1.65, 6), (2, 1.05, 4), (3, 0.65, 3), (5, 0.35, 2))
RADIO = {
    "EXTEND": "SUGGEST STAY OUT.",
    "OVERCUT": "SUGGEST OVERCUT.",
    "UNDERCUT": "SUGGEST UNDERCUT.",
    "COVER": "SUGGEST BOX THIS LAP.",
    "BOX EARLY": "SUGGEST BOX EARLY.",
    "WET TYRES": "SUGGEST WET TYRES.",
    "SLICKS": "SUGGEST SLICKS.",
    "SAVE FUEL": "SUGGEST SAVE FUEL.",
    "BOX NOW": "SUGGEST BOX THIS LAP.",
    "MORE FUEL": "CHECK FUEL LOAD.",
}


def _level(year):
    return sum(year >= start for start in (1976, 1986, 1994))


def era(w):
    return TOOLS[_level(getattr(w.era, "year", 1967))]


def analyst(w):
    return w.strategist


@dataclass(frozen=True)
class Advice:
    call: str
    reason: str
    lap: int
    planned: int
    window: tuple[int, int]
    fuel: float
    life: float
    compound: int | None
    loss: float
    queue: float
    rejoin: int
    gap: float
    gain: float
    confidence: int
    actionable: bool
    button: str
    stop: Stop | None = None
    insert: bool = False

    def revised(self, stops):
        return [self.stop, *(stops if self.insert else stops[1:])]


@dataclass(frozen=True)
class Projection:
    loss: float
    queue: float
    position: int
    gap: float
    traffic: float


def _pace(gp, i):
    """A recent clean lap is a better clock than a lap spent in the lane."""
    clock = gp.weather.forecast.lap_seconds
    timer = gp.race.timers[i]
    if timer.last and 0.70 * clock < timer.last < 1.22 * clock:
        return timer.last
    return timer.best or clock


class _Estimate:
    def __init__(self, gp, wall, i):
        self.gp, self.wall, self.i = gp, wall, i
        self.laps = gp.laps if gp else wall.laps
        if gp:
            self.person = gp.intel.team[i // 2]
            self.level = gp.intel.level
            self.crew = gp.crews[i // 2] if gp.crews else mechanics.build(gp.seed, i // 2)
            self.stint = gp.stints[i]
            self.rows = gp.pits.plans[i]
            self.fc = gp.weather.forecast
            self.water = gp.weather.water
            self.now = gp.race.elapsed
            self.stock = gp.allocation
            self.lap = gp.pits.next_lap(i)
            self.distance = self.lap - min(1.0, gp.pits.to_line(i))
            self.pace = _pace(gp, i)
            turbo = gp.cars[i].turbo
            self.turbo = turbo.spec if turbo else None
            self.rate = self.stint.burn
            self.grid = []
            seed = gp.seed
        else:
            self.person = analyst(wall)
            self.level = _level(getattr(wall.era, "year", 1967))
            self.crew = wall.crew
            self.fc = wall.forecast
            self.water = self.fc.expected_water(0)
            self.now, self.lap, self.distance = 0.0, 1, 0.0
            self.pace = self.fc.lap_seconds
            self.stock = wall.weekend.allocation
            self.grid = wall.plans[i][:1]
            start = self.grid[0]
            self.rows = wall.plans[i][1:]
            self.turbo = getattr(wall.team_engine, "turbo", None)
            allowance = race_fuel(wall.era, self.laps, self.turbo)
            self.stint = Stint(start.compound, start.fuel, start.setup, wall.mixes[i], allowance=allowance)
            self.stint.spec_fuel = wall.engines.current(i).tune.fuel_at(wall.engines.trims[i][0])
            self.rate = (burn_rate(1, self.stint.mixture, self.turbo)
                         * self.stint.fuel_scale * self.stint.spec_fuel)
            seed = wall.seed
        self.planned = self.rows[0].lap if self.rows else self.laps
        self.end = self.rows[1].lap if len(self.rows) > 1 else self.laps
        self.fuel = self.stint.fuel / max(0.01, self.rate)
        self.horizon, resolution, _ = EQUIPMENT[self.level]
        # Fixed per car and lap: reopening a report never rerolls the estimate.
        rng = Random((seed << 12) + (i << 8) + self.lap)
        s = self.person
        pressure = (self.water > 0.12) + (self.planned <= self.lap + 1)
        stress = 1 + pressure * (100 - s.composure) / 130
        precision = (0.65 * s.tactics + 0.35 * s.experience) / 100
        self.error = rng.uniform(-1, 1) * resolution * (1 - precision) * stress
        self.drift = rng.uniform(-1, 1) * (100 - s.weather) * 0.013 * stress
        self.life = max(0, self.stint.life * (1 + rng.uniform(-1, 1) * (100 - s.tyres) * 0.002 * stress))
        if self.grid:
            fitted = set_plan.project(self.stock, i, self.grid + self.rows, self.laps)[0]
            if fitted:
                self.life *= fitted.life
        skill = 0.4 * precision * 100 + 0.25 * s.tyres + 0.2 * s.weather + 0.15 * s.adaptability
        self.confidence = round(min(98, max(10, 32 + skill * 0.65 + self.level * 4 - 16 * (stress - 1))))

    def _wet(self, lap, pit_loss=0.0):
        """Blend observed film into the uncertain forecast at the next stint."""
        distance = max(0, lap - self.distance)
        horizon = min(self.horizon, distance + 0.50)
        # Choose rubber for the out-lap, allowing for service and any wait
        # behind the other car. Crew estimates use conditions at entry.
        t = self.now + max(0, horizon + self.drift) * self.pace + pit_loss
        predicted = self.fc.expected_water(t)
        blend = min(0.90, 0.45 + 0.15 * (distance + pit_loss / self.pace))
        threshold = 0.23 if self.stint.compound == WET else 0.34
        return self.water * (1 - blend) + predicted * blend >= threshold

    def _stop(self, lap, compound):
        template = self.rows[0] if self.rows else Stop(lap, compound, 0)
        # Never discard a repair, a pressure setting or a later stop.
        target = load_for(self.end - lap, self.stint.mixture, self.turbo, spec_fuel=self.stint.spec_fuel)
        carry = max(0, self.stint.fuel - (lap - self.distance) * self.rate)
        fuel = 0 if self.stint.allowance else max(template.fuel, target if carry < target - 0.6 else 0)
        return replace(template, lap=lap, compound=compound, fuel=fuel)

    def _queue(self, lap):
        gp, mate = self.gp, self.i ^ 1
        if gp:
            if mate not in gp.race.active:
                return 0.0
            if gp.pits.visits[mate]:
                report = self.crew.latest(mate)
                if report and not report.done:
                    release = report.start + report.service - (0 if report.revealed else report.delay)
                    return max(0, release - self.now - (lap - self.distance) * self.pace - ENTRY)
                return 0.0
            rows = gp.pits.plans[mate]
            delta = (gp.race.distance[mate] - gp.race.distance[self.i]) / gp.track.length * self.pace
            if gp.race.elapsed < 2:
                delta = (gp.start.index(self.i) - gp.start.index(mate)) * 0.25
            fuel = gp.stints[mate].fuel - (lap - self.distance) * gp.stints[mate].burn
        else:
            rows = self.wall.plans[mate][1:]
            delta = 0.5 if mate < self.i else -0.5
            fuel = self.wall.plans[mate][0].fuel - lap
        if not rows or rows[0].lap != lap or delta < 0 or (delta == 0 and mate > self.i):
            return 0.0
        work = rows[0]
        added = max(0, work.fuel - max(0, fuel))
        extra = repair_time(work.repairs)
        base = service_time(work.compound, added) + extra
        roles = mechanics.tasks(work.compound, added, extra)
        duration = self.crew.estimate(self.crew.mode, base, roles, self._wet(lap))[0]
        return max(0, duration - delta)

    def _project(self, stop):
        # No-stop plans still show the cost of a hypothetical stop this lap.
        gp, i, lap = self.gp, self.i, stop.lap
        carry = max(0, self.stint.fuel - (lap - self.distance) * self.rate)
        added = max(0, stop.fuel - carry)
        extra = repair_time(stop.repairs)
        roles = mechanics.tasks(stop.compound, added, extra)
        base = service_time(stop.compound, added) + extra
        queue = self._queue(lap)
        labour = self.crew.estimate(self.crew.mode, base, roles, self._wet(lap), queue > 0)[0]
        loss = ENTRY + EXIT + queue + labour + self.error
        if not gp or gp.countdown or gp.race.elapsed < 2:
            return Projection(loss, queue, 0, 0.0, 0.0)
        # Extrapolate measured pace, never the other constructor's private pit plan.
        ahead = []
        travel = (lap - self.distance) * self.pace + loss
        for j in gp.race.active:
            if i == j:
                continue
            gap = (gp.race.distance[j] - gp.race.distance[i]) / gp.track.length * self.pace
            speed = max(0.90, min(1.10, self.pace / _pace(gp, j)))
            visit = gp.pits.visits[j]
            delay = 0
            if visit:
                delay = visit.remaining
                if visit.phase in ("in", "queue"):
                    delay += service_time(visit.stop.compound, visit.added) + visit.repair_seconds
                if visit.phase in ("in", "queue", "service"):
                    delay += EXIT
            head = gap + loss + travel * (speed - 1) - min(delay, travel)
            if head > 0:
                ahead.append(head)
        gap = min(ahead, default=0)
        pos = 1 + len(ahead) + sum(t is not None for t in gp.race.finish)
        traffic = max(0, 2.2 - gap) if ahead else 0
        return Projection(loss, queue, min(6, pos), gap, traffic)

    def _attack(self, plan, compound, latest):
        """Value a fresh-tyre lap against a rival or a lap in clean air."""
        gp, i = self.gp, self.i
        if not gp or gp.countdown or gp.race.elapsed < 4 or self.stint.compound == WET:
            return None
        rivals = [j for j in gp.race.active if j // 2 != i // 2]
        if self.planned == self.lap + 1 and self.lap < self.laps - 1:
            early = self._project(self._stop(self.lap, compound))
            for j in gp.race.order[::-1]:
                if j not in rivals or gp.pits.visits[j]:
                    continue
                gap = (gp.race.distance[j] - gp.race.distance[i]) * self.pace / gp.track.length
                if not 0 < gap < 4:
                    continue
                edge = (0.012 + 0.085 * gp.stints[j].tread.peak) * self.pace
                gain = edge - gap - early.traffic - early.queue + self.error * 0.6
                if gain > 0.1 + (100 - self.person.risk) * 0.006:
                    return "UNDERCUT", f"Fresh tyres could clear {gp.field[j].short}, {gap:.2f}s ahead.", self.lap, gain
            # A competitor who just stopped behind us can take the place
            # while we are in the lane. Use the observed stop, never their plan.
            for j in rivals:
                log = gp.pits.history[j]
                if not log or log[-1].lap != self.lap - 1:
                    continue
                gap = (gp.race.distance[i] - gp.race.distance[j]) * self.pace / gp.track.length
                margin = gap - early.loss
                threat = (0.018 + 0.095 * gp.stints[i].tread.peak) * self.pace
                if 0 < margin < threat and early.queue == 0:
                    return "COVER", f"{gp.field[j].short} has stopped. Protect a {margin:.2f}s margin.", self.lap, threat
        if self.planned == self.lap and self.lap < latest:
            later = self._project(self._stop(self.lap + 1, compound))
            gain = plan.traffic - later.traffic - later.queue - self.stint.tread.peak * 0.7
            if gain > 0.45:
                return "OVERCUT", "Delay one lap to avoid traffic at pit exit.", self.lap + 1, gain
        return None

    def advice(self):
        gp, st, lap, planned = self.gp, self.stint, self.lap, self.planned
        span = self.end - lap
        limit = min(self.life, self.fuel if not st.allowance else self.laps)
        latest = min(self.end - 1, max(lap, floor(self.distance + limit - 0.06)))
        base = self.rows[0] if self.rows else Stop(lap, st.compound, 0)
        old = self._project(base)
        call, reason, when = "ON PLAN", "Fuel and tyre life cover the next stint.", planned
        compound = base.compound
        gain = 0.0
        save = self.fuel + self.distance < (self.laps if st.allowance else lap) + 0.02
        flat = gp and (gp.health[self.i].puncture or gp.pits.tyre_stop(self.i))
        loss = old.loss if planned == lap else ENTRY + EXIT + service_time(WET, 0)
        wet = self._wet(lap, loss)
        if save and (not gp or st.mixture != 0 or gp.pace[self.i] != 0):
            call = "SAVE FUEL"
            reason = "Use lean mixture and save pace to reach the flag." if st.allowance else (
                "Use lean mixture and save pace to reach the line."
            )
        elif lap >= self.laps:
            call, reason = "STAY OUT", "Final lap. No more stops before the flag."
        elif flat:
            call, reason, when = "BOX NOW", "Tyre damage. Change the set at the next crossing.", lap
            compound = WET if wet else _slick(span)
        elif wet != (st.compound == WET) and (span > 1 or planned == lap):
            when, compound = lap, WET if wet else _slick(span)
            call = "WET TYRES" if wet else "SLICKS"
            reason = ("Rain is moving in. Fit wets before the next stint." if wet else
                      "Drying line. Switch to slicks before the wets overheat.")
            gain = self.pace * min(span, self.horizon + 1) * (0.18 if wet else 0.12)
            if not self.rows:
                gain -= old.loss
                if gain < 0 and not (wet and self.water > 0.42 or latest == lap):
                    call, reason, when = "STAY OUT", "The crossover is too late to recover a pit stop.", planned
        elif not st.allowance and self.fuel + self.distance < planned - 0.03:
            when = max(lap, min(latest, planned - 1))
            call = "BOX NOW" if when == lap else "BOX EARLY"
            reason = "The tank will run short. Bring the fuel stop forward."
            if not self.rows:
                compound = None
        elif self.life + self.distance < planned - 0.2 and span > 1:
            when = max(lap, min(latest, planned - 1))
            call = "BOX NOW" if when == lap else "BOX EARLY"
            reason = "The hardest-working strip will wear out before the planned stop."
            compound = WET if self._wet(when) else _slick(self.end - when)
        elif planned < self.laps:
            if self._wet(planned) and compound != WET and planned <= lap + self.horizon - 1:
                call, compound = "WET TYRES", WET
                reason = "Rain is due around the stop. Use the existing window for wets."
            elif old.queue > 0.8 and planned < latest and not base.repairs:
                call, when = "EXTEND", planned + 1
                reason = f"Car {7 + (self.i ^ 1):02} needs the box. Avoid a {old.queue:.1f}s queue."
                gain = old.queue - 0.4 * st.tread.peak
            elif not base.repairs and compound is not None and compound != WET:
                move = self._attack(old, compound, latest)
                if move:
                    call, reason, when, gain = move
            if call == "ON PLAN" and self._stop(planned, compound).fuel > base.fuel:
                call, reason = "MORE FUEL", "Increase the fuel target to cover the following stint."
        elif st.compound != WET and not wet:
            for n in range(1, min(self.horizon, self.laps - lap)):
                if self._wet(lap + n):
                    reason = f"Rain near lap {lap + n}. Keep a set of wets ready."
                    break
        if when < self.laps and call in ("BOX NOW", "BOX EARLY", "EXTEND", "UNDERCUT", "OVERCUT", "COVER"):
            if (wet if when == lap else self._wet(when)):
                compound = WET
            elif compound == WET and st.compound != WET:
                compound = _slick(self.end - when)
        stop = None
        insert = False
        projection = old
        actionable = call in RADIO and (gp is not None or call != "SAVE FUEL")
        if actionable and call != "SAVE FUEL":
            candidate = self._stop(when, compound)
            carry = self.fuel - (when - self.distance)
            # A sudden shower or a puncture can force a tyre change a whole
            # tank before the next booking. Keep that booking and its work.
            if (not st.allowance and when < planned and self.rows and len(self.rows) < MAX_STOPS
                    and compound is not None and max(carry, candidate.fuel / self.rate) + .05 < self.end - when):
                span = planned - when
                target = load_for(span, st.mixture, self.turbo, spec_fuel=st.spec_fuel)
                candidate = Stop(when, compound, 0 if carry >= span + .6 else target, base.setup)
                insert = True
            if candidate == base and self.rows:
                call, reason, gain, actionable = "ON PLAN", "The booked stop already covers this call.", 0.0, False
            else:
                projection = self._project(candidate)
                if not insert and base.set_id is not None and compound != base.compound:
                    reason = "Change the reserved set in Pit Plan before switching compounds."
                    actionable = False
                else:
                    try:
                        rest = self.rows if insert else self.rows[1:]
                        set_plan.validate(self.stock, self.i, [*self.grid, candidate, *rest], self.laps)
                    except ValueError:
                        reason, actionable = "No free set for this change. Review the Tyre Store.", False
                    else:
                        stop = candidate
                        if insert:
                            reason = f"Add a tyre stop. Keep the lap {planned} booking for fuel and service."
        if when == self.laps:
            compound = None
        button = ("SAVE FUEL" if call == "SAVE FUEL" else f"BOX LAP {when:02}") if actionable else ""
        # A strategic stop must not turn the next stint into a distance
        # the car cannot cover. Leave explicit long-plan edits to Pit Plan.
        if stop and not st.allowance:
            end = planned if insert else self.end
            if max(carry, stop.fuel / self.rate) + 0.05 < end - when:
                stop, actionable = None, False
                reason = "This change needs another fuel stop. Revise the full Pit Plan."
                button = ""
        early = max(lap, min(when, latest) - 1)
        return Advice(call, reason, when, planned, (early, max(early, latest)), self.fuel,
                      self.life, compound, projection.loss, projection.queue, projection.position,
                      projection.gap, gain, self.confidence, actionable, button, stop, insert and actionable)


def _slick(n):
    return 2 if n <= 9 else 1 if n <= 18 else 0


def analyse(gp, i):
    if (gp.intel is None or i not in gp.race.active or gp.pits.visits[i]
            or gp.race.winner is not None or gp.pits.next_lap(i) > gp.laps):
        return None
    return _Estimate(gp, None, i).advice()


def read(w, i):
    if w.phase == "live":
        return analyse(w.gp, i)
    if w.phase in ("entry", "briefing"):
        advice = _Estimate(None, w, i).advice()
        return advice if w.phase == "entry" else replace(advice, actionable=False, button="")
    return None


def _commit(gp, i, advice):
    if advice.call == "SAVE FUEL":
        if i < 2:
            gp.set_pace(i, 0)
            gp.set_mix(i, 0)
        else:
            gp.pace[i] = gp.stints[i].mixture = 0
            gp.stints[i].apply(gp.cars[i])
    else:
        rows = advice.revised(gp.pits.plans[i])
        if i < 2:
            gp.pits.schedule(i, rows)
        else:
            gp.pits.plans[i] = rows
    if i < 2:
        gp.intel.calls[i] = ""
        gp.post(f"{7+i:02}  Strategy   {advice.call}", "team")


def accept(w, i):
    if i not in (0, 1):
        return False
    advice = read(w, i)
    if not advice or not advice.actionable:
        return False
    if w.phase == "entry":
        w.plans[i][1:] = advice.revised(w.plans[i][1:])
    else:
        _commit(w.gp, i, advice)
    return True


class Desk:
    def __init__(self, seed, setup, year, delegate=False):
        self.team = [strategists.Strategist.read(setup), strategists.build(seed, 1), strategists.build(seed, 2)]
        self.level = _level(year)
        self.delegate = delegate
        self.acted = [0] * 6
        self.calls = ["", ""]

    def update(self, gp):
        # Sample the pit wall on a simulation clock, never the rendering clock.
        for i in gp.race.active:
            if gp.pits.visits[i]:
                if i < 2:
                    self.calls[i] = ""
                continue
            person = self.team[i // 2]
            lap = gp.pits.next_lap(i)
            if i >= 2 or self.delegate:
                # Make one decision on the approach. Better strategists can
                # respond earlier, before a late change becomes a panic stop.
                threshold = 0.18 + 0.43 * person.adaptability / 100 + 0.05 * self.level
                if self.acted[i] == lap or gp.pits.to_line(i) > threshold:
                    continue
                self.acted[i] = lap
                advice = analyse(gp, i)
                if advice and advice.actionable:
                    _commit(gp, i, advice)
            else:
                interval = EQUIPMENT[self.level][2] + (100 - person.adaptability) // 30
                if gp.steps != 240 and gp.steps % (120 * interval):
                    continue
                advice = analyse(gp, i)
                cue = advice.call if advice and advice.actionable else ""
                if cue and cue != self.calls[i]:
                    gp.post(f"{7+i:02}  Suggest {cue.lower()}   [7]", "team")
                self.calls[i] = cue

    def record(self):
        return {"team": [s.record() for s in self.team], "level": self.level, "delegate": self.delegate,
                "acted": self.acted.copy(), "calls": self.calls.copy()}

    def restored(self, data, laps):
        other = copy(self)
        other.acted = [0] * 6
        other.calls = ["", ""]
        if "strategy" not in data:
            return other
        raw = data["strategy"]
        if type(raw) is not dict or raw.keys() != self.record().keys():
            raise ValueError("Invalid strategy save.")
        if (type(raw["team"]) is not list or [strategists.Strategist.read(r) for r in raw["team"]] != self.team
                or type(raw["level"]) is not int or raw["level"] != self.level or raw["delegate"] is not self.delegate
                or type(raw["acted"]) is not list or len(raw["acted"]) != 6
                or any(type(n) is not int or not 0 <= n <= laps for n in raw["acted"])
                or type(raw["calls"]) is not list or len(raw["calls"]) != 2
                or any(type(c) is not str or (c and c not in RADIO) for c in raw["calls"])):
            raise ValueError("Invalid race strategy state.")
        other.acted = raw["acted"].copy()
        other.calls = raw["calls"].copy()
        return other
