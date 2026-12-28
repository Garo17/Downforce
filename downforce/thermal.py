"""Cooling inputs shared by timed sessions and the race director."""

from math import cos, sin

from . import engine_life, lubrication, physiology, psychology
from .cooling import Cooling, check_pair, setup_at
from .engine_pool import WEAR
from .internals import EngineInternals
from .stint import COOLING_LIMIT


class CoolantReadings:
    """Keep the director's indexed temperature API backed by each car's coolant."""

    def __init__(self, cars):
        self.cars = cars

    def __len__(self):
        return len(self.cars)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [car.thermal.coolant for car in self.cars[index]]
        return self.cars[index].thermal.coolant

    def __setitem__(self, index, value):
        self.cars[index].thermal.coolant = float(value)


def fit_cooling(run, pair, oil_setup=None):
    lubrication.check_pair(oil_setup)
    run.oil_setup = oil_setup
    year = run.era.year if run.era else 1967
    check_pair(pair)
    run.cooling_setup = pair
    for i, car in enumerate(run.cars):
        car.thermal = Cooling(setup_at(pair, i), run.climate.ambient)
        car.internals = EngineInternals()
        car.lube = lubrication.Lubrication(lubrication.setup_at(oil_setup, i), year)


def wake_loss(cars, i, running):
    """Fraction of inlet flow lost behind a nearby car on the same level."""
    car = cars[i]
    if car.speed < 8:
        return 0.0
    best = 0.0
    u, v = cos(car.heading), sin(car.heading)
    for j in running:
        if i == j:
            continue
        lead = cars[j]
        dx, dy = lead.x - car.x, lead.y - car.y
        gap = dx * u + dy * v
        if not 2 < gap < 60 or abs(lead.road_height - car.road_height) > 3:
            continue
        offset = abs(dy * u - dx * v) / (1.55 + 0.042 * gap)
        if offset >= 1 or cos(lead.heading - car.heading) < 0.88 or lead.speed < 8:
            continue
        strength = min(1.0, (min(car.speed, lead.speed) - 8) / 25)
        best = max(best, 0.52 * strength * (1 - offset**2) * (1 - gap / 60)**2)
    return best


def sample(run, i, running, pace, *, failures, in_pit=False, parade=False):
    car = run.cars[i]
    rain = run.weather.rain_at(car.x, car.y) if run.weather.enabled else 0.0
    heat = car.thermal
    throttle = 0.36 if parade else car.clutch.throttle
    oil = car.lube
    if heat.protected or oil.protected or oil.save:
        pace = 0
    physiology.sample(run, i, pace, in_pit=in_pit, parade=parade)
    if not parade and car.physio.tick % 5 == 0:
        psychology.sample(run, i, pace, in_pit)
    engine = car.internals
    rack = car.rack
    if i < 2 and hasattr(run, "race") and not in_pit:
        message = rack.message()
        if message:
            urgent = rack.warning in ("Lost assistance", "Rack failure")
            run.post(f"{i+7:02}  {message}", "alert" if urgent else "team")
    elif i >= 2 and rack.powered and rack.tick:
        if rack.servo >= 0.9 or car.hydraulics.pressure < 55:
            rack.select(0)
        elif rack.mode == 0 and car.hydraulics.pressure > 100:
            rack.select(1)
        elif rack.mode == 1 and rack.fatigue > 0.45:
            rack.select(2)
    circuit = car.hydraulics
    if circuit:
        circuit.step(car, 0.1, run.climate.ambient, failures=failures, in_pit=in_pit)
        if i < 2 and hasattr(run, "race") and not in_pit:
            message = circuit.message()
            if message:
                run.post(f"{i+7:02}  {message}", "alert" if circuit.urgent else "team")
        elif i >= 2 and failures and circuit.mode == 0 and circuit.fault:
            circuit.select(1)
    power = car.electrical
    if power:
        power.step(car, 0.1, throttle, run.climate.ambient, failures=failures, in_pit=in_pit)
        if i < 2 and hasattr(run, "race") and not in_pit:
            message = power.message()
            if message:
                serious = power.warning in ("Low voltage", "Overvoltage", "Flat battery")
                run.post(f"{i+7:02}  {message}", "alert" if serious else "team")
        elif i >= 2 and failures:
            if power.voltage > 14.9:
                power.select(2)
            elif power.mode == 0 and (power.wear >= 1 or power.belt >= 1 or power.voltage < 11.5):
                power.select(1)
    if car.delivery and not in_pit and i < 2 and hasattr(run, "race"):
        issue = car.delivery.message()
        if issue:
            run.post(f"{i + 7:02}  {issue}", "team" if car.delivery.running else "alert")
    spark = car.ignition
    if spark and failures:
        prior = spark.warning
        spark.step(car, 0.1, run.stints[i].mixture, throttle, i + 7, in_pit=in_pit)
        if spark.warning and i < 2 and prior != spark.warning and hasattr(run, "race"):
            issue = ("", "Misfire, check F12", "Detonation, retard spark F9", "Pre-ignition, ease off")[spark.warning]
            # An occasional missed stroke is advisory. Auto-pause for the
            # damaging pressure events and leave fault-trial alerts intact.
            run.post(f"{i + 7:02}  {issue}", "team" if spark.warning == 1 else "alert")
        if i >= 2 and spark.warning >= 2 and car.engine_mode > 0:
            engine_life.set_mode(run, i, 0)
    engine.step(
        car, 0.1 * WEAR[car.engine_mode], pace=pace, mixture=run.stints[i].mixture, throttle=throttle,
        in_pit=in_pit, failures=failures,
    )
    if failures and car.rpm >= 0.5 * car.IDLE_RPM and not car.clutch.stalled:
        oil.litres = max(0.0, oil.litres - 0.1 * engine.oil_burn)
        heat.level = max(0.0, heat.level - 0.1 * engine.coolant_loss)
        heat.coolant = min(180.0, heat.coolant + 0.1 * engine.heat)
    oil.step(car, 0.1, pace=pace, throttle=throttle, in_pit=in_pit, failures=failures)
    heat.step(
        car, 0.1, pace=pace, mixture=run.stints[i].mixture,
        throttle=throttle, ambient=run.climate.ambient,
        rain=rain, wake=0.0 if in_pit else wake_loss(run.cars, i, running),
        in_pit=in_pit, failures=failures,
    )
    engine_life.sample(run, i, 0.1, failures, in_pit)
    if car.turbo:
        car.cooling_limit = COOLING_LIMIT if heat.protected or oil.protected else 1.0
    return heat
