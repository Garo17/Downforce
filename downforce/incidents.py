"""Supplemental contact records and track hazards for the GP race director."""

from dataclasses import asdict, dataclass, field, fields
from itertools import pairwise
from math import isfinite
from random import Random

from .npc_contact import NpcHit
from .wheel_loss import WheelLoss
from .wheel_recovery import WheelPickup

CORNERS = ("FL", "FR", "RL", "RR")
PANELS = {"Front": "nose panel", "Rear": "rear panel"}
COOLANT = "coolant"
CRASH_SPEED = 15.0
# Normal closing speed at which the driver stops even if the car can still run.
HARD_CRASH_SPEED = 20.0
CRASH_LIMIT = 96


@dataclass(frozen=True, slots=True)
class Crash:
    driver: int
    elapsed: float
    kind: str
    normal_speed: float
    slide_speed: float
    end: str
    side: str
    severity: float
    x: float
    y: float


@dataclass(slots=True)
class Incidents:
    crashes: list[Crash] = field(default_factory=list)

    def impact(self, driver, elapsed, car, hit, severity):
        if hit.speed < CRASH_SPEED:
            return
        event = Crash(
            driver, elapsed, getattr(hit, "kind", "impact"), hit.speed,
            getattr(hit, "slide", 0.0), hit.end, hit.side, severity, car.x, car.y,
        )
        self.crashes.append(event)
        del self.crashes[:-CRASH_LIMIT]


def measured_contact(car, impact):
    """Recover this tick's contact angle before the audio mailbox is drained."""
    for when, strike in reversed(car._strikes):
        if when != car._strike_time:
            break
        if (
            strike.kind != "debris" and strike.speed == impact.speed
            and strike.end == impact.end and strike.side in (impact.side, "centre")
        ):
            return strike
    return impact


def campaign_batch(setup, parts):
    """The lot determines the affected component. Both fitted parts carry the risk."""
    risk = setup.get("batch_risk", 0)
    if not risk:
        return ()
    rng = Random(setup.get("batch_id", 0) ^ 0x196725)
    if rng.randrange(100) >= risk:
        return ()
    part = rng.choice(parts)
    threshold = rng.uniform(0.9, 2.4)
    factors = [rng.uniform(0.80, 0.99), rng.uniform(1.06, 1.30)]
    rng.shuffle(factors)
    return tuple((part, "Batch", threshold * factor) for factor in factors)


@dataclass(slots=True)
class _CarIncident:
    detached: set[str] = field(default_factory=set)
    slow_punctures: dict[str, float] = field(default_factory=dict)
    last_coolant_spill: float = -10.0


@dataclass(slots=True)
class _Decoded:
    cars: list[_CarIncident]
    crashes: list[Crash]
    details: list[str]
    wheels: list = field(default_factory=list)
    wheel_pickups: tuple = ()
    npc_hits: tuple = ()


def record(reliability):
    data = {
        "cars": [
            {
                "detached": sorted(car.detached),
                "slow_punctures": dict(car.slow_punctures),
                "last_coolant_spill": car.last_coolant_spill,
            }
            for car in reliability.cars
        ],
        "crashes": [asdict(event) for event in reliability.incidents.crashes],
        "hazard_details": [hazard.detail for hazard in reliability.hazards],
    }
    cars = reliability.gp.cars
    if any(car.loose_wheel or car.wheel_loss for car in cars):
        data["wheels"] = [
            [car.loose_wheel, asdict(car.wheel_loss) if car.wheel_loss else None] for car in cars
        ]
    if (pickups := getattr(reliability.gp, "wheel_pickups", ())):
        data["wheel_pickups"] = [asdict(job) for job in pickups]
    if (hits := getattr(reliability.gp, "npc_hits", ())):
        data["npc_hits"] = [asdict(hit) for hit in hits]
    return data


def _check(valid):
    if not valid:
        raise ValueError("Invalid race incident data")


def _number(value, lower, upper=float("inf")):
    _check(type(value) in (int, float) and lower <= value <= upper and isfinite(value))
    return value


def _car(raw, elapsed):
    _check(type(raw) is dict and raw.keys() == {f.name for f in fields(_CarIncident)})
    detached = raw["detached"]
    _check(type(detached) is list and len(detached) <= len(PANELS) and all(p in tuple(PANELS) for p in detached))
    _check(len(detached) == len(set(detached)))
    pending = raw["slow_punctures"]
    _check(type(pending) is dict and all(wheel in CORNERS for wheel in pending))
    return _CarIncident(
        set(detached), {wheel: _number(life, 0, 1) for wheel, life in pending.items()},
        _number(raw["last_coolant_spill"], -10, elapsed),
    )


def _crash(raw, elapsed, size):
    _check(type(raw) is dict and raw.keys() == {f.name for f in fields(Crash)})
    driver = raw["driver"]
    _check(type(driver) is int and 0 <= driver < size)
    _check(raw["kind"] in ("impact", "car", "wall") and raw["end"] in ("front", "rear", "side"))
    _check(raw["side"] in ("left", "centre", "right"))
    _number(raw["elapsed"], 0, elapsed)
    _number(raw["normal_speed"], CRASH_SPEED)
    _number(raw["slide_speed"], 0)
    _number(raw["severity"], 0, 1.35)
    _number(raw["x"], -float("inf"))
    _number(raw["y"], -float("inf"))
    return Crash(**raw)


def _wheel(raw, elapsed):
    _check(type(raw) is list and len(raw) == 2)
    loose, loss = raw
    _check(loose is None or loose in CORNERS)
    if loss is None:
        return loose, None
    _check(loose is None and type(loss) is dict)
    optional = {"redirected", "rise", "awaiting_pickup", "collected"}
    required = {f.name for f in fields(WheelLoss)} - optional
    _check(loss.keys() - optional == required)
    _check(loss["corner"] in CORNERS and type(loss["wet"]) is bool)
    _number(loss["elapsed"], 0, elapsed)
    _number(loss["lift"], 0, 6)
    redirected = loss.get("redirected")
    if redirected is not None:
        _number(redirected, loss["elapsed"], elapsed)
    _number(loss.get("rise", 0), 0, 3.3 if redirected is not None else 0)
    awaiting = loss.get("awaiting_pickup", False)
    _check(type(awaiting) is bool)
    if (collected := loss.get("collected")) is not None:
        _check(not awaiting)
        _number(collected, loss["elapsed"] if redirected is None else redirected, elapsed)
    for key in ("x", "y", "z", "vx", "vy", "heading", "spin"):
        _number(loss[key], -float("inf"))
    return None, WheelLoss(**loss)


def _path(points, *, minimum):
    _check(type(points) is list and minimum <= len(points) <= 130)
    for point in points:
        _check(type(point) is list and len(point) == 3)
        for coordinate in point:
            _number(coordinate, -float("inf"))
    return tuple(tuple(point) for point in points)


def _pickup(raw, elapsed, wheels):
    _check(type(raw) is dict and raw.keys() == {f.name for f in fields(WheelPickup)})
    source = raw["source"]
    _check(type(source) is int and 0 <= source < len(wheels))
    _check(raw["number"] == source + 7 and type(raw["number"]) is int and type(raw["vintage"]) is bool)
    _, wheel = _wheel([None, raw["wheel"]], elapsed)
    _check(wheel is not None and wheel.collected is None and wheel.awaiting_pickup)
    for key in ("x", "y", "z"):
        _number(raw[key], -float("inf"))
    started = _number(raw["started"], max(wheel.elapsed, wheel.redirected or 0), elapsed)
    job = WheelPickup(**{**raw, "wheel": wheel, "path": _path(raw["path"], minimum=2)})
    _check(0 < job.distance < 500)
    if job.recall is not None:
        _number(job.recall, started, elapsed)
    else:
        _, current = wheels[source]
        _check(current is not None and (current.elapsed, current.redirected) == (wheel.elapsed, wheel.redirected))
        if elapsed < job.picked:
            _check(current.awaiting_pickup and current.collected is None)
        else:
            _check(current.collected is not None and abs(current.collected - job.picked) < 1e-6)
    _check(elapsed < job.end)
    return job


def _npc(raw, elapsed):
    from .marshal_medical import MarshalAid

    medical_fields = {"treatment", "medical_started", "medical_recall"}
    _check(type(raw) is dict and raw.keys() | medical_fields == {f.name for f in fields(NpcHit)})
    _check(type(raw["key"]) is str and 0 < len(raw["key"]) < 160)
    _check(type(raw["outfit"]) is int and raw["outfit"] in (0, 1))
    _check(raw["cause"] in ("car", "wheel") and type(raw["exposed"]) is bool)
    _number(raw["elapsed"], 0, elapsed)
    _number(raw["heading"], -float("inf"))
    knock = raw["knock"]
    _check(type(knock) is list and len(knock) == 2)
    for displacement in knock:
        _number(displacement, -1, 1)
    hit = NpcHit(**{**raw, "knock": tuple(knock), "path": _path(raw["path"], minimum=1)})
    _check(type(hit.treatment) is bool)
    if hit.medical_started is not None:
        _check(hit.treatment)
        _number(hit.medical_started, hit.elapsed, elapsed)
    if hit.medical_recall is not None:
        _check(hit.medical_started is not None)
        _number(hit.medical_recall, hit.medical_started, elapsed)
        _check(hit.medical_recall < MarshalAid(hit).lift)
    _check(hit.distance < 500 and elapsed < hit.end)
    return hit


def decode(raw, *, elapsed, cars, hazards):
    """Validate the optional extension before the race save mutates live objects."""
    if raw is None:
        return _Decoded([_CarIncident() for _ in range(cars)], [], [""] * len(hazards))
    _check(type(raw) is dict and raw.keys() - {"wheels", "wheel_pickups", "npc_hits"}
           == {"cars", "crashes", "hazard_details"})
    _check(type(raw["cars"]) is list and len(raw["cars"]) == cars)
    _check(type(raw["crashes"]) is list and len(raw["crashes"]) <= CRASH_LIMIT)
    details = raw["hazard_details"]
    _check(type(details) is list and len(details) == len(hazards))
    for hazard, detail in zip(hazards, details, strict=True):
        allowed = ("", COOLANT) if hazard.kind == "oil" else ("", *PANELS.values())
        _check(detail in allowed)
    crashes = [_crash(event, elapsed, cars) for event in raw["crashes"]]
    _check(all(a.elapsed <= b.elapsed for a, b in pairwise(crashes)))
    wheels = []
    if "wheels" in raw:
        _check(type(raw["wheels"]) is list and len(raw["wheels"]) == cars)
        wheels = [_wheel(row, elapsed) for row in raw["wheels"]]
    entries = raw.get("wheel_pickups", [])
    _check(type(entries) is list and len(entries) <= cars)
    pickups = tuple(_pickup(job, elapsed, wheels) for job in entries)
    _check(len({job.source for job in pickups}) == len(pickups))
    entries = raw.get("npc_hits", [])
    _check(type(entries) is list and len(entries) <= 96)
    hits = tuple(_npc(hit, elapsed) for hit in entries)
    _check(len({hit.key for hit in hits}) == len(hits))
    return _Decoded([_car(car, elapsed) for car in raw["cars"]], crashes, list(details), wheels, pickups, hits)


def install(reliability, decoded):
    for health, state in zip(reliability.cars, decoded.cars, strict=True):
        health.detached = state.detached
        health.slow_punctures = state.slow_punctures
        health.last_coolant_spill = state.last_coolant_spill
    reliability.incidents.crashes[:] = decoded.crashes
    for hazard, detail in zip(reliability.hazards, decoded.details, strict=True):
        hazard.detail = detail
    for i, car in enumerate(reliability.gp.cars):
        car.loose_wheel, car.wheel_loss = decoded.wheels[i] if decoded.wheels else (None, None)
    reliability.gp.wheel_pickups = decoded.wheel_pickups
    reliability.gp.npc_hits = decoded.npc_hits
