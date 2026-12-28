"""The six-car Grand Prix, advanced in fixed steps independently of presentation."""

import random
from collections import deque
from dataclasses import dataclass

from . import (
    electrical,
    engine_life,
    fuel_delivery,
    hydraulics,
    intelligence,
    mechanics,
    npc_contact,
    personnel,
    physiology,
    politics,
    production,
    psychology,
    relationships,
    steering,
    wheel_recovery,
)
from .aerodynamics import fit_wings
from .allocation import Allocation
from .brake_setup import check_pair as check_brakes
from .brakes import fit_brakes
from .classification import DT, Classification
from .cooling import OIL_RESET, OIL_WARN
from .damage import Reliability
from .driver_gestures import note_contact
from .engine_specs import fit_engines
from .engineering import prepare_grid
from .evolution import Surface
from .formation import FormationLap
from .gear_setup import fit_gears
from .ground_effect import fit_floors
from .internals import CRITICAL, WARN
from .launch import Launch
from .officiating import STRIKE_LIMIT, Officiating, wrong_way_motion
from .pack import Pack, grid
from .period_timing import TACTICS, RaceTiming
from .spectator_events import SpectatorEvents
from .stint import MIX
from .strategy import PitLane
from .sunlight import RACE_HOUR, Climate
from .suspension import complete_grid, fit_suspensions
from .thermal import CoolantReadings, fit_cooling, sample
from .weather import Weather, make_forecast

DISTANCES = (1, 3, 5, 10, 20, 30, 50)
POINTS = (9, 6, 4, 3, 2, 1)
TEAMS = ("Wren Racing", "Vela Corse", "Ecurie Nord")
PACE = ("Save", "Normal", "Push")
ORDERS = ("Race", "Defend", "Hold", "Let by")
BLACK_FLAG_LIMIT = 3
# No ratings displayed in the pit wall. Pace, discipline, and willingness
# to attack instead emerge in the sector times and in the driver's decisions.


@dataclass(frozen=True)
class Entry:
    name: str
    skill: float
    scatter: float
    aggression: float

    @property
    def short(self):
        return self.name.split()[-1].upper()


@dataclass
class BlackFlag:
    missed_entries: int = 0
    box_requested: bool = False


FIELD = (
    Entry("Kit Arden", 0.977, 0.012, 0.65),
    Entry("Luca Bellini", 0.969, 0.018, 0.76),
    Entry("Enzo Valli", 0.986, 0.020, 0.84),
    Entry("Otto Rehm", 0.941, 0.009, 0.38),
    Entry("Marc Duret", 0.965, 0.013, 0.54),
    Entry("Yves Perrin", 0.953, 0.023, 0.73),
)


def familiarity(laps):
    """The first three valid practice laps each add 0.3% to target pace."""
    return 1.0 + min(3, max(0, laps)) * 0.003


def starting_order(seed):
    order = list(range(6))
    random.Random(seed).shuffle(order)
    return order


class GrandPrix:
    """Car indices stay fixed. Only the starting order and standings are permuted."""

    def __init__(
        self,
        practice,
        laps,
        seed,
        plans=None,
        mixes=None,
        weather="dry",
        reliability="normal",
        *,
        order=None,
        learned=None,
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
        mechanics_setup=None,
        strategist_setup=None,
        relationship_setup=None,
        politics_setup=None,
        allocation=None,
        surface=None,
        start_hour=RACE_HOUR,
        launch_plans=None,
        formation=False,
        engines=None,
        training=None,
        world_setup=None,
        support=False,
        delegate=False,
        human=None,
    ):
        self.practice = practice
        self.world_setup = world_setup
        self.campaign = support or world_setup is not None
        self.control = None
        if world_setup and "facilities" in world_setup:
            from .paddock.control import Control

            self.control = Control()
        self.track = practice.road.track
        if human is not None and (type(human) is not int or human not in (0, 1) or delegate):
            raise ValueError("Choose car 07 or 08 in a standalone Grand Prix.")
        self.human = human
        self.seed, self.laps = seed, laps
        self.start = starting_order(seed) if order is None else list(order)
        if sorted(self.start) != list(range(len(FIELD))):
            raise ValueError("Each driver must have exactly one grid slot.")
        self.familiarity = [familiarity(n) for n in (learned or [0] * len(FIELD))]
        slots = grid(self.track)
        self.cars = [slots[self.start.index(i)] for i in range(6)]
        self.field, self.teams, self.designs = prepare_grid(self.cars, field, teams, designs)
        self.wings = fit_wings(self.cars, wings)
        production.install(self, hardware)
        self.era = era
        self.team_engine = fit_engines(self.cars, team_engine, era, self.world_setup)
        self.ground = ground
        self.floors = fit_floors(self.cars, ground, era)
        self.suspension = fit_suspensions(self.cars, suspension)
        self.race = Classification(self.track, laps, self.cars)
        self.period_timing = RaceTiming(getattr(era, "year", 1967), self.start) if world_setup is not None else None
        self.spectator_events = SpectatorEvents()
        self.pack = Pack(
            practice.road, self.cars, [e.skill for e in self.field], variation_seed=seed
        )
        from . import race_learning

        race_learning.install(self, practice, training)
        self.scale = min(1.0, practice.best.pace) if practice.best else 0.76
        self.rng = random.Random(seed)
        self.variation = [0.0] * 6
        self.pace = [1] * 6
        self.tactics = ["race"] * 6
        self.temperature = CoolantReadings(self.cars)
        self.cooling = [False] * 6
        self.warned = [False] * 6
        self.effective = [1.0] * 6
        self.instructions = ["race"] * 6
        self.board = deque(maxlen=160)
        self.countdown = 360
        self.steps = 0
        self.contacts = 0
        self.incidents = {}
        self.reasons = [""] * 6
        self.officiating = Officiating(len(self.cars))
        self.black_flags = {}
        self.black_flag_returns = set()
        self.last_progress = [0.0] * 6
        self.last_gate = [0] * 6
        self.fastest = None
        self.auto_pause = False
        self.alert = False
        self.last_order = list(self.start)
        self.weather = Weather(self.track, make_forecast(weather, seed, laps, practice))
        self.climate = Climate(self.weather, start_hour)
        check_brakes(brake_setup)
        self.brake_setup = brake_setup
        self.brake_failures = reliability != "off"
        fit_brakes(self)
        fit_gears(self, gear_setup, reliability)
        fit_cooling(self, cooling_setup, oil_setup)
        self.surface = surface.copy() if surface is not None else Surface(self.track)
        self.sliding_report = [-100.0] * 2
        self.reliability = Reliability(self, reliability)
        self.health = self.reliability.cars
        engine_life.install(self, engines, "Race", delegate=delegate)
        if reliability == "trial" and self.engines:
            # A reproducible weak plug in the fault demonstration. Pre-race
            # stock stays untouched, so restarting repeats the same exercise.
            plug = self.cars[0].ignition.plugs[3]
            plug.wear = max(0.93, plug.wear)
            plug.fouling = max(0.62, plug.fouling)
        trial = reliability == "trial" and self.engines is not None
        fuel_delivery.fit(self, fuel_setup, trial=trial)
        electrical.fit(self, electrical_setup, trial=trial)
        hydraulics.fit(self, hydraulic_setup, trial=trial)
        steering.fit(self, steering_setup, trial=trial)
        physiology.fit(self, fitness_setup)
        psychology.fit(self, mind_setup)
        self.personnel = personnel.Crew.read(personnel_setup) if personnel_setup is not None else None
        self.relationships = relationships.Relations(relationship_setup)
        self.relationship_setup = self.relationships.record() if relationship_setup is not None else None
        if self.world_setup:
            from .paddock.world import fit
            fit(self)
        elif support:
            complete_grid(self.cars)
        self.hazards = self.reliability.hazards
        self.wheel_obstructions = ()
        self.wheel_pickups = ()
        self.npc_hits = ()
        from .intervention import for_track

        self.rescue = for_track(self.track)
        # Restart the race from the post-qualifying stock, including practice wear.
        self.allocation = allocation.copy() if allocation is not None else Allocation()
        self.crews = mechanics.grid(seed, mechanics_setup)
        self.mechanics_setup = [crew.record() for crew in self.crews]
        self.intel = (
            intelligence.Desk(seed, strategist_setup, getattr(era, "year", 1967), delegate)
            if strategist_setup is not None else None
        )
        self.pits = PitLane(self, plans, mixes)
        self.stints = self.pits.stints
        self.launch = Launch(self, launch_plans)
        self.formation = FormationLap(self) if formation else None
        self.politics = politics.Politics.read(politics_setup) if politics_setup is not None else politics.Politics()
        self.politics_setup = self.politics.to_dict()
        self.politics.grid(self)
        if delegate and self.politics.priority >= 0:
            self.order(1 - self.politics.priority, "hold")
        self.post(f"{self.teams[0]} on the grid", "team")
        if self.formation:
            self.post("Formation lap. Warm the tyres and hold station.", "team")
        if self.weather.wet:
            self.post("Wet start, treaded tyres advised", "pit")

    @property
    def lap(self):
        return min(self.laps, 1 + max(t.laps for t in self.race.timers))

    def post(self, message, kind="race"):
        self.board.appendleft((self.race.elapsed, message, kind))
        if kind == "alert" and self.auto_pause:
            self.alert = True

    def black_flag(self, i, *, reason=None):
        """Order one active car to return to its garage."""
        if type(i) is not int or i not in self.race.active or i in self.black_flags or self.countdown:
            return False
        self.black_flags[i] = BlackFlag()
        if reason:
            self.reliability.log.append((self.race.elapsed, i, f"Black flag. {reason}."))
            self.post(f"{i + 7:02}  {reason}.")
        self.post(f"{i + 7:02}  Black flag. Return to the pits.", "alert")
        return True

    def _review_offences(self, i, start, missed_checkpoint, contact):
        if i in self.black_flags:
            return
        car = self.cars[i]
        reverse, forward = 0.0, False
        if not contact and not car.contact:
            tangent = self.pack.road.tangent[self.pack.drivers[i].index]
            reverse, forward = wrong_way_motion(start, (car.x, car.y), tangent, DT)
        offence = self.officiating.review(i, reverse, forward=forward, missed_checkpoint=missed_checkpoint)
        if offence is None:
            return
        if offence.black_flag:
            self.black_flag(i, reason=offence.reason)
        else:
            warning = f"Warning {offence.strikes}/{STRIKE_LIMIT}. {offence.reason}."
            self.reliability.log.append((self.race.elapsed, i, f"Race Control. {warning}"))
            self.post(f"{i + 7:02}  {warning}")

    def acknowledge_black_flag(self, i):
        """The human driver can request guided pit entry for a pending order."""
        if type(i) is not int or i != self.human or i not in self.race.active:
            return False
        order = self.black_flags.get(i)
        if order is None or order.box_requested:
            return False
        visit = self.pits.visits[i]
        if visit and visit.phase not in ("out", "merge"):
            return False
        order.box_requested = True
        self.post(f"{i + 7:02}  Returning to the pits", "pit")
        return True

    def _miss_black_flag_entry(self, i):
        order = self.black_flags[i]
        order.missed_entries += 1
        if order.missed_entries >= BLACK_FLAG_LIMIT:
            self._disqualify(i)
        else:
            self.post(f"{i + 7:02}  Black flag. Pit entries missed {order.missed_entries}/{BLACK_FLAG_LIMIT}.")

    def _disqualify(self, i, *, returned=False):
        del self.black_flags[i]
        self.reasons[i] = "Disqualified"
        engine_life.capture(self, i)
        self.race.retire(i, disqualified=True)
        visit = self.pits.visits[i]
        if visit and visit.black_flag:
            self.pits.visits[i] = None
        if returned:
            self.black_flag_returns.add(i)
        if self.fastest and self.fastest[0] == i:
            self.fastest = min(
                ((j, timer.best) for j, timer in enumerate(self.race.timers)
                 if timer.best is not None and self.reasons[j] != "Disqualified"),
                key=lambda entry: entry[1], default=None,
            )
        self.reliability.log.append((self.race.elapsed, i, self.reasons[i]))
        detail = "returned to the pits" if returned else "failed to return to the pits"
        self.post(f"{i + 7:02}  Disqualified, {detail}", "alert")

    def _clear_inactive_black_flags(self):
        for i in self.black_flags.keys() - self.race.active:
            del self.black_flags[i]
            visit = self.pits.visits[i]
            if visit and visit.black_flag:
                self.pits.visits[i] = None

    def set_pace(self, i, mode):
        if i not in (0, 1) or i == self.human or i not in self.race.active or mode not in range(3):
            return
        if self.period_timing and self.period_timing.defer(self, i, "pace", mode, self.pace[i]):
            return
        self._set_pace(i, mode)

    def _set_pace(self, i, mode):
        if self.pace[i] != mode:
            self.pace[i] = mode
            self.cars[i].physio.pace = mode
            self.post(f"{i + 7:02}  {PACE[mode]} pace", "team")

    def set_oil_save(self, i, save):
        """Request earlier shifts. Automatic lubrication protection always takes priority."""
        if i not in (0, 1) or i not in self.race.active or type(save) is not bool:
            return
        if self.period_timing and self.period_timing.defer(self, i, "revs", save, self.cars[i].lube.save):
            return
        self._set_oil_save(i, save)

    def _set_oil_save(self, i, save):
        oil = self.cars[i].lube
        if oil.save != save:
            oil.save = save
            message = "Short shift to save oil" if save else "Normal revs requested"
            self.post(f"{i + 7:02}  {message}", "team")

    def running_pace(self, i):
        oil = self.cars[i].lube
        return 0 if self.cooling[i] or oil.protected or oil.save else self.pace[i]

    def order(self, i, tactic, *, loan=False):
        if i not in (0, 1) or i == self.human or i not in self.race.active or tactic not in TACTICS:
            return
        if loan and tactic != "yield":
            return
        if self.period_timing and self.period_timing.defer(
            self, i, "tactic", (tactic, loan), (self.tactics[i], False)
        ):
            return
        self._set_tactic(i, tactic, loan=loan)

    def _set_tactic(self, i, tactic, *, loan):
        if tactic in ("yield", "hold") and 1 - i not in self.race.active:
            return
        if tactic == "yield" and self.race.order.index(i) > self.race.order.index(1 - i):
            self.post(f"{7 + i:02}  Already behind teammate", "team")
            return
        r = self.relationships
        if loan and (tactic != "yield" or r.owed != -1 or r.settled):
            return
        if tactic == self.tactics[i] and tactic == "yield":
            return
        if not r.request(self, i, tactic, loan):
            return
        if tactic == "yield" or (tactic == "hold" and self.tactics[1 - i] == "yield"):
            self.tactics[1 - i] = "race"
        self.tactics[i] = tactic
        if tactic == "hold":
            self.politics.sacrifice(self, i)
        self.post(
            f"{7 + i:02}  "
            + {
                "race": "Free to race",
                "defend": "Defend position",
                "hold": "Avoid fighting teammate",
                "yield": f"Let {8 - i:02} through when close",
            }[tactic],
            "team",
        )

    def set_mix(self, i, mode, *, report=False):
        if i not in (0, 1) or i not in self.race.active or mode not in range(3):
            return
        if self.period_timing and self.period_timing.defer(self, i, "mix", mode, self.stints[i].mixture):
            return
        self._set_mix(i, mode, report=report)

    def _set_mix(self, i, mode, *, report):
        self.pits.mix(i, mode)
        if report:
            self.post(f"{7 + i:02}  {MIX[mode]} mixture", "team")

    def _pit_boards(self, events, before):
        timing, race = self.period_timing, self.race
        crossings = [i for i in before if events[i] and timing.at_line(race, i, events[i])]
        for i in sorted(crossings, key=lambda i: -race.timers[i].elapsed):
            if i >= 2 or i not in race.active or self.pits.visits[i] or not timing.pending[i]:
                continue
            orders = timing.take_orders(i)
            self.post(f"{7 + i:02}  Pit board read", "team")
            if "pace" in orders:
                self._set_pace(i, orders["pace"])
            if "tactic" in orders:
                tactic, loan = orders["tactic"]
                self._set_tactic(i, tactic, loan=loan)
            if "mix" in orders:
                self._set_mix(i, orders["mix"], report=True)
            if "revs" in orders:
                self._set_oil_save(i, orders["revs"])

    def _orders(self):
        # A temperature budget makes a push useful in short bursts. All six
        # drivers must back off when hot, including computer-managed opponents.
        race = self.race
        for i in race.active:
            if self.pits.visits[i]:
                if self.relationships.engaged == i:
                    self.relationships.engaged = -1
                continue
            entry = self.field[i]
            if i >= 2:
                pos = race.order.index(i)
                gap = race.distance[race.order[pos - 1]] - race.distance[i] if pos else 1e6
                behind = race.distance[i] - race.distance[race.order[pos + 1]] if pos < 5 else 1e6
                attack_gap = 20 + entry.aggression * 30 + 8 * (self.cars[i].mind.commitment - 0.5)
                attack = 0 < gap < attack_gap or self.lap == self.laps
                self.tactics[i] = "defend" if 0 < behind < 18 and gap > 18 else "race"
                oil = self.cars[i].lube
                oil.save = oil.warning or oil.protected or self.cars[i].internals.severity >= CRITICAL
                heat = self.cars[i].thermal
                if heat.coolant > 104 or heat.oil >= OIL_WARN or (
                    self.pace[i] == 0 and (heat.coolant > 87 or heat.oil > OIL_RESET)
                ):
                    self.pace[i] = 0
                else:
                    self.pace[i] = 2 if attack and race.elapsed > 4 else 1
                s = self.stints[i]
                short = self.pits.short(i)
                if (
                    short
                    or oil.save
                    or s.wear > 0.97
                    or self.health[i].urgent
                    or self.cars[i].physio.impairment > 0.42
                    or self.cars[i].brakes.coast > 0.3
                    or self.pits.tyre_stop(i)
                    or max(s.rubber.grain) >= 0.35
                ):
                    self.pace[i] = 0
                s.mixture = 0 if short else 1

            pace = self.running_pace(i)
            factor = (0.885, 1.0, 1.053)[pace]
            order = self.tactics[i]
            if i < 2 and order in ("yield", "hold"):
                mate = 1 - i
                diff = race.distance[i] - race.distance[mate]
                if mate not in race.active:
                    self.tactics[i] = order = "race"
                    self.relationships.engaged = -1
                elif order == "yield" and self.pits.visits[mate]:
                    self.relationships.engaged = -1
                    order = "race"
                elif order == "yield":
                    if diff < -5:
                        self.tactics[i] = order = "hold"
                        self.relationships.swapped(self, i)
                        self.post(f"{7 + i:02}  Swap complete, holding", "team")
                    elif diff < 60:
                        self.relationships.engaged = i
                        # Slow on track and give space. Never change ranks or
                        # positions directly, so a rival can also take advantage.
                        factor = min(factor, 0.79)
                    else:
                        order = "race"
                if order == "hold" and -28 < diff < -1:
                    factor = min(factor, (0.84, 0.97, 1.0)[self.pace[mate]])
            self.instructions[i] = order
            self.effective[i] = (
                self.scale
                * (1 - 0.11 * self.cars[i].brakes.coast)
                * self.cars[i].corner_factor
                * self.health[i].pace_factor
                * self.cars[i].mind.pace_factor
                * (1 - 0.065 * self.cars[i].physio.impairment)
                * min(
                    1.045,
                    min(1.04, (entry.skill + self.variation[i]) * factor * self.familiarity[i])
                    * self.stints[i].pace_factor,
                )
            )

    def _temperature(self):
        # Resolve airflow before applying new orders or retiring a car.
        running = [j for j in self.race.active if not self.pits.visits[j]]
        for i in self.race.active:
            c = self.cars[i]
            brakes = c.brakes
            if i < 2:
                if max(brakes.crack) >= 0.04 and brakes.warning < 2:
                    k = brakes.crack.index(max(brakes.crack))
                    wheel = ("FL", "FR", "RL", "RR")[k]
                    self.post(f"{i + 7:02}  {wheel} disc cracked, box for brakes", "alert")
                    brakes.warning = 2
                elif not brakes.warning and max(brakes.fade) >= 0.08:
                    self.post(f"{i + 7:02}  Brake fade, lift and coast", "alert")
                    brakes.warning = 1
                elif brakes.warning == 1 and not brakes.coast:
                    self.post(f"{i + 7:02}  Brakes cooled", "team")
                    brakes.warning = 0
            oil = c.lube
            engine = c.internals
            before = engine.wear.copy() if i < 2 else None
            warned, limited = oil.warning, oil.protected
            heat = sample(
                self, i, running, self.pace[i], failures=self.reliability.mode != "off",
                in_pit=bool(self.pits.visits[i]),
            )
            if before and not engine.failure:
                for part, wear in engine.wear.items():
                    if before[part] < CRITICAL <= wear:
                        self.reliability.note(i, f"{part} critical, box now")
                    elif before[part] < WARN <= wear:
                        self.reliability.note(i, f"{part} wear, check F8")
            if i < 2 and not oil.failure:
                if oil.protected and not limited:
                    self.post(f"{i + 7:02}  Oil starvation, revs limited", "alert")
                elif oil.warning and not warned:
                    if oil.leak:
                        issue = "Oil leak, box for oil"
                    elif oil.level < 0.60:
                        issue = "Oil low, box for oil"
                    elif oil.pump_wear >= 0.65:
                        issue = "Oil pump worn, box now"
                    elif oil.bearing_wear >= 0.65:
                        issue = "Bearing knock, check engine"
                    else:
                        issue = f"Oil {oil.pressure:.1f} bar, reduce revs"
                    self.post(f"{i + 7:02}  {issue}", "alert")
                elif limited and not oil.protected:
                    self.post(f"{i + 7:02}  Oil pressure recovering", "team")
            if heat.protected and not self.cooling[i]:
                self.pace[i] = 1
                if i < 2:
                    self.post(f"{i + 7:02}  Cooling cut, water 94 / oil 115 C", "alert")
            elif self.cooling[i] and not heat.protected and i < 2:
                self.post(f"{i + 7:02}  Engine cool, orders live", "team")
            elif heat.warning and not self.warned[i] and i < 2:
                fluid = "oil" if heat.oil >= OIL_WARN else "coolant"
                self.post(f"{i + 7:02}  Hot {fluid}, ease off", "alert")
            self.warned[i] = heat.warning
            self.cooling[i] = heat.protected

    def _incident(self, key, message, team):
        now = self.race.elapsed
        if now - self.incidents.get(key, -10) > 1.5:
            if isinstance(key, tuple):
                self.contacts += 1
                for i in key:
                    note_contact(self.cars[i], now)
                self.relationships.contact(*key)
                if set(key) == {0, 1}:
                    self.politics.incident(self)
            for i in key if isinstance(key, tuple) else (key,):
                self.cars[i].mind.incident()
            self.post(message, "alert" if team else "race")
        self.incidents[key] = now

    def _update_board(self):
        race = self.race
        order = list(race.order)
        paper = self.period_timing and self.period_timing.equipment.paper
        if not paper and race.elapsed > 3 and order != self.last_order:
            for p, i in enumerate(order):
                if i in race.active and p < self.last_order.index(i) and (i < 2 or p == 0):
                    self.post(
                        f"{7 + i:02}  {self.field[i].short} up to P{p + 1}", "team" if i < 2 else "race"
                    )
        self.last_order = order

    def limit_caution(self):
        for i in self.race.active:
            self.effective[i] = min(0.64, self.effective[i])
            self.instructions[i] = "hold"

    def sample_wheel_obstructions(self):
        if self.countdown or self.race.done:
            return ()
        return wheel_recovery.warnings(self.track, self.cars, self.race.elapsed, self.wheel_pickups, self.npc_hits)

    def _inspect_wheels(self):
        previous = self.wheel_obstructions
        self.wheel_obstructions = self.sample_wheel_obstructions()
        if self.wheel_obstructions and not previous:
            self.limit_caution()
            if any(hit.exposed and hit.treatment for hit in self.npc_hits):
                warning = "Medical response in progress."
            else:
                warning = "Marshals on track." if any(hit.exposed for hit in self.npc_hits) else "Loose wheel on track."
            if self.control and self.control.pending:
                self.post(warning)
            else:
                self.post("Yellow flag. " + warning, "alert")
        elif previous and not self.wheel_obstructions and not self.race.done:
            staff = any(w.source < 0 for w in previous)
            if self.control and self.control.flag(self) != "GREEN":
                self.post("Marshals clear." if staff else "Loose wheel clear.")
            else:
                self.post("Green flag. Track clear." if staff else "Green flag. Loose wheel clear.")

    def _conditions(self):
        w = self.weather
        if self.steps % 30 == 0:
            was_raining = w.rain >= 0.065
            was_wet = w.wet
            interval = self.race.elapsed - w.elapsed
            w.update(self.race.elapsed)
            self.surface.wash(w, interval)
            if was_raining != (w.rain >= 0.065):
                self.post(
                    "Rain reaching circuit" if not was_raining else "Rain easing, road still wet",
                    "alert",
                )
            if was_wet != w.wet:
                self.post("Wet tyres advised" if w.wet else "Drying line, slicks advised", "alert")
        if self.steps % 12 == 0:
            for i in self.race.active:
                if self.pits.visits[i]:
                    continue
                c, s = self.cars[i], self.stints[i]
                s.sample_water(w, c, abs(c.speed))
                s.apply(c)
                if i < 2 and s.aquaplaning and self.race.elapsed - self.sliding_report[i] > 45:
                    self.sliding_report[i] = self.race.elapsed
                    self.post(f"0{i + 7}  Aquaplaning, ease off", "pit")

    @property
    def driving(self):
        return self.human in self.race.active

    def shift(self, direction):
        if self.driving and not self.countdown and not self.pits.visits[self.human]:
            self.cars[self.human].shift(direction)

    def step(self, inputs=(0, 0, 0)):
        """Advance one 120 Hz tick, including start lights. No skipped physics."""
        race = self.race
        if race.done:
            self._clear_inactive_black_flags()
            return
        if self.control and self.control.pending:
            # The live pit wall pauses before the next tick. An unattended
            # principal asks for more time if the drivers object.
            if self.control.objectors and not self.control.extended:
                self.control.dispute(self)
            self.control.release(self)
            if race.done:
                self._clear_inactive_black_flags()
                self.politics.finish(self)
                return
        if self.formation and self.formation.active:
            self.formation.step(self)
            if self.formation.tick % 12 == 0:
                for i in race.active:
                    sample(self, i, race.active, 0, failures=False, parade=True)
            return
        if self.countdown:
            self.launch.stage(self, inputs[0])
            if self.campaign:
                for car, stint in zip(self.cars, self.stints, strict=True):
                    stint.stationary(car)
            self.countdown -= 1
            if not self.countdown:
                self.post("Green flag")
                for i, row in enumerate(self.launch.rows):
                    if row.jump:
                        self.post(f"{i + 7:02}  Jump start   +10s", "alert" if i < 2 else "race")
            return
        old = [(c.x, c.y) for c in self.cars]
        pit_transit = {i for i in race.active if self.pits.visits[i]}
        if self.pits.route:
            previous = race.distance.copy()
        self.pits.tick()
        if self.weather.enabled:
            self._conditions()
        if self.steps % 120 == 0:
            self.climate.update(race.elapsed)
            for car in self.cars:
                car.clutch.ambient = self.climate.ambient
        if self.steps % 12 == 0:
            self._orders()
            if self.control:
                self.control.limit(self)
            elif self.wheel_obstructions:
                self.limit_caution()
        before = race.active
        running = [i for i in before if not self.pits.visits[i]]
        # The race clock runs during service. Tyres shed heat and a damaged
        # casing can still lose air, even while no race distance is covered.
        for i in before:
            if self.pits.visits[i]:
                self.cars[i].clutch.cool(DT)
                if self.campaign:
                    self.stints[i].stationary(self.cars[i], in_lane=True)
                self.stints[i].in_lane(
                    self.cars[i], failures=self.reliability.mode != "off", climate=self.climate
                )
        if self.reliability.mode != "off":
            self.reliability.road(running)
        previous_events = [(c.clutch.event, c.clutch.event_time) for c in self.cars[:2]]
        collisions = self.pack.step(
            running, self.effective, self.instructions, human=self.human, inputs=inputs, run=self
        )
        self.launch.after_step(self)
        for i, (event, remaining) in enumerate(previous_events):
            clutch = self.cars[i].clutch
            if clutch.event_time and (clutch.event != event or clutch.event_time > remaining):
                if clutch.event == "FALSE NEUTRAL":
                    self.reliability.note(i, f"Missed gear {clutch.retry}, trying again")
                elif clutch.event == "STALLED":
                    self.reliability.note(i, "Engine stalled, restarting")
                elif clutch.event == "CLUTCH HOT":
                    self.reliability.note(i, "Clutch hot, try Gentle shifts")
        for i, j in collisions:
            self._incident(
                (min(i, j), max(i, j)), f"Contact   {7 + i:02} and {7 + j:02}", min(i, j) < 2
            )
        previous_order = race.order.copy() if self.training is not None else None
        human_flag_pending = self.human in self.black_flags
        reviewed = set(running) - pit_transit
        contact = {i for pair in collisions for i in pair}

        def review(i, missed_checkpoint):
            if i in reviewed:
                self._review_offences(i, old[i], missed_checkpoint, i in contact)

        events = race.step(old, ineligible=self.black_flags, review=review)
        for i in self.black_flags.keys() & before:
            visit = self.pits.visits[i]
            if i in race.retired or (
                events[i] in ("lap", "best") and race.flag_reached(i)
                and (not visit or visit.phase not in ("out", "merge"))
            ):
                self._disqualify(i)
        if self.period_timing and self.period_timing.equipment.paper:
            self._pit_boards(events, before)
        if self.training is not None:
            from . import race_learning

            race_learning.score(self, running, collisions, previous_order)
        self.spectator_events.impacts(race.elapsed, self.cars, running)
        self.spectator_events.contest(race, running)
        self.steps += 1
        for i in running:
            pace = self.running_pace(i)
            self.stints[i].step(
                self.cars[i], self.track, self.pack.drivers[i], pace,
                failures=self.reliability.mode != "off", climate=self.climate,
            )
            if self.weather.enabled and self.weather.water > 0:
                self.weather.pass_car(self.cars[i])
        if self.steps % 12 == 0:
            self._temperature()
        if self.reliability.mode != "off":
            self.reliability.advance(running, old=old)
        # Sort simultaneous arrivals by interpolated line crossing, not driver index.
        if self.pits.route:
            self.pits.route.decisions(previous)
        else:
            # The virtual entry is on the timing line. Give a driver flagged
            # at that line time to receive the order before counting entries.
            new_human_flag = self.human in self.black_flags and not human_flag_pending
            due = [
                i for i in race.active if (i != self.human or not new_human_flag) and (
                    events[i] in ("best", "lap") or (
                        i in self.black_flags and events[i] == "invalid"
                        and race.timers[i].active and not race.timers[i].invalid
                    )
                )
            ]
            for i in sorted(due, key=lambda k: -race.timers[k].elapsed):
                self.pits.crossing(i)
        for i in before:
            car, timer, event = self.cars[i], race.timers[i], events[i]
            if i in race.active and not self.pits.visits[i] and self.stints[i].fuel <= 0:
                self.pits.empty(i)
            if car.contact and not self.pits.visits[i]:
                self._incident(i, f"{i + 7:02}  Barrier contact", i < 2)
            if timer.next_gate != self.last_gate[i]:
                self.last_progress[i], self.last_gate[i] = race.elapsed, timer.next_gate
            if event in ("invalid", "best", "lap"):
                car.mind.lap(event != "invalid", event == "best")
            if event in ("best", "lap"):
                e = self.field[i]
                self.variation[i] = self.rng.uniform(-e.scatter, e.scatter)
                if self.reasons[i] != "Disqualified" and (self.fastest is None or timer.last < self.fastest[1]):
                    self.fastest = i, timer.last
                    self.post(f"{i + 7:02}  Fastest lap   {timer.last:.3f}s", "fast")
            if event == "invalid":
                self.post(f"{i + 7:02}  Lap invalid", "alert" if i < 2 else "race")
            if i in race.active and self.steps % 120 == 0:
                # Allow time to rejoin after an excursion or an invalid lap.
                timeout = max(60, self.track.length / len(self.track.gates) / 3)
                if timer.invalid or not timer.active:
                    timeout = max(timeout, self.track.length / 7)
                if race.elapsed - self.last_progress[i] > timeout:
                    self.reasons[i] = "No progress"
                    race.retire(i)
            if i in race.retired:
                self.reasons[i] = self.reasons[i] or "Time limit"
                if self.reasons[i] != "Disqualified":
                    self.post(f"{i + 7:02}  Out, {self.reasons[i].lower()}", "alert" if i < 2 else "race")
            elif race.finish[i] is not None:
                engine_life.capture(self, i)
                self.post(
                    f"{i + 7:02}  {self.field[i].short} "
                    + ("wins" if race.winner == i and not any(r.jump for r in self.launch.rows)
                       else "finished"),
                    "fast",
                )
        if self.control:
            self.control.inspect(self)
        patrol = tuple(i for i in race.active if not self.pits.visits[i])
        from .recovery import cleanup_bodies, recall_cleanup

        self.wheel_pickups, self.npc_hits, strikes = wheel_recovery.advance(
            self.track, self.cars, patrol, race.elapsed, self.wheel_pickups, self.npc_hits,
            old=old, moving=running, other_workers=cleanup_bodies(self.track, self.rescue, race.elapsed),
        )
        recall_cleanup(self.rescue, strikes, race.elapsed)
        for strike in strikes:
            self.post(npc_contact.report(strike), "alert" if strike.exposed else "race")
        self._inspect_wheels()
        self._clear_inactive_black_flags()
        if self.rescue:
            self.rescue.race_tick(self, running, before)
        if self.intel and self.steps % 120 == 0 and not race.done:
            self.intel.update(self)
        if self.steps % 60 == 0:
            self.pits.warnings()
            self._update_board()
            self.relationships.sample(self)

        if race.done and any(row.jump for row in self.launch.rows):
            self._classify_starts()
        self.relationships.check_promise(self)
        if race.done:
            self.politics.finish(self)
        if self.period_timing and self.period_timing.equipment.paper:
            for i in (0, 1):
                if i not in race.active:
                    self.period_timing.pending[i].clear()

    @property
    def start_verdict_pending(self):
        return not self.race.done and any(row.jump for row in self.launch.rows)

    def _classify_starts(self):
        """Apply time penalties only after the last crossing, leaving the flag time intact."""
        race = self.race
        finished = []
        for i in race.order:
            if race.finish[i] is None:
                continue
            if self.launch.rows[i].jump:
                race.finish[i] += 10.0
            finished.append(i)
        if finished:
            finished.sort(key=lambda i: (-race.timers[i].laps, race.finish[i]))
            race.order[:] = finished + [i for i in race.order if i in race.retired]
            race.winner = finished[0]
            self.post(f"{self.field[race.winner].short} wins after penalties", "fast")

    def points(self, i):
        if self.race.finish[i] is None:
            return 0
        scale = self.world_setup["scale"] if self.world_setup else POINTS
        return scale[self.race.order.index(i)]

    def team_points(self, team):
        if self.world_setup:
            return sum(self.points(i) for i, t in enumerate(self.world_setup["owners"])
                       if t == team and self.world_setup["nominated"][i])
        return self.points(2 * team) + self.points(2 * team + 1)
