"""Driver temperament, team advice and pressure in GP1 race weekends.

The desk exposes observations, never the underlying personality ratings.
All clocks use simulation seconds. Personality draws are local to each driver.
"""
from dataclasses import dataclass, field, fields
from math import sin
from random import Random

# Confidence, morale, pressure, frustration, shock and championship stakes.
FRESH = (0.60, 0.60, 0.10, 0.0, 0.0, 0.0)
PRESSURE_TEST = (
    (0.42, 0.51, 0.79, 0.10, 0.0, 0.0),
    (0.62, 0.47, 0.45, 0.81, 0.0, 0.0),
) + (FRESH,) * 4
ORDERS = {
    "encourage": "Encourage", "calm": "Calm down", "press": "Apply pressure",
    "focus": "Stay focused", "home": "Bring it home", "quiet": "Leave alone",
}
GUIDANCE = {
    "Settled": ("Holding a steady rhythm.", "Give the driver space or ask for a measured attack."),
    "Confident": ("Committing early and finding gaps.", "A good moment to attack if the car can take it."),
    "Under pressure": ("Late corrections are creeping in.", "Calm the driver down before asking for more."),
    "Frustrated": ("Trying to force a move.", "Ask for focus or give the driver space."),
    "Shaken": ("Tentative since the incident.", "Encourage the driver to rebuild confidence."),
    "Overwhelmed": ("Struggling to judge braking points.", "Calm the driver down or bring the car home."),
    "Hesitant": ("Backing out of moves early.", "Encourage the driver before asking for a pass."),
}
CUES = ("Clear track", "Car closing", "Teammate closing", "Holding off a rival",
        "Stuck in traffic", "Pass fell through", "Car trouble", "Rain", "Driver fatigue",
        "Title fight", "Final lap", "Qualifying", "Incident", "In the pits",
        "Grid tension", "Clean pass", "Near miss", "Rival nearby", "Team dispute", "Chassis flex")


def _unit(value):
    return min(1.0, max(0.0, value))


def _check(ok):
    if not ok:
        raise ValueError("Invalid driver psychology")


def _number(value, limit=1.0):
    return type(value) in (int, float) and 0 <= value <= limit


def read_setup(rows, size=6):
    _check(type(rows) in (tuple, list) and len(rows) == 6)
    for row in rows:
        _check(type(row) in (tuple, list) and len(row) == size and all(map(_number, row)))
    return tuple(tuple(row) for row in rows)


@dataclass(frozen=True, slots=True)
class Temperament:
    composure: float
    aggression: float
    bravery: float
    patience: float
    resilience: float
    discipline: float

    @classmethod
    def for_driver(cls, entry):
        rng = Random("GP1 temperament " + entry.name)
        return cls(rng.uniform(0.26, 0.94), entry.aggression, *(rng.uniform(0.22, 0.94) for _ in range(4)))


@dataclass(slots=True)
class Mind:
    name: str
    traits: Temperament
    confidence: float = FRESH[0]
    morale: float = FRESH[1]
    pressure: float = FRESH[2]
    frustration: float = 0.0
    shock: float = 0.0
    stakes: float = 0.0
    cue: str = "Grid tension"
    order: str = "quiet"
    remaining: float = 0.0
    cooldown: float = 0.0
    serial: int = 0
    response: str = ""
    rival: int = -1
    trapped: float = 0.0
    incident_wait: float = 0.0
    reported: str = "Settled"
    silence: float = 0.0
    strain: float = field(init=False)
    commitment: float = field(init=False)
    style: int = field(init=False)
    pace_factor: float = field(init=False)

    def __post_init__(self):
        self.assess()

    @property
    def mood(self):
        if self.shock >= 0.38:
            return "Shaken"
        if self.pressure >= 0.87 or self.strain >= 0.71:
            return "Overwhelmed"
        if self.frustration >= 0.54:
            return "Frustrated"
        if self.pressure >= 0.56:
            return "Under pressure"
        if self.confidence < 0.39 or self.morale < 0.32:
            return "Hesitant"
        return "Confident" if self.confidence >= 0.71 else "Settled"

    @property
    def quote(self):
        from .radio_data import MOOD_LINES

        return MOOD_LINES[self.mood]

    @property
    def report(self):
        return GUIDANCE[self.mood][0]

    @property
    def advice(self):
        return GUIDANCE[self.mood][1]

    @property
    def uptake(self):
        return 0.38 if self.response == "Reluctant" else 0.65 + 0.35 * self.traits.discipline

    def assess(self):
        p = self.traits
        stress = self.pressure * (1.18 - 0.47 * p.composure) + 0.38 * self.frustration
        stress += 0.47 * self.shock + 0.38 * (0.60 - self.confidence) + 0.22 * (0.60 - self.morale)
        self.strain = _unit((stress - 0.48) * 1.55)
        if self.order == "focus":
            self.strain *= 1 - 0.58 * self.uptake
        intent = 0.42 * p.aggression + 0.30 * p.bravery + 0.28 * self.confidence
        intent += 0.30 * self.frustration - 0.46 * self.shock - 0.23 * self.strain * (1 - p.bravery)
        shift = {"press": 0.36, "calm": -0.17, "focus": -0.06, "home": -0.58}.get(self.order, 0)
        self.commitment = _unit(intent + shift * self.uptake)
        self.style = 0 if self.commitment < 0.36 else 2 if self.commitment > 0.76 else 1
        caution = 0.048 * self.uptake if self.order == "home" else 0
        self.pace_factor = 1 - caution - 0.041 * self.strain - 0.038 * self.shock
        self.pace_factor -= 0.05 * max(0.0, 0.48 - self.confidence)

    def controls(self, ticks, gas, brake, steer, fatigue):
        """Turn-in and pedal errors grow when a tired driver loses concentration."""
        load = min(1.0, self.strain * (1 + 0.65 * fatigue))
        wave = sin(ticks * 0.035 + self.traits.bravery * 6)
        brake *= 1 - load * 0.095 * (0.5 + 0.5 * wave)
        if brake < 0.05 and gas > 0.05:
            gas = _unit(gas + load * (self.commitment - 0.55) * (0.12 + 0.10 * wave))
        steer = max(-1.0, min(1.0, steer + load * 0.022 * wave))
        return gas, brake, steer, 1 - load * 0.26

    def tell(self, job, trust=0.62):
        if job == "quiet":
            self.order, self.remaining, self.response = "quiet", 0.0, ""
        else:
            self.order, self.remaining, self.cooldown = job, 45.0, 12.0
            self.serial += 1
            conflict = ((job == "press" and (self.pressure > 0.68 or self.shock > 0.3))
                        or (job in ("home", "calm") and self.frustration > 0.55))
            willing = 0.60 * self.traits.discipline + 0.40 * self.morale + 0.55 * (trust - 0.62)
            self.response = "Reluctant" if willing < (0.66 if conflict else 0.28) else "Understood"
            self.morale = _unit(self.morale + (-0.035 if self.response == "Reluctant" else 0.01))
        self.assess()

    def incident(self, severity=1.0):
        if self.incident_wait and (severity < 0.7 or self.cue != "Near miss"):
            return
        self.incident_wait = 6.0
        self.cue = "Incident" if severity >= 0.7 else "Near miss"
        self.shock = _unit(self.shock + severity * (0.92 - 0.37 * self.traits.resilience))
        self.confidence = _unit(self.confidence - 0.23 * severity)
        self.pressure = _unit(self.pressure + 0.29 * severity)
        self.assess()

    def lap(self, valid, best):
        if not valid:
            self.incident(0.75)
        else:
            self.confidence = _unit(self.confidence + (0.046 if best else 0.018) * (1 - self.shock))
            self.frustration *= 0.80
            self.shock *= 0.70
            self.assess()

    def advance(self, load, cue, blocked=False):
        """Half-second observation. Pressure responds faster than confidence."""
        p = self.traits
        self.cooldown = max(0.0, self.cooldown - 0.5)
        self.incident_wait = max(0.0, self.incident_wait - 0.5)
        self.silence = max(0.0, self.silence - 0.5)
        if not self.incident_wait:
            self.cue = cue
        self.shock *= 1 - (0.009 + 0.020 * p.resilience)
        self.frustration = _unit(self.frustration + (0.028 * (1 - p.patience) if blocked else -0.009))
        target = load + 0.19 * self.frustration + 0.40 * self.shock + 0.17 * (0.6 - self.morale)
        if self.remaining:
            gain = self.uptake
            if self.order == "calm":
                target -= 0.39 * gain
                self.frustration = max(0.0, self.frustration - 0.018 * gain)
            elif self.order == "focus":
                self.frustration = max(0.0, self.frustration - 0.013 * gain)
            elif self.order == "encourage":
                self.confidence += max(0, 0.76 - self.confidence) * 0.018 * gain
                self.shock *= 1 - 0.016 * gain
            elif self.order == "press":
                target += 0.27 * gain
            elif self.order == "home":
                target -= 0.22 * gain
            self.remaining -= 0.5
            if self.remaining <= 0:
                self.tell("quiet")
        self.pressure += (_unit(target * (1.19 - 0.31 * p.composure)) - self.pressure) * 0.048
        self.confidence += (0.42 + 0.30 * self.morale - self.confidence) * (0.001 + 0.002 * p.resilience)
        self.assess()

    def to_dict(self):
        return {f.name: getattr(self, f.name) for f in fields(self) if f.init and f.name != "traits"}

    @classmethod
    def from_dict(cls, raw, expected, i):
        _check(type(raw) is dict and raw.keys() == expected.to_dict().keys())
        _check(raw["name"] == expected.name and raw["stakes"] == expected.stakes)
        for key in ("confidence", "morale", "pressure", "frustration", "shock", "stakes"):
            _check(_number(raw[key]))
        for key, cap in (("remaining", 45), ("cooldown", 12), ("incident_wait", 6), ("trapped", 60), ("silence", 25)):
            _check(_number(raw[key], cap) and raw[key] % 0.5 == 0)
        _check(type(raw["rival"]) is int and -1 <= raw["rival"] < 6 and raw["rival"] != i)
        _check(raw["reported"] in GUIDANCE and raw["cue"] in CUES and raw["order"] in ORDERS)
        _check(type(raw["serial"]) is int and raw["serial"] >= 0)
        if raw["order"] == "quiet":
            _check(not raw["remaining"] and raw["response"] == "")
            _check((not raw["cooldown"] or raw["serial"]) and (i < 2 or not raw["serial"]))
        else:
            _check(i < 2 and raw["serial"] and raw["remaining"] and raw["response"] in ("Understood", "Reluctant"))
            _check(raw["cooldown"] == max(0, raw["remaining"] - 33))
        return cls(traits=expected.traits, **raw)


def _new(driver, row):
    return Mind(driver.name, Temperament.for_driver(driver), *row)


def fit(run, rows):
    run.mind_setup = read_setup(rows) if rows is not None else None
    for i, car in enumerate(run.cars):
        car.mind = _new(run.field[i], run.mind_setup[i] if rows is not None else FRESH)


def state(w, i):
    if w.tyre_run:
        return w.tyre_run.cars[i].mind
    from .grand_prix import FIELD

    entry = w.race_options().get("field", FIELD)[i]
    return _new(entry, w.mind_setup[i] if w.mind_setup else FRESH)


def available(w, i, job):
    if type(i) is not int or i not in (0, 1) or job not in ORDERS or w.phase != "live":
        return False
    if i not in w.gp.race.active:
        return False
    m = state(w, i)
    return m.order != job and (job == "quiet" or not m.cooldown)


def order(w, i, job):
    if available(w, i, job):
        m = state(w, i)
        support = w.gp.personnel.support(i) if w.gp.personnel else 0
        m.tell(job, _unit(w.gp.relationships.trust[i] + support))
        w.gp.post(f"{7 + i:02}  {ORDERS[job]}" + (f" / {m.response}" if m.response else ""), "team")


def _traffic(run, i, mind):
    race = run.race
    if race.elapsed < 4:
        return 0.16, "Grid tension"
    pos = race.distance[i]
    nearby = {k: race.distance[k] - pos for k in race.active if k != i and not run.pits.visits[k]}
    rival = min((k for k, gap in nearby.items() if 0 < gap < 18), key=nearby.get, default=-1)
    load, cue = 0.0, "Clear track"
    if mind.rival != rival:
        last = nearby.get(mind.rival)
        if last is not None and mind.trapped >= 2:
            if -30 < last < 0:
                mind.confidence = _unit(mind.confidence + 0.08)
                mind.frustration *= 0.35
                load, cue = 0.04, "Clean pass"
            elif last >= 18 and run.tactics[i] == "race":
                mind.frustration = _unit(mind.frustration + 0.24 * (1 - mind.traits.patience))
                load, cue = 0.28, "Pass fell through"
        mind.rival, mind.trapped = rival, 0.0
    if rival >= 0 and not (run.tactics[i] == "hold" and rival == i ^ 1):
        mind.trapped = min(60, mind.trapped + 0.5)
        if mind.trapped >= 4:
            load, cue = 0.24, "Stuck in traffic"
    else:
        mind.trapped = 0.0
    for k, gap in nearby.items():
        if not -35 < gap <= 0 or (run.tactics[i] == "yield" and k == i ^ 1):
            continue
        closing = _unit((run.cars[k].speed - run.cars[i].speed) / 6)
        threat = _unit(1 + gap / 35) * (0.55 + 0.24 * closing + 0.10 * (k == i ^ 1))
        if threat > load:
            load = threat
            cue = "Teammate closing" if k == i ^ 1 else "Car closing" if closing else "Holding off a rival"
    driver = run.pack.drivers[i]
    if driver.risk > 0.92 and driver.speed_along > 15 and driver.brake > 0.6:
        mind.incident(0.34)
    return load, cue


def sample(run, i, pace, in_pit):
    """Observe physical gaps and events, never sampling a second driver's internal state."""
    car = run.cars[i]
    mind = car.mind
    race = hasattr(run, "race")
    if in_pit:
        mind.rival, mind.trapped = -1, 0.0
        mind.advance(0.03, "In the pits")
        return
    effects = [(0.34 * mind.stakes, "Title fight"),
               (0.30 * run.weather.rain, "Rain"),
               (0.34 * car.physio.impairment, "Driver fatigue")]
    if getattr(car, "flex", None) and car.flex.distress:
        effects.append((0.48 * car.flex.distress, "Chassis flex"))
        mind.confidence = _unit(mind.confidence - 0.001 * car.flex.distress)
    if race:
        effects.append(_traffic(run, i, mind))
        effects.append((run.relationships.pressure(i), "Rival nearby"))
        if i < 2 and run.politics.satisfaction[i] < 0.5:
            effects.append(((0.50 - run.politics.satisfaction[i]) * 0.55, "Team dispute"))
        if run.lap == run.laps:
            effects.append((0.13, "Final lap"))
        if run.health[i].urgent or car.thermal.protected or car.lube.warning or car.brakes.failed:
            effects.append((0.43, "Car trouble"))
    else:
        if car.contact:
            mind.incident()
        if run.qualifying:
            effects.append((0.36 if len(run.times[i]) == 2 else 0.19, "Qualifying"))
    if getattr(run, "world_setup", None):
        from .paddock.profiles import pressure

        effects.append(pressure(run, i))
    peak, cue = max(effects, key=lambda item: item[0])
    load = 0.09 + 0.065 * pace + sum(value for value, _ in effects)
    if i < 2 and run.personnel:
        load -= run.personnel.relief(i) * min(1.0, load * 1.6)
        # Develop confidence on track. Reopening a grid must never stack bonuses.
        mind.confidence = _unit(mind.confidence + 0.002 * run.personnel.support(i))
    mind.advance(load, cue if peak > 0.06 or cue == "Clean pass" else "Clear track", mind.trapped >= 4)
    if race and i < 2 and not mind.silence and mind.reported != mind.mood:
        mind.reported, mind.silence = mind.mood, 25.0
        run.post(f"{7 + i:02}  {mind.mood}, check Ins", "team")


def between(run):
    """Pressure fades during the break. Carried confidence depends on the last outing."""
    rows = []
    for car in run.cars:
        m = car.mind
        retained = 0.50 - 0.28 * m.traits.resilience
        rows.append((m.confidence, m.morale, 0.08 + m.pressure * retained,
                     m.frustration * retained, m.shock * retained, m.stakes))
    return tuple(rows)


def for_round(season):
    from .championship import CALENDAR
    from .grand_prix import POINTS

    left = len(CALENDAR) - len(season.records)
    form = season.driver_form
    if getattr(season, "register", None):
        from .paddock.profiles import form as driver_forms

        form = driver_forms(season)
    if form is None and left > 3:
        return None
    stakes = [0.0] * 6
    if 1 <= left <= 3:
        table = season.standings()
        reg = getattr(season, "register", None)
        maximum = reg.scale[0] if reg else POINTS[0]
        contenders = [r for r in table if table[0].points - r.points <= left * maximum]
        if len(contenders) > 1:
            for row in contenders:
                if reg and reg.filed:
                    if row.index in reg.filed.people:
                        stakes[reg.filed.people.index(row.index)] = 1 / left
                elif row.index < 6:
                    stakes[row.index] = 1 / left
    return tuple((*(form[i] if form else FRESH[:2]), 0.10 + stakes[i] * 0.25, 0, 0, stakes[i]) for i in range(6))


def after_race(gp, result):
    """Only confidence and morale survive sign-off. Use the final, penalised classification."""
    rows = []
    for i, car in enumerate(gp.cars):
        m = car.mind
        rank = result.order.index(i)
        outcome = -0.15 if result.finish[i] is None else (0.16, 0.09, 0.05, 0, -0.04, -0.07)[rank]
        if result.finish[i] is not None:
            outcome += 0.018 * (result.grid.index(i) - rank)
        confidence = _unit(0.60 + 0.68 * (m.confidence - 0.60) + outcome - 0.08 * m.shock)
        morale = _unit(0.60 + 0.80 * (m.morale - 0.60) + outcome - 0.055 * m.frustration)
        rows.append((confidence, morale))
    return tuple(rows)


def winter(previous, entries):
    if not previous.season.driver_form:
        return None
    by_name = dict(zip(previous.names, previous.season.driver_form, strict=True))
    return tuple(tuple(0.60 + (n - 0.60) * 0.45 for n in by_name.get(e.name, FRESH[:2])) for e in entries)

