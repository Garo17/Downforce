"""Attach a copy of weekend stock to each session. Keep classified readings intact."""

from .engine_pool import MODES, WEAR, EnginePool
from .ignition import Ignition, cylinders
from .internals import FAILURES, WARN

ENGINE_FAILURES = (*FAILURES.values(), "Engine failure", "Engine seizure", "Oil pump failure",
                   "Coolant loss", "Overheating", "Oil failure")


def install(run, stock, stage, *, delegate=False):
    # Solo tests and the stand-alone physics harness can use an unnumbered motor.
    run.engines = None
    if stock is None:
        for i, car in enumerate(run.cars):
            car.ignition = Ignition(cylinders(car, i))
        return
    run.engines = pool = stock.copy()
    pool.begin(stage, delegate=delegate)
    for i, car in enumerate(run.cars):
        pool.install(i, car, run.health[i] if hasattr(run, "health") else None)


def set_mode(run, i, mode):
    if type(mode) is not int or not 0 <= mode < len(MODES):
        raise ValueError("Unknown engine mode.")
    car = run.cars[i]
    if car.engine_mode != mode:
        car.engine_mode = mode
        if run.engines:
            run.engines.modes[i] = mode
            unit = run.engines.current(i)
            unit.log(f"{unit.km:.1f} km  /  {MODES[mode]} mode")
        if i < 2 and hasattr(run, "race"):
            run.post(f"0{i + 7}  {MODES[mode]} engine map", "team")


def sample(run, i, dt, failures, in_pit):
    car = run.cars[i]
    unit = car.engine_unit
    if unit is None:
        return
    unit.tick(car, dt)
    if car.rpm < 0.5 * car.IDLE_RPM or (car.clutch and car.clutch.stalled):
        return
    if not hasattr(run, "health") and failures and not in_pit:
        # Timed sessions have no race damage director. Use the same basic
        # distance and load scale for the engine block, independent of tyres.
        laps = dt * abs(car.speed) / run.track.length
        load = (0.64, 1, 1.44)[run._run_pace(i)] * car.wear_factor * car.supplier_wear
        hot = max(0, (car.thermal.coolant - 96) / 12, (car.thermal.oil - 115) / 18)
        rate = 0.0065 + 0.015 * hot**2 + 0.04 * car.lube.bearing_wear**2
        unit.block = min(1.0, unit.block + laps * rate * load * WEAR[car.engine_mode])
        car.drive_factor = 1 - 0.52 * max(0.0, unit.block - 0.16)
    if i >= 2 and car.engine_mode != 0 and (
        unit.severity >= WARN or car.thermal.warning or car.lube.warning
    ):
        set_mode(run, i, 0)


def capture(run, i, reason=""):
    car = run.cars[i]
    if car.engine_unit:
        health = run.health[i] if hasattr(run, "health") else None
        car.engine_unit.capture(car, health, reason if reason in ENGINE_FAILURES else "")


def race_stock(gp):
    # A save must not mutate the logbook. Read any unsampled wear on a copy.
    stock = gp.engines.copy()
    for i, car in enumerate(gp.cars):
        stock.current(i).capture(car, gp.health[i])
    return stock.to_dict()


def read_stock(gp, data, rows):
    """Validate duplicate telemetry before touching any of the six running cars."""
    if "engine_pool" not in data:
        if not gp.engines:
            return None
        if any(unit.revision for row in gp.engines.units for unit in row):
            raise ValueError("Missing engine specifications.")
        # A pre-inventory race is on its original engine. The old telemetry
        # remains authoritative. Don't apply wear or reset the race clock.
        pool = EnginePool()
        for i, row in enumerate(rows["cars"]):
            unit = pool.current(i)
            unit.internals = row["internals"]
            unit.bearings = row["lube"].bearing_wear
            unit.pump = row["lube"].pump_wear
            health = rows["health"][i]
            unit.block = max(0.0, health["damage"]["Engine"] - health["defect_share"])
        return pool
    pool = EnginePool.from_dict(data["engine_pool"])
    if gp.engines:
        for before, after in zip(gp.engines.units, pool.units):
            if any((a.revision, a.tune) != (b.revision, b.tune) for a, b in zip(before, after)):
                raise ValueError("Engine specification differs from the entered car.")
    for i, row in enumerate(rows["cars"]):
        unit = pool.current(i)
        if unit.ignition and unit.ignition.count != cylinders(gp.cars[i], i):
            raise ValueError("Wrong cylinder count for this engine.")
        health = rows["health"][i]
        if (unit.internals.to_dict() != row["internals"].to_dict()
                or unit.bearings != row["lube"].bearing_wear or unit.pump != row["lube"].pump_wear
                or (health["damage"]["Engine"] < 1 and
                    unit.block != max(0.0, health["damage"]["Engine"] - health["defect_share"]))):
            raise ValueError("Engine inventory does not match the car.")
    return pool


def bind_restored(gp, pool):
    gp.engines = pool
    if pool:
        for i, car in enumerate(gp.cars):
            # Do not rerun preparation or overwrite lube pressure / health.
            car.engine_unit = pool.current(i)
            car.engine_unit.apply_spec(car)
            if car.engine_unit.ignition is None:
                car.engine_unit.ignition = Ignition(cylinders(car, i))
            car.ignition = car.engine_unit.ignition
            car.engine_trim = pool.trims[i]
            gp.stints[i].calibrate(car)
            car.internals = car.engine_unit.internals
            car.engine_mode = pool.modes[i]
