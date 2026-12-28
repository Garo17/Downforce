"""Season checkpoints keep completed sessions, pit orders and a suspended Grand Prix."""

import math
from copy import deepcopy
from dataclasses import asdict

from . import (
    cooling,
    electrical,
    fuel_delivery,
    hydraulics,
    lubrication,
    mechanics,
    physiology,
    politics,
    psychology,
    steering,
    strategists,
    timed_checkpoint,
)
from .allocation import COMPOUND, Allocation
from .brake_setup import BrakeSetup, setup_entry
from .championship import read_suspension, suspension_entry
from .damage import CORNERS
from .engine_pool import EnginePool
from .evolution import Surface
from .gear_setup import GearSetup
from .gear_setup import setup_entry as gear_entry
from .launch import LaunchPlan
from .pit_wall import PitWall
from .practice import Practice
from .race_save import (
    migrate_plan,
    read_pressure_setup,
    read_turbo_setup,
    restore,
    snapshot,
    turbo_setup,
)
from .stint import CAPACITY
from .strategy import MAX_STOPS, Stop, one_tank
from .sunlight import HOURS, RACE_HOUR
from .timed_runs import TimedRun


def _bank(desk):
    """Leaving a timed session spends rubber, never retroactively scores a lap."""
    w = desk.weekend
    stock = w.allocation.to_dict()
    if desk.phase == "timed" and not w.run._banked:
        session = "qualifying" if w.run.qualifying else "practice"
        running = w.run.allocation.copy()
        for i, stint in enumerate(w.run.stints):
            code = running.fitted[i]
            if code and stint.km > w.allocation.sets[i][code].km:
                stock["sets"][i][code] = running.store(i, stint, session).to_dict()
    return stock


def _grid_sets(w):
    ids = [None] * 6
    # Old timing-only grids do not have a recorded qualifying set.
    for i, stint in enumerate(getattr(w.grid, "stints", ())):
        if stint.set_id:
            history = w.allocation.sets[i][stint.set_id].history
            if history and history[-1] == "qualifying":
                ids[i] = stint.set_id
    return ids


def checkpoint(desk):
    w = desk.weekend
    timed = desk.phase == "timed"
    resume = timed and w.run.journal is not None and not w.run.done
    abandoned = timed and not resume
    # A resumable session needs the same road and stock it started with.
    # Classic weekends still bank the spent tyres and the changed road.
    surface = w.run.surface if abandoned else w.surface
    data = {
        "round": desk.round_no,
        "seed": desk.seed,
        "track": desk.track.path.stem,
        "learned": w.learned,
        "attempt": w.attempt,
        "bests": w.bests,
        "best_setups": w.best_setups,
        "session_plans": list(w.plans.values()),
        "set_choices": [w.set_choices[key] for key in w.plans],
        "allocation": _bank(desk) if abandoned else w.allocation.to_dict(),
        "engine_pool": (w.run.engines if abandoned and w.run.engines else desk.engines).to_dict(),
        "surface": surface.to_dict(),
        "start_hour": desk.start_hour,
        "weather": w.weather,
        "laps": w.laps,
        "human": w.human,
        "strategy": [[asdict(row) for row in plan] for plan in desk.plans],
        "mixes": desk.mixes,
        "alerts": desk.alerts,
        "politics": desk.politics.to_dict(),
        "personnel": desk.personnel.record(),
        "crew": desk.crew.record(),
        "strategist": desk.strategist.record(),
        "engineer_notes": [list(v) if v else None for v in desk.notes],
        "notes_wet": desk.notes_wet,
    }
    minds = psychology.between(w.run) if abandoned else desk.mind_setup
    if minds is not None:
        data["mind_setup"] = [list(row) for row in minds]
    drivers = physiology.between(w.run) if abandoned else desk.fitness_setup
    if drivers is not None:
        data["fitness_setup"] = [list(row) for row in drivers]
    racks = steering.equipment(w.run) if abandoned else desk.steering_setup
    if racks is not None:
        data["steering_setup"] = [list(row) for row in racks]
    circuits = hydraulics.equipment(w.run) if abandoned else desk.hydraulic_setup
    if circuits is not None:
        data["hydraulic_setup"] = [list(row) for row in circuits]
    systems = electrical.equipment(w.run) if abandoned else desk.electrical_setup
    if systems is not None:
        data["electrical_setup"] = [list(row) for row in systems]
    pair = fuel_delivery.equipment(w.run) if abandoned else desk.fuel_setup
    if pair is not None:
        data["fuel_setup"] = [list(row) for row in pair]
    if desk.oil_setup is not None:
        data["oil_setup"] = lubrication.setup_entry(desk.oil_setup)
    if desk.cooling_setup is not None:
        data["cooling_setup"] = cooling.setup_entry(desk.cooling_setup)
    if desk.launch_plans is not None:
        data["launch_plans"] = [plan.to_dict() for plan in desk.launch_plans]
    if desk.formation:
        data["formation"] = True
    for name, records in (
        ("best_suspensions", w.best_suspensions),
        ("best_brakes", w.best_brakes),
        ("best_gears", w.best_gears),
    ):
        best = {
            weather: [setup.to_dict() if setup is not None else None for setup in pair]
            for weather, pair in records.items() if any(pair)
        }
        if best:
            data[name] = best
    if desk.era is not None:
        data["era"] = {"year": desk.era.year, "turbo": desk.era.turbo}
        if any(desk.era.suppliers):
            data["suppliers"] = list(desk.era.suppliers)
    elif desk.season and "era" in desk.season.grid_options:
        data["legacy_formula"] = True
    if desk.ground is not None:
        data["ground"] = desk.ground.to_dict()
    elif desk.season and desk.season.ground is not None:
        data["legacy_ground"] = True
    if desk.suspension is not None:
        data["suspension"] = suspension_entry(desk.suspension)
    if desk.brake_setup is not None:
        data["brake_setup"] = setup_entry(desk.brake_setup)
    if desk.gear_setup is not None:
        data["gear_setup"] = gear_entry(desk.gear_setup)
    if desk.era is None and desk.team_engine and desk.team_engine.turbo:
        data["turbo"] = turbo_setup(desk.team_engine)
    if resume:
        data["timed"] = timed_checkpoint.snapshot(w.run, desk)
        if w.run.journal.training is not None:
            data["training"] = w.run.journal.training
    elif getattr(w.run, "training", None) is not None:
        from .race_learning import results

        data["training"] = results(w.run)
    if w.grid:
        data["grid"] = {
            "times": w.grid.times,
            "status": w.grid.status,
            "reasons": w.grid.reasons,
            "set_ids": _grid_sets(w),
        }
        if getattr(w.grid, "engines", None):
            # Reports keep the qualifying engine even after a Sunday swap.
            data["grid"]["engine_pool"] = w.grid.engines.to_dict()
    if desk.phase == "live":
        data["race"] = snapshot(desk.gp)
        data["focus"] = desk.focus
        data["overview"] = desk.overview
    return deepcopy(data)


def _require(ok):
    if not ok:
        raise ValueError("Invalid weekend data.")


def _time(t):
    return t is None or (type(t) in (float, int) and math.isfinite(t) and t > 0)


def _setup(values):
    _require(len(values) == 2 and type(values[0]) is int and 0 <= values[0] < 4)
    return values[0], read_pressure_setup(values[1])


def _check_set(code, compound):
    if code is not None:
        _require(type(code) is str and code in COMPOUND and COMPOUND[code] == compound)


def _strategy(rows, laps, has_sets):
    _require(1 <= len(rows) <= MAX_STOPS + 1)
    stops = []
    for j, row in enumerate(rows):
        _require(type(row) is dict and ("set_id" in row) == has_sets)
        stop = Stop(**row)
        stop.repairs = tuple(stop.repairs)
        stop.setup = read_pressure_setup(stop.setup)
        _require(
            not stop.repairs
            and type(stop.lap) is int
            and type(stop.fuel) is int
        )
        _require((stop.lap == 0 and stop.fuel > 0) if not j else stops[-1].lap < stop.lap < laps)
        _require(0 <= stop.fuel <= CAPACITY)
        _require(
            (j and stop.compound is None) or (type(stop.compound) is int and stop.compound in range(4))
        )
        _check_set(stop.set_id, stop.compound)
        stops.append(stop)
    return stops


def _read_store(w, data):
    """A weekend checkpoint is the tyre bank before the race, even mid-GP."""
    has_sets = "allocation" in data
    _require(("set_choices" in data) == has_sets)
    if "race" in data:
        _require(("allocation" in data["race"]) == has_sets)
    if not has_sets:
        return False
    w.allocation = Allocation.from_dict(data["allocation"])
    _require(not any(w.allocation.fitted))
    for key, picks in zip(w.plans, data["set_choices"], strict=True):
        _require(type(picks) is list and len(picks) == 2)
        for i, code in enumerate(picks):
            _check_set(code, w.plans[key][i][0])
        w.set_choices[key] = picks
    return True


def _qualifying_sets(w, session, ids):
    """Reopen the report from the banked set, without fitting it again."""
    _require(type(ids) is list and len(ids) == 6)
    session.allocation = w.allocation.copy()
    session._banked = True
    for i, (stint, code) in enumerate(zip(session.stints, ids)):
        if code is None:
            # Earlier checkpoints kept only the times, status and order.
            stint.set_id = None
            continue
        _require(type(code) is str and code in COMPOUND)
        history = w.allocation.sets[i][code].history
        _require(history and history[-1] == "qualifying")
        session.allocation.load_report(i, stint, code)
        if 0 in stint.pressure.psi:
            session.cars[i].puncture = CORNERS[stint.pressure.psi.index(0)]


def _read_best(w, data, key, records, setup, **context):
    times = {weather: w.bests[weather][:2] for weather in records}
    if key not in data:
        # Practice laps from before this adjustment used the standard setup.
        for weather, laps in times.items():
            records[weather] = [setup() if t is not None else None for t in laps]
        return
    best = data[key]
    _require(type(best) is dict and best.keys() == {k for k, laps in times.items() if any(laps)})
    for weather, pair in best.items():
        _require(type(pair) is list and len(pair) == 2)
        for i, entry in enumerate(pair):
            _require((entry is None) == (times[weather][i] is None))
            if entry is not None:
                records[weather][i] = setup.from_dict(entry, **context)


def _restore_timed(d, data):
    _require(timed_checkpoint.enabled(d.season))
    _require(not {"grid", "race"} & data.keys() and {"engine_pool", "surface", "allocation"} <= data.keys())
    item = data["timed"]
    timed_checkpoint.validate(item)
    w = d.weekend
    w.is_q = item["qualifying"]
    w.release = item["release"]
    options = d.race_options()
    _require(("training" in data) == (options.get("training") is not None))
    if "training" in data:
        options["training"] = timed_checkpoint.read_training(data["training"])
    run = w.run_from_booking(options)
    timed_checkpoint.replay(run, item)
    for car in run.cars:
        car.strikes = ()
    w.run = run
    w.open_run()
    d.paused = True
    d.focus = item["focus"]
    d.rate = item["rate"]
    d.overview = item["overview"]


def _restore(d, data):
    w = d.weekend
    _require((data["round"], data["seed"], data["track"]) == (d.round_no, d.seed, d.track.path.stem))
    if "strategist" in data:
        _require(strategists.Strategist.read(data["strategist"]) == d.strategist)
        _require("race" not in data or "strategy" in data["race"])
    if "crew" in data:
        proposed = mechanics.Crew.read(data["crew"])
        d.crew.mode = proposed.mode
        _require(d.crew == proposed)
        _require("race" not in data or "crews" in data["race"])
    if "personnel" in data:
        from .engineer_board import read_notes
        from .personnel import Crew

        _require(Crew.read(data["personnel"]) == d.personnel)
        d.notes = read_notes(data["engineer_notes"])
        _require(type(data["notes_wet"]) is bool)
        d.notes_wet = data["notes_wet"]
        _require("race" not in data or "personnel" in data["race"])
    if "politics" in data:
        proposed = politics.Politics.read(data["politics"])
        proposed.validate_weekend(d.politics)
        d.politics = proposed
        _require("race" not in data or "politics" in data["race"])
    if "engine_pool" in data:
        d.engines = EnginePool.from_dict(data["engine_pool"])
    if "mind_setup" in data:
        d.mind_setup = psychology.read_setup(data["mind_setup"])
    if "fitness_setup" in data:
        d.fitness_setup = physiology.read_setup(data["fitness_setup"])
    if "steering_setup" in data:
        d.steering_setup = steering.read_setup(data["steering_setup"], d.era.year if d.era else 1967)
    if "hydraulic_setup" in data:
        d.hydraulic_setup = hydraulics.read_setup(data["hydraulic_setup"], d.era.year if d.era else 1967)
    if "electrical_setup" in data:
        d.electrical_setup = electrical.read_setup(data["electrical_setup"])
    if "fuel_setup" in data:
        d.fuel_setup = fuel_delivery.read_setup(data["fuel_setup"])
    if "oil_setup" in data:
        d.oil_setup = lubrication.read_setup(data["oil_setup"])
    if "cooling_setup" in data:
        d.cooling_setup = cooling.read_setup(data["cooling_setup"])
    if "launch_plans" in data:
        plans = data["launch_plans"]
        _require(type(plans) is list and len(plans) == 2)
        d.launch_plans = tuple(LaunchPlan.from_dict(plan) for plan in plans)
    d.formation = data.get("formation", False)
    _require(type(d.formation) is bool)
    w.learned, w.attempt = data["learned"], data["attempt"]
    _require(type(w.attempt) is int and w.attempt >= 0 and len(w.learned) == 6)
    _require(all(type(n) is int and 0 <= n <= w.attempt * 10 for n in w.learned))
    w.bests, w.best_setups = data["bests"], data["best_setups"]
    for weather in ("dry", "rain"):
        _require(len(w.bests[weather]) == len(w.best_setups[weather]) == 6)
        for i, (t, s) in enumerate(zip(w.bests[weather], w.best_setups[weather])):
            _require(_time(t) and (t is None) == (s is None))
            if s is not None:
                w.best_setups[weather][i] = _setup(s)
    best = data.get("best_suspensions", {})
    _require(type(best) is dict and best.keys() <= w.best_suspensions.keys())
    for weather, entry in best.items():
        pair = read_suspension(entry, d.ground or d.season.ground)
        _require(all(tune is None or w.bests[weather][i] is not None for i, tune in enumerate(pair)))
        w.best_suspensions[weather] = list(pair)
    _read_best(w, data, "best_brakes", w.best_brakes, BrakeSetup)
    _read_best(w, data, "best_gears", w.best_gears, GearSetup, year=d.era.year if d.era else 1967)
    w.weather, w.laps, w.human = data["weather"], data["laps"], data["human"]
    _require(w.weather in ("dry", "rain") and type(w.laps) is int and w.laps in (1, 3, 5, 10))
    _require(w.human is None or (type(w.human) is int and w.human in (0, 1)))
    for key, plans in zip(w.plans, data["session_plans"], strict=True):
        _require(len(plans) == 2)
        w.plans[key] = []
        for v in plans:
            _require(len(v) == 3 and type(v[2]) is int and v[2] in range(3))
            w.plans[key].append([*_setup(v[:2]), v[2]])
    has_sets = _read_store(w, data)
    d.start_hour = data.get("start_hour", RACE_HOUR)
    _require(type(d.start_hour) is int and d.start_hour in HOURS)
    if "race" in data:
        _require(("surface" in data["race"]) == ("surface" in data))
        _require(("climate" in data["race"]) == ("start_hour" in data))
    if "surface" in data:
        w.surface = Surface.from_dict(d.track, data["surface"])
    d.mixes = data["mixes"]
    _require(
        len(d.mixes) == len(data["strategy"]) == 2
        and all(type(m) is int and m in range(3) for m in d.mixes)
    )
    d.plans = [_strategy(rows, d.laps, has_sets) for rows in data["strategy"]]
    if not has_sets:
        for i, plan in enumerate(d.plans):
            migrate_plan(w.allocation, i, plan)
    if d.era and not d.era.rules.refuelling:
        _require(all(rows == one_tank(rows) for rows in d.plans))
    d.alerts = bool(data["alerts"])
    if "timed" in data:
        _restore_timed(d, data)
        return
    if "grid" in data:
        item = data["grid"]
        w.is_q = True
        session = TimedRun(
            d.practice,
            d.seed,
            True,
            setups=w.settings,
            learned=w.learned,
            weather=w.weather,
            surface=w.surface,
            **d.race_options(),
        )
        session.restore_grid(item)
        _require(("set_ids" in item) == has_sets)
        _qualifying_sets(w, session, item.get("set_ids", [None] * 6))
        if "engine_pool" in item:
            session.engines = EnginePool.from_dict(item["engine_pool"])
            for i, car in enumerate(session.cars):
                session.engines.install(i, car)
        w.grid = w.run = session
    if "race" in data:
        _require(w.grid is not None)
        d.start()
        _require(("engine_pool" in data) == ("engine_pool" in data["race"]))
        restore(d.gp, data["race"])
        _require(d.formation == (d.gp.formation is not None))
        _require(d.gp.climate.start_hour == d.start_hour)
        _require(not d.gp.race.done)
        d.paused = True
        if d.gp.control and d.gp.control.pending:
            from .paddock.officials import open_notice

            open_notice(d)
        _require(type(data["focus"]) is int and data["focus"] in range(6))
        d.focus = data["focus"] if data["focus"] in d.gp.race.active else next(iter(d.gp.race.active))
        d.overview = bool(data["overview"])
    else:
        d.entry_sheet()


def open_round(season, assets, *, team_engine=None):
    if season.complete:
        raise ValueError("The season is complete.")
    track = season.circuit(assets)
    practice = Practice(track)
    practice.run()
    if practice.error:
        raise ValueError(practice.error)
    saved = season.checkpoint
    try:
        season.check_ground()
        season.check_suspension()
        season.check_brake_setup()
        season.check_gear_setup()
        options = season.race_options()
        era = options.get("era")
        if saved is not None:
            keys = list(era.suppliers) if era and any(era.suppliers) else None
            _require(saved.get("suppliers") == keys)
            if keys:
                _require("engine_pool" in saved)
        if era is not None:
            team_engine = era.engines[0]
            if saved is not None:
                _require("turbo" not in saved and "legacy_formula" not in saved)
                _require(saved["era"] == {"year": era.year, "turbo": era.turbo})
                _require(type(saved["era"]["year"]) is int and type(saved["era"]["turbo"]) is bool)
        elif saved is not None:
            _require("era" not in saved)
            # A suspended weekend keeps its power unit. Older saves have
            # no turbo and can still use the current audio-only layout.
            if "turbo" in saved:
                team_engine = read_turbo_setup(saved["turbo"])
            elif team_engine and team_engine.turbo:
                team_engine = None
        desk = PitWall(
            practice,
            season.laps,
            season.round_seed(),
            season.weather,
            season.reliability,
            season=season,
            team_engine=team_engine,
            era=era,
            ground=options.get("ground"),
            suspension=options.get("suspension"),
            brake_setup=options.get("brake_setup"),
            gear_setup=options.get("gear_setup"),
        )
        if saved is not None:
            _restore(desk, deepcopy(saved))
            for pool in (desk.engines, getattr(desk.weekend.grid, "engines", None),
                         getattr(desk.gp, "engines", None)):
                if pool is not None:
                    _require(season.stock.matches(pool) and pool.funds[0] <= season.workshop_limit)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        if saved is None:
            raise
        raise ValueError(
            "Cannot resume this weekend. Choose Restart Round on the season calendar."
        ) from exc
    return desk
