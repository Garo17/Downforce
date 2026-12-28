"""GP1 charge and ignition model. All curves are game calibrations.

The catalogue maps already price their extra fuel and crank power in Stint.
The multipliers below describe the change *within* a map. The dyno and the
car use the same full-load curve, including the effects of charge pressure.
"""

from dataclasses import dataclass, replace

MAP_FUEL = (0.89, 1.0, 1.11)
MAP_POWER = (0.92, 1.0, 1.038)
FUEL_STEP = 0.03
SPARK_STEP = 2
KNOCK_LIMIT = 0.30


@dataclass(frozen=True, slots=True)
class Reading:
    rpm: int
    load: float
    boost: float
    afr: float
    advance: float
    target: float
    efficiency: float
    knock: float
    power: float
    fuel: float
    heat: float
    wear: float


def solve(rpm, redline, load, boost, coolant, coarse, mixture, ignition, compression=0):
    """Evaluate one operating point. Timing is degrees before top dead centre.

    Mixture and ignition are the sum of the drawing and the weekend offsets.
    Knock is a severity index. The best torque angle may exceed the safe one.
    """
    rev = min(1.1, max(0.0, rpm / redline))
    gas = min(1.0, max(0.0, load))
    pressure = gas * boost
    hot = max(0.0, coolant - 98.0)
    delta = FUEL_STEP * mixture
    fuel = 1 + delta
    afr = (14.7 - 1.05 * gas - 0.20 * pressure) / (MAP_FUEL[coarse] * fuel)

    # A denser charge burns faster. A lean charge needs more lead. The
    # distributor follows speed and manifold load with a small safety margin.
    base = 12 + 22 * rev + 7 * (1 - gas) - 2.1 * pressure - 0.6 * compression
    margin = 0.7 + 1.5 * rev
    advance = base - margin + ignition * SPARK_STEP
    target = base + (1 - coarse) * 1.6 - 13 * delta
    error = advance - target
    stock_error = -margin - (1 - coarse) * 1.6
    # Supplier timings are the proven reference, including in saved careers.
    # Heat and boost can exhaust all remaining advance margin. Only a change
    # from the approved base map can introduce new knock at that point.
    limit = 3.7 - 0.55 * pressure - 0.45 * compression - 0.12 * hot
    margin_left = max(0.0, limit - 0.7 * (1 - coarse))
    excess = ignition * SPARK_STEP - margin_left - 18 * delta
    knock = min(1.0, gas**2 * max(0.0, excess) / 4.0)

    # Fraction of the charge usefully burnt by the expansion stroke. Rich
    # mixtures run out of oxygen. Very lean mixtures burn slowly. Compare
    # released energy to the calibrated map at this same operating point.
    fill = 1 + (0.39 + 0.47 * (1 - coarse) + 0.12 * gas) * delta - 4.8 * delta**2
    phasing = 1 - 0.00165 * error**2
    reference = 1 - 0.00165 * stock_error**2
    base_efficiency = (0.94 - 0.025 * rev**2) * MAP_POWER[coarse] / MAP_FUEL[coarse]
    efficiency = base_efficiency * fill / fuel * phasing * (1 - 0.09 * knock)
    power = fuel * efficiency / (base_efficiency * reference)
    # Late combustion dumps energy into the exhaust. Early combustion at
    # high pressure loads the piston crowns. Extra fuel cools the charge.
    heat = 1 + gas * (0.002 * (error**2 - stock_error**2) - 1.15 * delta) + 0.24 * knock
    wear = 1 + gas * (0.04 * max(0, ignition) + 0.8 * abs(delta)) + 2.8 * knock**2
    if not mixture and not ignition:
        power = heat = 1.0
    return Reading(round(rpm), gas, boost, afr, advance, target, efficiency, knock, power, fuel, heat, wear)


def settings(w, i):
    """Read either the entered specification or the frozen session's engine."""
    run = w.tyre_run
    pool = run.engines if run else w.engines
    coarse = run.stints[i].mixture if run else 1 if w.phase == "briefing" else w.mixes[i]
    if pool is None:
        return coarse, 0, 0, 0, 0
    tune = pool.current(i).tune
    return coarse, tune.mixture, tune.ignition, *pool.trims[i]


def reading(w, i):
    from .engine_specs import for_number
    from .stint import BOOST_LIMIT

    coarse, fuel, spark, df, ds = settings(w, i)
    run = w.tyre_run
    if run:
        car = run.cars[i]
        rpm, redline = car.rpm, car.REDLINE_RPM
        load = run.pack.drivers[i].gas if rpm > 0 and run.stints[i].fuel else 0
        boost = car.turbo.boost if car.turbo else 0
        coolant = car.thermal.coolant
        compression = car.engine_tune.compression if car.engine_tune else 0
    else:
        engine = for_number(i + 7, w.team_engine, w.era.engines if w.era else ())
        redline = engine.redline
        rpm, load, coolant = 0.90 * redline, 1, 90
        boost = engine.turbo.boost * BOOST_LIMIT[coarse] if engine.turbo else 0
        compression = w.engines.current(i).tune.compression
    point = solve(rpm, redline, load, boost, coolant, coarse, fuel + df, spark + ds, compression)
    # On the dyno and in setup the map describes a fully supplied engine.
    # Live telemetry also reflects the measured shortfall at the rail.
    if run and (feed := run.cars[i].delivery) and feed.starvation:
        supplied = 1 - feed.starvation
        return replace(point, afr=point.afr / supplied if supplied else float("inf"),
                       knock=feed.knock(point.knock, point.load), fuel=point.fuel * supplied,
                       power=point.power * feed.power, heat=point.heat * feed.heat)
    return point


def apply_trim(pool, run, i, kind, value):
    fuel, spark = pool.trims[i]
    pool.trims[i] = (value, spark) if kind == "mixture" else (fuel, value)
    if run:
        car = run.cars[i]
        car.engine_trim = pool.trims[i]
        run.stints[i].apply(car)


def order(w, i, kind, value):
    """Change only the team's weekend settings. A drawing follows its serial."""
    if type(i) is not int or i not in (0, 1) or type(value) is not int:
        return False
    run = w.tyre_run
    if w.phase == "live":
        if i not in run.race.active:
            return False
    elif w.phase == "timed":
        if i not in run.active:
            return False
    elif w.phase not in ("entry", "briefing"):
        return False
    if kind == "map":
        if value not in range(3) or w.phase not in ("entry", "live"):
            return False
        if run:
            w.action_map(i, value)
        else:
            w.mixes[i] = value
        return True
    pool = run.engines if run else w.engines
    if pool is None or kind not in ("mixture", "ignition") or not -2 <= value <= 2:
        return False
    if w.phase == "timed":
        return run.order_driver(kind, i, value)
    apply_trim(pool, run, i, kind, value)
    if w.phase == "live":
        run.pits.fuel_warning[i] = 0
        fuel, spark = pool.trims[i]
        run.post(f"0{7+i}  Fuel {fuel * FUEL_STEP:+.0%}  /  Spark {spark * SPARK_STEP:+}°", "team")
    return True
