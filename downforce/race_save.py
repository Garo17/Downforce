"""JSON checkpoints for a GP, taken between 120 Hz simulation ticks.

The caller creates a fresh GrandPrix for the same event. Keep the original
references to its track, shared cars, network, pit lane and weather samples.
Only the changing fields listed below can come from a file.
"""

import base64
import math
import random
import zlib
from collections import deque
from copy import copy
from dataclasses import asdict, is_dataclass, replace

import numpy as np

from . import (
    boost,
    cooling,
    electrical,
    engine_life,
    fuel_delivery,
    hydraulics,
    incidents,
    lubrication,
    mechanics,
    personnel,
    physiology,
    politics,
    production,
    psychology,
    relationships,
    steering,
)
from . import gear_setup as gears
from .allocation import Allocation
from .brake_setup import read_setup, setup_at, setup_entry
from .brakes import Brakes
from .championship import read_suspension, suspension_entry
from .clutch import Clutch
from .damage import (
    COMPONENTS,
    CORNERS,
    PARTS,
    SERVICE_PARTS,
    WING_JOBS,
    Fault,
    Hazard,
    fitted_wings,
    valid_work,
)
from .engine_specs import ENGINES, tune
from .evolution import Surface
from .formation import FormationLap
from .grand_prix import BLACK_FLAG_LIMIT, TACTICS, BlackFlag
from .grime import CLEAN, Grime
from .ground_effect import FloorGrid
from .ignition import Ignition, cylinders
from .internals import EngineInternals
from .launch import Launch
from .officiating import (
    STRIKE_LIMIT,
    WRONG_WAY_BLACK_FLAG,
    WRONG_WAY_WARNING,
    Officiating,
)
from .pressure import Pressure, valid_setup
from .rubber import Rubber
from .stint import BOOST_LIMIT, CAPACITY, COOLING_LIMIT, Stint
from .strategy import Receipt, Stop, Visit
from .sunlight import Climate
from .suspension import SuspensionState
from .tread import Tread
from .tyre_staging import Preparation, Transfer, TyreMismatch
from .vehicle import Impact
from .visor import CLEAR, Visor
from .wheel_jam import Jam


def _check(ok):
    if not ok:
        raise ValueError("Invalid race checkpoint")


def _number(x):
    _check(type(x) in (float, int) and -1e10 < x < 1e10)
    return x


def _natural(x):
    _check(type(x) is int and 0 <= x <= 0xFFFFFFFF)
    return x


def _flag(x):
    _check(type(x) is bool)
    return x


def _text(x):
    _check(isinstance(x, str) and len(x) <= 1024)
    return x


def _choice(options):
    def read(x):
        _check(type(x) is type(options[0]) and x in options)
        return x

    return read


def _optional(read):
    return lambda v: None if v is None else read(v)


def _rows(read, size=None):
    def decode(raw):
        _check(isinstance(raw, list) and (size is None or len(raw) == size))
        return [read(v) for v in raw]

    return decode


def _tuple(*readers):
    def decode(row):
        _check(isinstance(row, list))
        return tuple(read(v) for v, read in zip(row, readers, strict=True))

    return decode


def _fields(row, schema):
    _check(isinstance(row, dict) and row.keys() == schema.keys())
    return {key: read(row[key]) for key, read in schema.items()}


def _record(cls, **spec):
    return lambda row: cls(**_fields(row, spec))


def _numbers(names):
    return dict.fromkeys(names.split(), _number)


def _fraction(value):
    _check(0 <= _number(value) <= 1)
    return value


def _stress(value):
    _check(0 <= _number(value) <= 3)
    return value


_UNITS = {unit.name: unit for unit in (boost.SMALL, boost.RACE, boost.LARGE)}
_SETUP = {
    "layout": _choice(tuple(ENGINES)),
    "litres": _number,
    "redline": _natural,
    "length": _number,
    "unit": _choice(tuple(_UNITS)),
    "boost": _number,
    "lag": _number,
}


def turbo_setup(engine):
    """Store only the workshop controls. The engine and turbine supply their own geometry."""
    return {
        "layout": engine.code,
        "litres": engine.litres,
        "redline": engine.redline,
        "length": round(engine.headers[0] / ENGINES[engine.code].headers[0], 12),
        "unit": engine.turbo.name,
        "boost": engine.turbo.boost,
        "lag": engine.turbo.lag,
    }


def read_turbo_setup(raw):
    values = _fields(raw, _SETUP)
    engine = tune(
        ENGINES[values["layout"]], values["litres"], values["redline"], values["length"]
    )
    unit = replace(_UNITS[values["unit"]], boost=values["boost"], lag=values["lag"])
    return replace(engine, turbo=unit)


def _parts(read, complete=False):
    def decode(data):
        _check(isinstance(data, dict) and data.keys() <= set(COMPONENTS))
        _check(not complete or len(data) == len(COMPONENTS))
        return {name: read(data[name]) for name in COMPONENTS if name in data}

    return decode


def _work(raw):
    parts = tuple(_rows(_choice(SERVICE_PARTS))(raw))
    _check(valid_work(parts))
    return parts


def read_pressure_setup(raw):
    """JSON turns a four-corner setting into a list. Keep presets as integers."""
    setup = tuple(raw) if type(raw) is list else raw
    _check(valid_setup(setup))
    return setup


_driver = _choice(range(6))
_mode = _choice(range(3))
_gear = _choice(range(-1, 7))
_tyre = _choice(range(4))
_tyre_order = _tuple(_tyre, _text)
_flat = _optional(_choice(("FL", "FR", "RL", "RR")))
_jam = _record(
    Jam, corner=_choice(CORNERS), needs_backup=_flag, pending=_flag,
    decision=_choice(("", "keep", "release")), skipped=_number,
)
_stop = _record(
    Stop, lap=_natural, compound=_optional(_tyre), fuel=_number, setup=read_pressure_setup,
    repairs=_work, set_id=_optional(_text),
)
_read_visit = _record(
    Visit,
    stop=_stop,
    old_compound=_tyre,
    old_puncture=_flat,
    fitted=_flag,
    black_flag=_flag,
    wrong_car=_flag,
    intended_tyres=_optional(_tyre_order),
    jam=_optional(_jam),
    phase=_choice(("in", "queue", "service", "out", "merge")),
    **_numbers("arrived wait service added wear old_fuel progress remaining repair_seconds tyre_wait"),
)


def _visit(row):
    if isinstance(row, dict):
        row = {"old_puncture": None, "black_flag": False, "tyre_wait": 0.0, "wrong_car": False,
               "intended_tyres": None, "jam": None, **row}
    return _read_visit(row)


_read_receipt = _record(
    Receipt,
    lap=_natural,
    compound=_optional(_tyre),
    repairs=_work,
    wrong_car=_flag,
    intended_tyres=_optional(_tyre_order),
    set_id=_optional(_text),
    jam=_optional(_jam),
    **_numbers("added wait loss fuel wear repair_seconds tyre_wait"),
)


def _receipt(row):
    if isinstance(row, dict):
        row = {"tyre_wait": 0.0, "wrong_car": False, "intended_tyres": None, "set_id": None, "jam": None, **row}
    return _read_receipt(row)


_transfer = _record(
    Transfer, compound=_tyre, set_id=_text, phase=_choice(("fetch", "return")),
    start=_number, end=_number, progress=_fraction, wrong=_choice(("", "Wrong tyres")),
)
_preparation = _record(
    Preparation, lap=_natural, compound=_optional(_tyre), set_id=_optional(_text),
    moves=lambda raw: tuple(_rows(_transfer)(raw)), wrong_car=_flag, reported=_flag,
)
_tyre_mismatch = _record(
    TyreMismatch, lap=_natural, intended_compound=_tyre, intended_set_id=_text,
    actual_compound=_tyre, actual_set_id=_text,
)
_hazard = _record(
    Hazard, kind=_choice(("oil", "debris")), source=_driver, **_numbers("x y radius expires dropped")
)
_fault = _record(
    Fault,
    part=_choice(PARTS),
    origin=_choice(("Part", "Design", "Batch")),
    threshold=_number,
    stress=_number,
    diagnosed=_flag,
)
_impact = _record(
    Impact, speed=_number, end=_choice(("side", "front", "rear")), side=_choice(("left", "right"))
)
_split = _rows(_optional(_number), 3)


def _stamps(items):
    stamps = dict(_rows(_tuple(_natural, _number))(items))
    _check(len(stamps) == len(items))
    return stamps


def _incidents(items):
    def key(value):
        return _tuple(_driver, _driver)(value) if isinstance(value, list) else _driver(value)

    return dict(_rows(_tuple(key, _number))(items))


# Field lists double as the allowlists for reads and writes. The original
# simulation has some variable-width sequences, including lap histories.
DIRECTOR = {
    "variation": _rows(_number, 6),
    "pace": _rows(_mode, 6),
    "tactics": _rows(_choice(TACTICS), 6),
    "temperature": _rows(_number, 6),
    "cooling": _rows(_flag, 6),
    "warned": _rows(_flag, 6),
    "effective": _rows(_number, 6),
    "instructions": _rows(_choice(TACTICS), 6),
    "board": lambda rows: deque(_rows(_tuple(_number, _text, _text))(rows), maxlen=160),
    "countdown": _natural,
    "steps": _natural,
    "contacts": _natural,
    "incidents": _incidents,
    "reasons": _rows(_text, 6),
    "last_progress": _rows(_number, 6),
    "last_gate": _rows(_natural, 6),
    "fastest": _optional(_tuple(_driver, _number)),
    "auto_pause": _flag,
    "alert": _flag,
    "last_order": _rows(_driver, 6),
    "sliding_report": _rows(_number, 2),
}
RACE = {
    "elapsed": _number,
    "sectors": _rows(_split, 6),
    "_last_sectors": _rows(_split, 6),
    "_stamps": _rows(_stamps, 6),
    "finish": _rows(_optional(_number), 6),
    "winner": _optional(_driver),
    "retired": lambda v: set(_rows(_driver)(v)),
    "active": lambda v: tuple(_rows(_driver)(v)),
    "order": _rows(_driver, 6),
    "_near": _rows(_optional(_tuple(_natural, _natural)), 6),
    "distance": _rows(_number, 6),
    "_deadline": _number,
}
TIMER = {
    "elapsed": _number,
    "active": _flag,
    "invalid": _flag,
    "last": _optional(_number),
    "best": _optional(_number),
    "laps": _natural,
    "next_gate": _natural,
    "message": _text,
}
CAR = dict(
    **_numbers(
        "x y heading vx vy yaw_rate pitch roll steering _steer_input rpm wheel_spin slip "
        "_spin _shift_time _long_g _lat_g drive_factor brake_factor front_grip rear_grip "
        "surface_factor MASS YAW_INERTIA POWER TYRE_GRIP"
    ),
    gear=_gear,
    contact=_flag,
    impact=_optional(_impact),
    puncture=_flat,
)
DRIVER = dict(
    **_numbers("pace lane gas brake steer position offset speed_along target risk"),
    side=_choice((-1, 0, 1)),
    index=_natural,
    command=_tuple(_number, _number, _number),
    ticks=_natural,
    reversing=_natural,
    stalled=_natural,
    recoveries=_natural,
    cooldown=_natural,
    ceiling=lambda x: math.inf if x is None else _number(x),
)
PITS = {
    "plans": _rows(_rows(_stop), 6),
    "visits": _rows(_optional(_visit), 6),
    "preparations": _rows(_optional(_preparation), 6),
    "tyre_mismatches": _rows(_optional(_tyre_mismatch), 6),
    "history": _rows(_rows(_receipt), 6),
    "free": _rows(_number, 3),
    "fuel_warning": _rows(_mode, 6),
    "wear_warning": _rows(_mode, 6),
    "rubber_warning": _rows(_choice(tuple(range(16))), 2),
    "pressure_warning": _rows(_choice(range(256)), 2),
    "stack_warning": _rows(_flag, 6),
}
STINT = dict(
    **_numbers("fuel _duty _abrasion water _speed age _stress _wear_factor _lift_loss"),
    tread=Tread.from_dict,
    rubber=Rubber.from_dict,
    mixture=_mode,
    _pace=_mode,
    _ticks=_natural,
    compound=_tyre,
    setup=read_pressure_setup,
    aquaplaning=_flag,
    film=_tuple(*([_fraction] * 4)),
    lift=_tuple(*([_fraction] * 4)),
    roughness=_tuple(*([_stress] * 4)),
)
HEALTH = {
    "damage": _parts(_number, True),
    "warned": _parts(_mode, True),
    "fault": _optional(_fault),
    "puncture": _flat,
    "flat_distance": _number,
    "latent": _parts(_number),
    "last_impact": _number,
    "last_spill": _number,
    "last_shift": _gear,
    "pace_factor": _number,
    "repairs": _rows(_tuple(_natural, _work)),
    "legacy_wing_laps": _rows(_natural),
    "cause": _parts(_text),
}
WEATHER = dict(
    **_numbers("elapsed rain water peak"), sectors=_tuple(_number, _number, _number), wet=_flag
)
TURBO = dict(
    **dict.fromkeys(("speed", "pressure", "gate", "surge", "pedal"), _fraction),
    stress=_stress,
)


def _groups(gp):
    groups = {
        "director": (gp, DIRECTOR),
        "race": (gp.race, RACE),
        "timers": (gp.race.timers, TIMER),
        "cars": (gp.cars, {**CAR, "road_height": _number} if gp.track.decks else CAR),
        "drivers": (gp.pack.drivers, DRIVER),
        "pits": (gp.pits, PITS),
        "stints": (gp.stints, STINT),
        "health": (gp.health, HEALTH),
        "weather": (gp.weather, WEATHER),
    }
    # Grid slots have fixed identities even when only a rival brought turbos.
    units = [c.turbo for c in gp.cars if c.turbo]
    if units:
        groups["turbos"] = (units, TURBO)
    return groups


def _event(gp):
    key = [
        1,
        gp.track.path.name,
        gp.track.length,
        gp.seed,
        gp.laps,
        list(gp.start),
        list(gp.familiarity),
        gp.scale,
        gp.weather.mode,
        gp.weather.forecast.lap_seconds,
        gp.reliability.mode,
    ]
    if getattr(gp.track, "works_level", 0):
        from .driver_learning import circuit_key

        key.append({"course": circuit_key(gp.track)})
    if gp.world_setup is not None:
        key.append({"campaign": _plain(gp.world_setup)})
    if gp.hardware:
        key.append({"hardware": [
            [[list(unit) for unit in units], list(spare) if spare else None] for units, spare in gp.hardware
        ]})
    if any(hasattr(design, "pair") for design in gp.designs):
        key.append({"prototypes": [
            [asdict(mod) if mod else None for mod in getattr(design, "pair", ())]
            for design in gp.designs
        ]})
    # Preserve the original event key for wingless v0.8 and v0.9 saves.
    if any(w.stage for w in gp.wings):
        key.append([asdict(w) for w in gp.wings])
    if gp.relationship_setup is not None:
        key.append(relationships.History(gp.relationship_setup).record())
    if gp.mind_setup is not None:
        key.append([list(row) for row in gp.mind_setup])
    if gp.fitness_setup is not None:
        key.append([list(row) for row in gp.fitness_setup])
    if gp.steering_setup is not None:
        key.append([list(row) for row in gp.steering_setup])
    if gp.hydraulic_setup is not None:
        key.append([list(row) for row in gp.hydraulic_setup])
    if gp.electrical_setup is not None:
        key.append([list(row) for row in gp.electrical_setup])
    if gp.fuel_setup is not None:
        key.append([list(row) for row in gp.fuel_setup])
    if gp.oil_setup is not None:
        key.append(lubrication.setup_entry(gp.oil_setup))
    if gp.cooling_setup is not None:
        key.append(cooling.setup_entry(gp.cooling_setup))
    if gp.gear_setup is not None:
        key.append(gears.setup_entry(gp.gear_setup))
    if gp.brake_setup is not None:
        key.append(setup_entry(gp.brake_setup))
    if gp.suspension is not None:
        key.append(suspension_entry(gp.suspension))
    if gp.ground is not None:
        key.append(gp.ground.to_dict())
    if gp.era:
        # Keep the original event key for exhibitions and pre-contract saves.
        entry = gp.era.registration
        if any(gp.era.suppliers):
            entry["suppliers"] = list(gp.era.suppliers)
        key.append(entry)
    elif gp.team_engine and gp.team_engine.turbo:
        key.append(turbo_setup(gp.team_engine))
    return key


def _plain(value):
    if isinstance(value, (tuple, list, deque)):
        return [_plain(v) for v in value]
    if isinstance(value, set):
        return sorted(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if is_dataclass(value):
        return _plain(asdict(value))
    return value


def _copy(obj, schema):
    data = {key: getattr(obj, key) for key in schema}
    if schema is DIRECTOR:
        data["temperature"] = list(obj.temperature)
        data["incidents"] = list(obj.incidents.items())
    elif schema is RACE:
        data["_stamps"] = [list(stamps.items()) for stamps in obj._stamps]
    elif schema is PITS:
        data["visits"] = [
            None if visit and visit.black_flag and i not in obj.gp.race.active else visit
            for i, visit in enumerate(obj.visits)
        ]
    elif schema is STINT:
        data["set_id"] = obj.set_id
        data["tread"] = obj.tread.to_dict()
        data["rubber"] = obj.rubber.to_dict()
        data["pressure"] = obj.pressure.to_dict()
    elif schema is DRIVER and obj.ceiling == math.inf:
        data["ceiling"] = None
    return _plain(data)


def _encode(array):
    return base64.b64encode(zlib.compress(array.astype("<f4", copy=False).tobytes(), 1)).decode("ascii")


def _decode(encoded, array):
    # Bound decompression to the exact dimensions of the freshly loaded circuit.
    size = array.nbytes
    _check(isinstance(encoded, str) and len(encoded) <= 2 * size + 1024)
    stream = zlib.decompressobj()
    raw = stream.decompress(base64.b64decode(encoded, validate=True), size + 1)
    _check(len(raw) == size and stream.eof and not stream.unused_data)
    values = np.frombuffer(raw, dtype="<f4").reshape(array.shape)
    _check(np.all((values >= 0) & (values <= 1)))
    return values


def snapshot(gp):
    """Return a detached, strict-JSON value. No artwork, model weights or paths to load."""
    data = {
        "event": _event(gp),
        "relationships": gp.relationships.to_dict(),
        "politics": {"grid": _plain(gp.politics_setup), "state": gp.politics.to_dict()},
        "psychology": [c.mind.to_dict() for c in gp.cars],
        "physiology": [c.physio.to_dict() for c in gp.cars],
        "rng": _plain(gp.rng.getstate()),
        "ticks": gp.pack.ticks,
        "hazards": _plain(gp.hazards),
        "incident_state": _plain(incidents.record(gp.reliability)),
        "log": _plain(gp.reliability.log),
        "allocation": gp.allocation.to_dict(stints=gp.stints),
        "surface": gp.surface.to_dict(),
        "climate": gp.climate.to_dict(),
        "brakes": [car.brakes.to_dict() for car in gp.cars],
        "internals": [
            {"state": car.internals.to_dict(), "defect_share": health.defect_share}
            for car, health in zip(gp.cars, gp.health, strict=True)
        ],
        "lubrication": [car.lube.to_dict() for car in gp.cars],
        "thermal": [car.thermal.to_dict() for car in gp.cars],
        "clutches": [car.clutch.to_dict() for car in gp.cars],
        "launch": gp.launch.to_dict(),
        "formation": gp.formation.tick if gp.formation is not None else None,
        "road_heights": [car.road_height for car in gp.cars],
        "diff_scrub": [car.diff_scrub for car in gp.cars],
        "pickup": [list(car.pickup) for car in gp.cars],
    }
    if gp.control:
        data["control"] = gp.control.record()
    pending = [[i, order.missed_entries, order.box_requested]
               for i, order in gp.black_flags.items() if i in gp.race.active]
    if pending or gp.black_flag_returns:
        data["black_flags"] = {"pending": pending, "returned": sorted(gp.black_flag_returns)}
    officiating = gp.officiating
    if any(officiating.strikes) or any(officiating.wrong_way):
        data["officiating"] = [list(row) for row in zip(
            officiating.strikes, officiating.wrong_way, officiating.wrong_way_reported, strict=True
        )]
    if gp.training is not None:
        from . import race_learning

        data["training"] = race_learning.snapshot(gp)
    if any(car.grime != CLEAN for car in gp.cars):
        data["grime"] = [list(car.grime) for car in gp.cars]
    if any(car.visor != CLEAR for car in gp.cars):
        data["visors"] = [list(car.visor) for car in gp.cars]
    if gp.rescue:
        data["rescue"] = {
            "calls": _plain(list(gp.rescue.calls.values())),
            "moving": list(map(list, gp.rescue.moving.items())),
            "hits": list(map(list, gp.rescue.hits.items())),
            "recoveries": _plain(gp.rescue.recoveries),
            "medical": _plain(gp.rescue.medical),
            "clearances": _plain(gp.rescue.clearances),
        }
    if gp.intel is not None:
        data["strategy"] = gp.intel.record()
    if gp.period_timing and gp.period_timing.equipment.paper:
        data["period_timing"] = gp.period_timing.record(gp.race.active)
    if gp.crews:
        data["crews"] = {"grid": _plain(gp.mechanics_setup), "state": [c.record() for c in gp.crews]}
    if gp.personnel is not None:
        data["personnel"] = gp.personnel.record()
    if gp.steering_setup is not None or any(
        c.rack != steering.Steering(c.lube.year, *steering.stock(c.lube.year)) for c in gp.cars
    ):
        data["racks"] = [c.rack.to_dict() for c in gp.cars]
    if gp.hydraulic_setup is not None or any(
        c.hydraulics != hydraulics.Hydraulics.build(c.lube.year, c.gear_setup) for c in gp.cars
    ):
        data["hydraulics"] = [c.hydraulics.to_dict() for c in gp.cars]
    if gp.electrical_setup is not None or any(c.electrical != electrical.Electrical() for c in gp.cars):
        data["electrical"] = [c.electrical.to_dict() for c in gp.cars]
    if gp.fuel_setup is not None or any(c.delivery.tick or c.delivery.wear or c.delivery.reserve_wear
                                        or c.delivery.mode != int(i >= 2) for i, c in enumerate(gp.cars)):
        data["delivery"] = [c.delivery.to_dict() for c in gp.cars]
    if gp.gear_setup is not None or any(c.gear_wear for c in gp.cars):
        data["gear_wear"] = [c.gear_wear for c in gp.cars]
    if gp.engines is not None:
        data["engine_pool"] = engine_life.race_stock(gp)
    elif any(c.ignition.recorded for c in gp.cars):
        data["ignition"] = [c.ignition.to_dict() for c in gp.cars]
    for name, (group, schema) in _groups(gp).items():
        data[name] = (
            [_copy(o, schema) for o in group] if isinstance(group, list) else _copy(group, schema)
        )
    if any(c.flex for c in gp.cars):
        data["flex"] = [c.flex.record(c.suspension) if c.flex else None for c in gp.cars]
    rigs = _suspended_cars(gp)
    if rigs:
        data["suspension"] = [
            _plain(car.suspension.to_dict()) if car.suspension is not None else None
            for car in rigs
        ]
    if gp.weather.enabled:
        # Cars displace water each tick, while the displayed line is sampled at 4 Hz.
        data["water"] = _encode(gp.weather.grid)
        data["line"] = _encode(gp.weather.line)
    return data


def _suspended_cars(gp):
    # Classic events only record the principal's pair. A full GP1 field
    # includes rival dampers and the extra works car on the guest licence.
    if any(c.suspension for c in gp.cars[2:]):
        return gp.cars
    return gp.cars[:2] if any(c.suspension for c in gp.cars[:2]) else ()


def _suspension_states(gp, raw):
    # Validate every damper before changing any car.
    cars = _suspended_cars(gp)
    _check(type(raw) is list and len(raw) == len(cars))
    states = []
    for car, row in zip(cars, raw, strict=True):
        _check((car.suspension is not None) == (row is not None))
        state = None
        if row is not None:
            state = SuspensionState(car.suspension.setup)
            state.restore(row)
        states.append(state)
    return states


def _read_stints(raw, old_rubber, old_pressure, has_sets):
    schema = STINT.copy()
    # Older race files held a single water and surface reading. Preserve
    # that uniform contact until the next scheduled 10 Hz sample.
    if all(isinstance(row, dict) and not {"film", "lift", "roughness"}.intersection(row) for row in raw):
        raw = [dict(row, film=[row["water"]] * 4, lift=[row["_lift_loss"]] * 4,
                    roughness=[1.0] * 4) for row in raw]
    if has_sets:
        schema["set_id"] = _text
    if not old_pressure:
        # Decode with the matching cold setting after validating the setup.
        schema["pressure"] = lambda value: value
    if old_rubber:
        del schema["rubber"]
    # Through v0.14.16 every car recorded one temperature and wear fraction.
    # Require the same complete format on all six cars. A missing tread in
    # one row of a modern save is corruption, not an invitation to reset it.
    if all(isinstance(row, dict) and "tread" not in row for row in raw):
        legacy = {key: read for key, read in schema.items() if key != "tread"}
        legacy.update(temp=_number, wear=_fraction)
        rows = [_fields(row, legacy) for row in raw]
        for row in rows:
            row["tread"] = Tread.uniform(row.pop("temp"), row.pop("wear"))
        return rows
    return [_fields(row, schema) for row in raw]


def _old_stops(pits):
    """Add Auto to old tyre orders without modifying the caller's records."""
    def auto(stop):
        _check(type(stop) is dict and "set_id" not in stop)
        return dict(stop, set_id=None)

    def visit(v):
        _check(type(v) is dict and "stop" in v)
        return dict(v, stop=auto(v["stop"]))

    _check("plans" in pits and "visits" in pits)
    pits["plans"] = _rows(_rows(auto), 6)(pits["plans"])
    pits["visits"] = _rows(_optional(visit), 6)(pits["visits"])


def migrate_plan(stock, i, stops, locked=None):
    """Adapt excess v0.14.19 tyre requests without changing fuel, timing or repairs."""
    remaining = [0] * 4
    for item in stock.sets[i].values():
        if item.usable and item.code not in (stock.fitted[i], locked):
            remaining[item.compound] += 1
    excess = []
    # Protect later requests before substituting for overbooked compounds.
    for stop in stops:
        if stop.compound is not None:
            if remaining[stop.compound]:
                remaining[stop.compound] -= 1
            else:
                excess.append(stop)
    for stop in excess:
        stop.compound = next((c for c in (1, 0, 2) if remaining[c]), None)
        if stop.compound is not None:
            remaining[stop.compound] -= 1


def _read_allocation(gp, rows, data, legacy):
    """Validate the rack, the car and the crew's locked order together."""
    rack = Allocation.from_dict(data["allocation"]) if "allocation" in data else Allocation()
    if legacy:
        # A pre-allocation race only recorded the fitted tyres. Seed one set
        # per driver from the original readings, including any puncture.
        rack = Allocation()
    for i, row in enumerate(rows["stints"]):
        if legacy:
            fitted = Stint(row["compound"], row["fuel"], row["setup"])
            vars(fitted).update(row)
            rack.adopt(i, fitted, session="race", length=gp.track.length)
            row["set_id"] = rack.fitted[i]
        else:
            _check(row["set_id"] == rack.fitted[i])
            rack.validate(i, row)
        sets = rack.sets[i]
        _check(sets[rack.fitted[i]].history[-1] == "race")
        plan = rows["pits"]["plans"][i]
        for stop in plan:
            if stop.set_id is not None:
                _check(stop.set_id in sets and sets[stop.set_id].compound == stop.compound)
        visit = rows["pits"]["visits"][i]
        if visit and visit.stop.compound is not None:
            order = visit.stop
            if legacy:
                if visit.fitted:
                    order.set_id = rack.fitted[i]
                else:
                    selected = rack.choose(i, order.compound, "race")
                    _check(selected is not None)
                    order.set_id = selected.code
            _check(order.set_id in sets and sets[order.set_id].compound == order.compound)
            retained = visit.jam and visit.jam.decision == "release"
            _check((order.set_id == rack.fitted[i]) == (visit.fitted and not retained))
            _check(visit.fitted or sets[order.set_id].usable)
        elif visit:
            _check(visit.stop.set_id is None)
        mismatch = rows["pits"]["tyre_mismatches"][i]
        if mismatch:
            receipt = next((work for work in rows["pits"]["history"][i] if work.lap == mismatch.lap), None)
            _check(receipt is not None and receipt.set_id == rack.fitted[i] == mismatch.actual_set_id)
            _check(receipt.compound == mismatch.actual_compound)
            _check(receipt.intended_tyres == (mismatch.intended_compound, mismatch.intended_set_id))
        for work in (*rows["pits"]["history"][i], *([visit] if visit else [])):
            actual = work.stop if isinstance(work, Visit) else work
            if actual.set_id:
                _check(actual.set_id in sets and sets[actual.set_id].compound == actual.compound)
            if work.intended_tyres:
                compound, code = work.intended_tyres
                _check(code in sets and sets[code].compound == compound and actual.set_id is not None)
                _check(actual.compound != compound and not work.wrong_car)
        preparation = rows["pits"]["preparations"][i]
        if preparation:
            _check(0 < preparation.lap < gp.laps and 1 <= len(preparation.moves) <= 3)
            if preparation.set_id is None:
                _check(preparation.compound is None and not preparation.wrong_car)
                _check(len(preparation.moves) == 1 and preparation.moves[0].phase == "return")
            else:
                last = preparation.moves[-1]
                _check(preparation.set_id in sets and sets[preparation.set_id].compound == preparation.compound)
                _check(last.phase == "fetch" and not last.wrong)
                if last.set_id != preparation.set_id:
                    _check(len(preparation.moves) == 1 and last.compound != preparation.compound)
                    _check(not preparation.wrong_car and not preparation.reported)
            prior = None
            now = rows["race"]["elapsed"]
            for move in preparation.moves:
                _check(move.set_id in sets and sets[move.set_id].compound == move.compound)
                _check(0 <= move.start < move.end <= now + 25 and move.end - move.start <= 12)
                _check(prior is None or abs(move.start - prior.end) <= 1e-6)
                prior = move
        if legacy:
            migrate_plan(rack, i, plan, visit.stop.set_id if visit else None)
    return rack


def _black_flags(raw, rows):
    race, director = rows["race"], rows["director"]
    values = _fields(raw, {
        "pending": _rows(_tuple(_driver, _choice(range(BLACK_FLAG_LIMIT)), _flag)),
        "returned": _rows(_driver),
    })
    pending = {i: BlackFlag(missed, requested) for i, missed, requested in values["pending"]}
    returned = set(values["returned"])
    _check(len(pending) == len(values["pending"]) and len(returned) == len(values["returned"]))
    _check(pending.keys() <= set(race["active"]) and (not pending or not director["countdown"]))
    _check(returned <= race["retired"] and all(director["reasons"][i] == "Disqualified" for i in returned))
    for i, visit in enumerate(rows["pits"]["visits"]):
        if visit and visit.black_flag:
            _check(i in pending and visit.phase in ("in", "queue"))
            _check(not any((visit.service, visit.added, visit.fitted, visit.repair_seconds)))
            stop = visit.stop
            _check(stop.compound is None and not (stop.fuel or stop.repairs or stop.set_id))
        elif visit:
            _check(visit.service > 0)
    return pending, returned


def _read_officiating(raw, rows, pending):
    state = Officiating(6)
    records = _rows(_tuple(_choice(range(STRIKE_LIMIT + 1)), _number, _flag), 6)(raw)
    for i, (strikes, distance, reported) in enumerate(records):
        _check(0 <= distance <= WRONG_WAY_BLACK_FLAG)
        _check(reported == (distance >= WRONG_WAY_WARNING) and (not reported or strikes > 0))
        _check(not rows["director"]["countdown"] or not (strikes or distance))
        if i in rows["race"]["active"] and (strikes == STRIKE_LIMIT or distance == WRONG_WAY_BLACK_FLAG):
            _check(i in pending)
        state.strikes[i] = strikes
        state.wrong_way[i] = distance
        state.wrong_way_reported[i] = reported
    return state


def _validate(gp, rows):
    race = rows["race"]
    field = list(range(6))
    finished = [i for i, v in enumerate(race["finish"]) if v is not None]
    _check(sorted(race["order"]) == sorted(rows["director"]["last_order"]) == field)
    _check(sorted([*race["active"], *race["retired"], *finished]) == field)
    _check(race["winner"] in finished if finished else race["winner"] is None)
    race["disqualified"] = {i for i, reason in enumerate(rows["director"]["reasons"])
                            if reason == "Disqualified"}
    _check(race["disqualified"] <= race["retired"])
    _check(rows["director"]["countdown"] <= 360)
    _check(all(d["index"] < gp.pack.road.n for d in rows["drivers"]))
    _check(all(c["MASS"] > 0 and c["YAW_INERTIA"] > 0 for c in rows["cars"]))
    count = len(gp.track.gates)
    for i, t in enumerate(rows["timers"]):
        _check(t["next_gate"] < count and t["laps"] <= gp.laps)
        if t["active"] and not t["invalid"]:
            # A later sector split depends on timestamps already earned.
            base = t["laps"] * count
            _check(all(base + k in race["_stamps"][i] for k in range(t["next_gate"] or count)))
        near = race["_near"][i]
        if near:
            section, point = near
            _check(section < count and point <= len(gp.race._arcs[section]))
        stint = rows["stints"][i]
        _check(stint["age"] >= 0)
        _check(0 <= stint["fuel"] <= CAPACITY)
        _check(0 <= stint["water"] <= 1 and 0 <= stint["_lift_loss"] <= 0.16)
        _check(stint["_stress"] > 0 and stint["_wear_factor"] > 0)
        _check(max(stint["lift"]) <= 0.16 and min(stint["roughness"]) > 0)
        _check(abs(sum(stint["film"]) / 4 - stint["water"]) <= 1e-10)
        _check(abs(sum(stint["lift"]) / 4 - stint["_lift_loss"]) <= 1e-10)
        _check(abs(sum(stint["roughness"]) - 4) <= 1e-10)
        stops = rows["pits"]["plans"][i]
        visit = rows["pits"]["visits"][i]
        missing = set(WING_JOBS).difference(fitted_wings(gp.cars[i].wing))
        for stop in stops:
            _check(0 < stop.lap < gp.laps and 0 <= stop.fuel <= CAPACITY)
            _check(missing.isdisjoint(stop.repairs))
        _check(visit is None or missing.isdisjoint(visit.stop.repairs))
        work = [*rows["pits"]["history"][i], *([visit] if visit else [])]
        for receipt in work:
            compound = receipt.stop.compound if isinstance(receipt, Visit) else receipt.compound
            jam = receipt.jam
            retained = bool(jam and jam.decision == "release")
            _check(0 <= receipt.tyre_wait <= 22 and (not receipt.tyre_wait or compound is not None or retained))
            _check(not receipt.wrong_car or (compound is None and receipt.added == 0))
            if jam:
                _check(not receipt.wrong_car and (not jam.pending or jam.needs_backup and not jam.decision))
                _check(0 < jam.skipped <= 20 if retained else jam.skipped == 0)
                _check(not jam.decision or jam.needs_backup)
                if isinstance(receipt, Visit):
                    _check(compound is not None and (not jam.pending or receipt.phase == "service"))
                else:
                    _check(not jam.pending and retained == (compound is None))
        if gp.era and not gp.era.rules.refuelling:
            _check(visit is None or (visit.added == 0 and visit.stop.fuel == 0))
            _check(all(stop.fuel == 0 for stop in stops))


def _read_rescue(gp, raw, race):
    from .intervention import Call
    from .medical import SITES as depots
    from .medical import Medical
    from .recovery import Clearance, Recovery
    from .recovery_cranes import SITES as cranes
    from .rescue_posts import SITES

    read_call = _record(
        Call, driver=_driver, post=_choice(tuple(SITES)), station=_natural,
        x=_number, y=_number, started=_number, retired=_flag, fire=_flag,
        recall=_optional(_number),
    )
    times = _rows(_tuple(_driver, _number))
    read_medical = _record(Medical, call=read_call, site=_choice(tuple(depots)), started=_number)
    read_recovery = _record(
        Recovery, driver=_driver, station=_natural, crane=_choice(tuple(cranes)),
        side=_choice((-1, 1)), medical=_flag, **_numbers("x y started depart"),
    )

    def read_job(row):
        # Older checkpoints have no ambulance handover recorded on a tow.
        if isinstance(row, dict) and "medical" not in row:
            row = dict(row, medical=False)
        return read_recovery(row)

    read_clearance = _record(
        Clearance, kind=_choice(("oil", "debris")), source=_driver,
        recall=_optional(_number), **_numbers("x y started dropped"),
    )
    _check(isinstance(raw, dict))
    # Checkpoints before vehicle recovery contained just the fire brigade.
    if "recoveries" not in raw and "clearances" not in raw:
        raw = dict(raw, recoveries=[], clearances=[])
    if "medical" not in raw:
        raw = dict(raw, medical=[])
    values = _fields(raw, {
        "calls": _rows(read_call), "moving": times, "hits": times,
        "recoveries": _rows(read_job), "clearances": _rows(read_clearance),
        "medical": _rows(read_medical),
    })

    def check_call(c):
        _check(c.station < len(gp.rescue.road))
        _check(0 <= c.x <= gp.track.width and 0 <= c.y <= gp.track.height)
        _check(0 <= c.started <= race["elapsed"])
        _check(c.recall is None or c.started <= c.recall <= race["elapsed"])
        _check(not c.retired or (c.driver in race["retired"] and c.recall is None))
        _check(not c.fire or c.retired)

    calls = {}
    for c in values["calls"]:
        check_call(c)
        _check(c.post not in calls)
        calls[c.post] = c
    parked = [c.driver for c in calls.values() if c.retired]
    _check(len(set(parked)) == len(parked))
    for key in ("moving", "hits"):
        pairs = values[key]
        _check(len(dict(pairs)) == len(pairs))
        _check(all(0 <= t <= race["elapsed"] for _, t in pairs))
    now = race["elapsed"]
    jobs, clearances = values["recoveries"], values["clearances"]
    medical = values["medical"]
    _check(len({j.driver for j in (*jobs, *medical)}) == len(jobs) + len(medical))
    depots_free = {}
    for m in medical:
        check_call(m.call)
        _check(m.call.retired and m.side == SITES[m.call.post])
        _check(max(m.call.started, depots_free.get(m.site, 0)) <= m.started <= now + 2048)
        _check(now < m.end)
        if not m.call.clear(now):
            _check(calls.get(m.call.post) == m.call)
        depots_free[m.site] = m.end
    available = {}
    for job in jobs:
        _check(job.driver in race["retired"] and job.station < len(gp.rescue.road))
        _check(0 <= job.x <= gp.track.width and 0 <= job.y <= gp.track.height)
        _check(cranes[job.crane] == job.side and 0 <= job.started <= now < job.end)
        _check(max(job.started, available.get(job.crane, 0)) + 5 <= job.depart <= now + 2048)
        available[job.crane] = job.end
    _check(len(clearances) <= 32)
    for work in clearances:
        _check(0 <= work.x <= gp.track.width and 0 <= work.y <= gp.track.height)
        _check(0 <= work.dropped <= work.started <= now < work.end + 0.11)
        _check(work.recall is None or work.started <= work.recall <= min(now, work.finished))
    return calls, dict(values["moving"]), dict(values["hits"]), jobs, clearances, medical


def _legacy_health(raw, wear, keys):
    # Before 0.14.26 the clutch and gearbox had one service line.
    _check(isinstance(raw, dict))
    row = raw.copy()
    parts = set(COMPONENTS) - set(WING_JOBS)
    if "lubrication" not in keys:
        parts -= {"Oil", "Pump"}
    if "thermal" not in keys:
        parts.discard("Radiator")
    if "clutches" not in keys:
        parts = set(PARTS)
    if not set(WING_JOBS).isdisjoint(row["damage"]):
        parts.update(WING_JOBS)
    for field in ("damage", "warned"):
        values = row.get(field)
        _check(isinstance(values, dict) and values.keys() == parts)
        row[field] = dict.fromkeys(COMPONENTS, 0)
        row[field].update(values)
    if "clutches" not in keys:
        row["damage"]["Gearbox"] = wear
    if "legacy_wing_laps" not in row:
        row["legacy_wing_laps"] = [lap for lap, work in _rows(_tuple(_natural, _work))(row.get("repairs"))
                                   if "Front" in work or "Rear" in work]
    return _fields(row, HEALTH)


def _read_health(raw, wear, keys, wing):
    _check(isinstance(raw, dict) and isinstance(raw.get("damage"), dict))
    legacy = not {"clutches", "thermal", "lubrication"} <= keys or "legacy_wing_laps" not in raw
    if legacy:
        row = _legacy_health(raw, wear, keys)
    else:
        row = _fields(raw, HEALTH)
    fitted = fitted_wings(wing)
    _check(all(0 <= row["damage"][part] <= int(part in fitted) for part in WING_JOBS))
    _check(set(row["legacy_wing_laps"]) <= {lap for lap, work in row["repairs"]
                                          if "Front" in work or "Rear" in work})
    return row


def restore(gp, data):
    """Validate all records before applying a checkpoint to a fresh matching race."""
    groups = _groups(gp)
    keys = set(groups) | {"event", "rng", "ticks", "hazards", "log"}
    if isinstance(data, dict) and "incident_state" in data:
        keys.add("incident_state")
    if gp.control:
        keys.add("control")
    if isinstance(data, dict):
        keys.update({"black_flags", "officiating"} & data.keys())
    if gp.training is not None:
        keys.add("training")
    has_sets = isinstance(data, dict) and "allocation" in data
    if has_sets:
        keys.add("allocation")
    if isinstance(data, dict) and "surface" in data:
        keys.update(("surface", "pickup"))
    if isinstance(data, dict) and "grime" in data:
        keys.add("grime")
    if isinstance(data, dict) and "visors" in data:
        keys.add("visors")
    if isinstance(data, dict) and "climate" in data:
        keys.add("climate")
    if gp.gear_setup is not None or (isinstance(data, dict) and "gear_wear" in data):
        keys.add("gear_wear")
    if isinstance(data, dict) and "brakes" in data:
        keys.add("brakes")
    if gp.fitness_setup is not None or (isinstance(data, dict) and "physiology" in data):
        keys.add("physiology")
    if gp.mind_setup is not None or (isinstance(data, dict) and "psychology" in data):
        keys.add("psychology")
    if gp.relationship_setup is not None or (isinstance(data, dict) and "relationships" in data):
        keys.add("relationships")
    if isinstance(data, dict) and "strategy" in data and gp.intel is not None:
        keys.add("strategy")
    if (gp.period_timing and gp.period_timing.equipment.paper
            and isinstance(data, dict) and "period_timing" in data):
        keys.add("period_timing")
    if isinstance(data, dict) and "crews" in data:
        keys.add("crews")
    if isinstance(data, dict) and "personnel" in data:
        keys.add("personnel")
    if isinstance(data, dict) and "politics" in data:
        keys.add("politics")
    if gp.steering_setup is not None or (isinstance(data, dict) and "racks" in data):
        keys.add("racks")
    if gp.hydraulic_setup is not None or (isinstance(data, dict) and "hydraulics" in data):
        keys.add("hydraulics")
    if gp.electrical_setup is not None or (isinstance(data, dict) and "electrical" in data):
        keys.add("electrical")
    if gp.fuel_setup is not None or (isinstance(data, dict) and "delivery" in data):
        keys.add("delivery")
    if gp.oil_setup is not None or (isinstance(data, dict) and "lubrication" in data):
        keys.add("lubrication")
    if isinstance(data, dict) and "internals" in data:
        keys.add("internals")
        if "engine_pool" in data:
            keys.add("engine_pool")
        elif "ignition" in data and gp.engines is None:
            keys.add("ignition")
    if gp.cooling_setup is not None or (isinstance(data, dict) and "thermal" in data):
        keys.add("thermal")
    if isinstance(data, dict) and "clutches" in data:
        keys.update(("clutches", "diff_scrub"))
    if isinstance(data, dict) and "launch" in data:
        keys.update(("launch", "formation", "road_heights"))
    # Earlier Adelaide checkpoints have no intervention in progress.
    if gp.rescue and isinstance(data, dict) and "rescue" in data:
        keys.add("rescue")
    if isinstance(data, dict) and "flex" in data and any(c.flex for c in gp.cars):
        keys.add("flex")
    if _suspended_cars(gp):
        keys.add("suspension")
    if gp.weather.enabled:
        keys.update(("water", "line"))
    _check(isinstance(data, dict) and data.keys() == keys and data["event"] == _event(gp))
    try:
        if "training" in keys:
            from . import race_learning

            profiles = race_learning.restore_data(gp, data["training"])
        # v0.14.52 had signed shells but no stored motion. Start those
        # shells unloaded. Validate all new motion before applying any of it.
        if "flex" in keys:
            records = data["flex"]
            _check(type(records) is list and len(records) == len(gp.cars))
            flexes = []
            for car, record in zip(gp.cars, records, strict=True):
                _check((car.flex is None) == (record is None))
                flexes.append(car.flex.restored(record, car.suspension) if car.flex else None)
        index = -2 if gp.era or "turbos" in groups else -1
        if gp.ground is not None:
            # Dict equality alone would accept integer flags and boolean trims.
            _check(FloorGrid.from_dict(data["event"][index]) == gp.ground)
            index -= 1
        if gp.suspension is not None:
            _check(read_suspension(data["event"][index], gp.ground) == gp.suspension)
            index -= 1
        if "suspension" in keys:
            suspension = _suspension_states(gp, data["suspension"])
        if gp.brake_setup is not None:
            _check("brakes" in keys and read_setup(data["event"][index]) == gp.brake_setup)
            index -= 1
        if gp.gear_setup is not None:
            _check(gears.read_setup(data["event"][index]) == gp.gear_setup)
            index -= 1
        if gp.cooling_setup is not None:
            _check(cooling.read_setup(data["event"][index]) == gp.cooling_setup)
            index -= 1
        if gp.oil_setup is not None:
            _check(lubrication.read_setup(data["event"][index]) == gp.oil_setup)
            index -= 1
        if gp.fuel_setup is not None:
            _check(fuel_delivery.read_setup(data["event"][index]) == gp.fuel_setup)
            index -= 1
        if gp.electrical_setup is not None:
            _check(electrical.read_setup(data["event"][index]) == gp.electrical_setup)
            index -= 1
        year = gp.era.year if gp.era else 1967
        if gp.hydraulic_setup is not None:
            _check(hydraulics.read_setup(data["event"][index], year) == gp.hydraulic_setup)
            index -= 1
        if gp.steering_setup is not None:
            _check(steering.read_setup(data["event"][index], year) == gp.steering_setup)
            index -= 1
        if gp.fitness_setup is not None:
            _check(physiology.read_setup(data["event"][index]) == gp.fitness_setup)
            index -= 1
        if gp.mind_setup is not None:
            _check(psychology.read_setup(data["event"][index]) == gp.mind_setup)
            index -= 1
        if gp.relationship_setup is not None:
            _check(relationships.History(data["event"][index]).record() == gp.relationship_setup)
        if "personnel" in keys:
            _check(personnel.Crew.read(data["personnel"]) == gp.personnel)
        policy = politics.Politics.read(gp.politics_setup)
        if "politics" in keys:
            saved = data["politics"]
            _check(type(saved) is dict and saved.keys() == {"grid", "state"})
            _check(politics.Politics.read(saved["grid"]) == policy)
            current = politics.Politics.read(saved["state"])
            current.validate_race(policy, gp.politics)
            policy = current
        links = (relationships.Relations.from_dict(data["relationships"])
                 if "relationships" in keys else relationships.Relations())
        if "psychology" in keys:
            _check(type(data["psychology"]) is list and len(data["psychology"]) == 6)
            minds = [psychology.Mind.from_dict(row, gp.cars[i].mind, i)
                     for i, row in enumerate(data["psychology"])]
        else:
            minds = [psychology.Mind(e.name, psychology.Temperament.for_driver(e)) for e in gp.field]
        conditions = physiology.restore_drivers(gp, data["physiology"]) if "physiology" in keys else None
        if "racks" in keys:
            racks = _rows(steering.Steering.from_dict, 6)(data["racks"])
            for car, rack in zip(gp.cars, racks, strict=True):
                _check(rack.year == year and rack.index == car.rack.index)
        else:
            racks = [steering.Steering(year, *steering.stock(year)) for _ in gp.cars]
        if "hydraulics" in keys:
            lines = _rows(hydraulics.Hydraulics.from_dict, 6)(data["hydraulics"])
            for car, line in zip(gp.cars, lines, strict=True):
                _check(line.year == year and line.assisted == car.hydraulics.assisted)
        else:
            lines = [hydraulics.Hydraulics.build(year, car.gear_setup) for car in gp.cars]
        if "electrical" in keys:
            circuits = _rows(electrical.Electrical.from_dict, 6)(data["electrical"])
            for car, system in zip(gp.cars, circuits, strict=True):
                _check(car.electrical.size == system.size)
        else:
            circuits = [electrical.Electrical() for _ in gp.cars]
        if "delivery" in keys:
            feeds = _rows(fuel_delivery.Delivery.from_dict, 6)(data["delivery"])
            for i, feed in enumerate(feeds):
                _check(feed.tank == gp.cars[i].delivery.tank)
                _check(feed.cut_mask < 1 << cylinders(gp.cars[i], i))
        else:
            # Earlier races have no fuel hardware record. Start with a full
            # rail and leave the saved fuel load and all existing faults alone.
            feeds = [fuel_delivery.Delivery(mode=int(i >= 2)) for i in range(6)]
        if "lubrication" in keys:
            _check(type(data["lubrication"]) is list and len(data["lubrication"]) == 6)
            systems = [lubrication.Lubrication.from_dict(raw) for raw in data["lubrication"]]
            for car, system in zip(gp.cars, systems, strict=True):
                _check(system.setup == car.lube.setup and system.year == car.lube.year)
                if gp.reliability.mode == "off":
                    _check(not system.failure and not system.leak)
                    if "engine_pool" not in keys:
                        _check(not system.pump_wear and not system.bearing_wear)
        if "thermal" in keys:
            _check(type(data["thermal"]) is list and len(data["thermal"]) == 6)
            cores = [cooling.Cooling.from_dict(raw) for raw in data["thermal"]]
            for car, core in zip(gp.cars, cores, strict=True):
                _check(core.setup == car.thermal.setup)
                if gp.reliability.mode == "off":
                    _check(not any((core.damage, core.failure, core.blockage, core.exposure)) and core.level == 1)
        wear = _rows(_fraction, 6)(data.get("gear_wear", [0.0] * 6))
        _check(gp.reliability.mode != "off" or not any(wear))
        if "clutches" in keys:
            _check(type(data["clutches"]) is list and len(data["clutches"]) == 6)
            clutches = [
                Clutch.from_dict(raw, car)
                for raw, car in zip(data["clutches"], gp.cars, strict=True)
            ]
            scrub = _rows(_fraction, 6)(data["diff_scrub"])
        if gp.era:
            entry = data["event"][-1]
            _check(type(entry["year"]) is int and type(entry["turbo"]) is bool)
        elif "turbos" in groups:
            read_turbo_setup(data["event"][-1])
        ticks = _natural(data["ticks"])
        if "brakes" in keys:
            _check(type(data["brakes"]) is list and len(data["brakes"]) == 6)
            brakes = [
                Brakes.from_dict(row, car.brakes.material, setup_at(gp.brake_setup, i))
                for i, (row, car) in enumerate(zip(data["brakes"], gp.cars, strict=True))
            ]
            if not gp.brake_failures:
                _check(all(not b.failed and not any(b.crack) for b in brakes))
        hazards = _rows(_hazard)(data["hazards"])
        log = _rows(_tuple(_number, _driver, _text))(data["log"])
        rng = random.Random(0)
        version, words, gaussian = data["rng"]
        rng.setstate(
            (_natural(version), tuple(_rows(_natural, 625)(words)), _optional(_number)(gaussian))
        )
        # No failure state or corresponding alert mask was saved before v0.14.18.
        # The mask distinguishes an older grid from a damaged modern checkpoint.
        _check(isinstance(data["pits"], dict))
        old_rubber = "rubber_warning" not in data["pits"]
        old_pressure = "pressure_warning" not in data["pits"]
        rows = {}
        for name, (group, schema) in groups.items():
            if isinstance(group, list):
                _check(isinstance(data[name], list) and len(data[name]) == len(group))
                if schema is STINT:
                    rows[name] = _read_stints(data[name], old_rubber, old_pressure, has_sets)
                elif schema is HEALTH:
                    rows[name] = [_read_health(row, wear[i], keys, gp.cars[i].wing)
                                  for i, row in enumerate(data[name])]
                else:
                    rows[name] = [_fields(row, schema) for row in data[name]]
            elif schema is PITS:
                pits = data[name].copy()
                if not has_sets:
                    _old_stops(pits)
                pits.setdefault("rubber_warning", [0, 0])
                pits.setdefault("pressure_warning", [0, 0])
                pits.setdefault("preparations", [None] * 6)
                pits.setdefault("tyre_mismatches", [None] * 6)
                rows[name] = _fields(pits, schema)
            else:
                rows[name] = _fields(data[name], schema)
        intel = gp.intel.restored(data, gp.laps) if gp.intel else None
        incident_state = incidents.decode(
            data.get("incident_state"), elapsed=rows["race"]["elapsed"],
            cars=len(gp.cars), hazards=hazards,
        )
        crews = mechanics.restore(gp, data, rows["pits"], rows["race"]["elapsed"])
        for i in (links.loan, links.engaged):
            _check(i == -1 or rows["director"]["tactics"][i] == "yield")
        temperatures = rows["director"].pop("temperature")
        for i, row in enumerate(rows["cars"]):
            if "thermal" in keys:
                core = cores[i]
                _check(core.coolant == temperatures[i])
            else:
                # The old single reading represents coolant. Estimate warm oil
                # and keep the old warning and cut until the next sample.
                core = cooling.Cooling()
                _check(-50 <= temperatures[i] <= 180)
                core.coolant = temperatures[i]
                core.oil = core.coolant + 5
                core.protected = rows["director"]["cooling"][i]
                core.warning = rows["director"]["warned"][i]
            row["thermal"] = core
            if "lubrication" in keys:
                system = systems[i]
            else:
                # A v0.14.28 engine above the old leak threshold already
                # dropped oil. Preserve its leak and spill clock on resume.
                system = lubrication.Lubrication(year=gp.cars[i].lube.year)
                health = rows["health"][i]
                if health["damage"]["Engine"] >= 0.67 and gp.reliability.mode != "off":
                    system.leak = health["damage"]["Oil"] = 0.42
                    health["cause"]["Oil"] = "Engine seal"
            row["lube"] = system
            health = rows["health"][i]
            block = health["damage"]["Engine"]
            share = 0.0
            if "internals" in keys:
                engines = data["internals"]
                _check(type(engines) is list and len(engines) == 6)
                item = engines[i]
                _check(type(item) is dict and item.keys() == {"state", "defect_share"})
                engine = EngineInternals.from_dict(item["state"])
                share = _fraction(item["defect_share"])
                if share:
                    fault = health["fault"]
                    _check(share <= min(block, 0.34) and fault and fault.part == "Engine" and fault.diagnosed)
                if gp.reliability.mode == "off":
                    _check(not share and (not engine.severity or "engine_pool" in keys))
            else:
                # Older checkpoints carry block damage and bearing wear separately.
                engine = EngineInternals.from_legacy(block if gp.reliability.mode != "off" else 0)
            health["defect_share"] = share
            row["internals"] = engine
            speeds = gp.cars[i].REDLINE_SPEED
            _check(row["gear"] in speeds and rows["health"][i]["last_shift"] in speeds)
            row["gear_wear"] = wear[i]
            if "clutches" in keys:
                clutch = clutches[i]
                _check(not clutch.retry or (row["gear"] == 0 and row["_shift_time"] > 0))
                _check(not clutch.lost or row["gear"] != clutch.lost)
                if gp.reliability.mode == "off":
                    _check(not any((clutch.failure, clutch.retry, clutch.lost, clutch.misses,
                                    clutch.wear, clutch.shaft, clutch.differential)))
                row["clutch"] = clutch
                row["diff_scrub"] = scrub[i]
        for stint, car, health in zip(rows["stints"], rows["cars"], rows["health"], strict=True):
            _check(car["puncture"] == health["puncture"])
            if old_rubber:
                stint["rubber"] = Rubber()
                if car["puncture"]:
                    stint["rubber"].risk[CORNERS.index(car["puncture"])] = 1.0
            if old_pressure:
                pressure = Pressure.legacy(stint["setup"], stint["tread"], stint["age"])
                if car["puncture"]:
                    pressure.flat(car["puncture"])
            else:
                pressure = Pressure.from_dict(stint["pressure"], stint["setup"])
                for corner, psi in zip(CORNERS, pressure.psi, strict=True):
                    _check((corner == car["puncture"]) == (psi == 0))
                if gp.reliability.mode == "off":
                    _check(not any(pressure.leak))
            stint["pressure"] = pressure
        _validate(gp, rows)
        black_flags, black_flag_returns = _black_flags(data.get("black_flags", {
            "pending": [], "returned": [],
        }), rows)
        officiating = (_read_officiating(data["officiating"], rows, black_flags)
                       if "officiating" in keys else Officiating(len(gp.cars)))
        control = gp.control.restored(data["control"], rows) if gp.control else None
        timing = gp.period_timing
        if timing and timing.equipment.paper:
            if "period_timing" in keys:
                _check(data["period_timing"] is not None)
            timing = timing.restored(data.get("period_timing"), rows, len(gp.track.gates))
        formation = None
        if "launch" in keys:
            countdown = rows["director"]["countdown"]
            launch = Launch.from_dict(data["launch"], gp, countdown=countdown)
            if data["formation"] is not None:
                formation = FormationLap(gp, data["formation"])
                _check(not launch.legacy)
                if formation.active:
                    _check(countdown == 360 and not ticks and not launch.armed)
                    _check(rows["race"]["elapsed"] == 0)
            for car, height in zip(rows["cars"], _rows(_number, 6)(data["road_heights"]), strict=True):
                car["road_height"] = height
        else:
            # Resuming a pre-0.14.27 start must not re-roll the grid or apply a penalty.
            launch = Launch(gp, legacy=True)
        grime = [CLEAN] * 6
        visors = [CLEAR] * 6
        if "visors" in keys:
            read_visor = _tuple(_fraction, _fraction, _fraction, _natural, _fraction, _fraction)
            visors = [Visor(*row) for row in _rows(read_visor, 6)(data["visors"])]
        if "grime" in keys:
            read_grime = _tuple(_fraction, _fraction, _fraction, _fraction)
            grime = [Grime(*row) for row in _rows(read_grime, 6)(data["grime"])]
        if "surface" in keys:
            pickup = _rows(_tuple(_fraction, _fraction, _fraction, _fraction), 6)(data["pickup"])
            surface = Surface.from_dict(gp.track, data["surface"])
        else:
            # Before v0.14.21 there was no record of road or tyre deposits.
            pickup = [(0.0,) * 4] * 6
            surface = Surface(gp.track)
        legacy = not has_sets or old_rubber or old_pressure or "tread" not in data["stints"][0]
        rack = _read_allocation(gp, rows, data, legacy)
        pool = engine_life.read_stock(gp, data, rows)
        if pool is None:
            sparks = _rows(Ignition.from_dict, 6)(data["ignition"]) if "ignition" in keys else [
                Ignition(cylinders(car, i)) for i, car in enumerate(gp.cars)
            ]
            _check(all(sparks[i].count == cylinders(car, i) for i, car in enumerate(gp.cars)))
        if "rescue" in keys:
            rescue = _read_rescue(gp, data["rescue"], rows["race"])
        if gp.weather.enabled:
            water = _decode(data["water"], gp.weather.grid)
            line = _decode(data["line"], gp.weather.line)
        # Stage the evaporation field separately until all validation succeeds.
        forecast = copy(gp.weather)
        if "climate" in keys:
            climate = Climate.from_dict(forecast, data["climate"])
            _check(climate.elapsed <= rows["race"]["elapsed"] + 1e-6)
        else:
            # Old saves have a film and a clock but no stored heat.
            if gp.weather.enabled:
                forecast.grid = water
            climate = Climate(forecast, gp.climate.start_hour)
            climate.update(rows["race"]["elapsed"], initial=True)
    except (ValueError, TypeError, OverflowError, zlib.error) as exc:
        raise ValueError("Invalid race checkpoint") from exc
    for name, (group, _) in groups.items():
        if isinstance(group, list):
            for obj, row in zip(group, rows[name], strict=True):
                vars(obj).update(row)
        else:
            vars(group).update(rows[name])
    engine_life.bind_restored(gp, pool)
    production.install(gp, gp.hardware)
    gp.relationships = links
    gp.politics = policy
    gp.crews = crews
    gp.intel = intel
    gp.period_timing = timing
    gp.control = control
    gp.officiating = officiating
    gp.black_flags = black_flags
    gp.black_flag_returns = black_flag_returns
    for car, mind in zip(gp.cars, minds, strict=True):
        car.mind = mind
    if conditions is None:
        # v0.14.39 stored the driver's local effort at the steering rack.
        for car, link in zip(gp.cars, racks, strict=True):
            car.physio = physiology.DriverCondition(car.physio.name, year, arms=link.fatigue)
    else:
        for car, condition in zip(gp.cars, conditions, strict=True):
            car.physio = condition
    for car, feed, circuit, hydraulic, steering_rack in zip(gp.cars, feeds, circuits, lines, racks, strict=True):
        car.rack = steering_rack
        car.delivery = feed
        car.electrical = circuit
        car.hydraulics = hydraulic
    if pool is None:
        for car, spark in zip(gp.cars, sparks, strict=True):
            car.ignition = spark
    gp.launch = launch
    gp.formation = formation
    if "training" in keys:
        race_learning.resume(gp, profiles)
    gp.pack.ticks = ticks
    gp.rng = rng
    gp.hazards[:] = hazards
    incidents.install(gp.reliability, incident_state)
    gp.wheel_obstructions = gp.sample_wheel_obstructions()
    gp.reliability.log[:] = log
    if gp.rescue:
        dispatch = gp.rescue
        (dispatch.calls, dispatch.moving, dispatch.hits,
         dispatch.recoveries, dispatch.clearances, dispatch.medical) = (
            rescue if "rescue" in keys else ({}, {}, {}, [], [], [])
        )
    if "suspension" in keys:
        for car, state in zip(_suspended_cars(gp), suspension, strict=True):
            car.suspension = state
    if "flex" in keys:
        for car, flex in zip(gp.cars, flexes, strict=True):
            car.flex = flex
            if flex:
                (car.suspension or flex.stock).twist = flex.state.angle
    # The next vehicle tick uses the previous tick's tyre grip, even when
    # the weather model won't call Stint.apply before the cars move.
    gp.allocation = rack
    gp.surface = surface
    gp.weather.evaporation = forecast.evaporation
    climate.weather = gp.weather
    gp.climate = climate
    for i, (stint, car) in enumerate(zip(gp.stints, gp.cars, strict=True)):
        gp.health[i].apply_wings(car)
        car.pickup = pickup[i]
        car.grime = grime[i]
        car.visor = visors[i]
        if "clutches" not in keys:
            car.clutch.ambient = car.clutch.temperature = climate.ambient
            if gp.reliability.mode != "off":
                car.clutch.wear = min(1.0, max(0.0, gp.health[i].damage["Clutch"]))
        car.brakes = brakes[i] if "brakes" in keys else Brakes(car.brakes.material, climate.ambient)
        rack.restore(i, stint)
        stint.apply_tread(car)
    if gp.ground is not None:
        # The paused dashboard and chassis pose need a reading before the
        # first resumed tick. Derive it from the validated motion and road.
        for car in gp.cars:
            car.floor_reading = car.floor_at(car.speed, gp.track)
    if "turbos" in groups:
        for i, car in enumerate(gp.cars):
            if not car.turbo:
                continue
            car.boost_limit = BOOST_LIMIT[gp.stints[i].mixture]
            car.cooling_limit = COOLING_LIMIT if gp.cooling[i] or car.lube.protected else 1.0
    if gp.weather.enabled:
        gp.weather.grid[:] = water
        gp.weather.line[:] = line
