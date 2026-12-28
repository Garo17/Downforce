"""1967 race reliability. Ratios and service times are game calibration.

Only the GP director owns these states. The dry practice car, solo car and
duel stay independent. All simulation clocks are in racing seconds.
"""

from dataclasses import dataclass
from math import cos, hypot, sin
from random import Random

from . import engine_life, wheel_loss
from .clutch import HOT
from .contact_data import Strike
from .electrical import JOBS as CHARGING_JOBS
from .engine_pool import WEAR
from .fuel_delivery import JOB as FUEL_PUMP
from .hydraulics import JOBS as HYDRAULIC_JOBS
from .ignition import JOBS as IGNITION_JOBS
from .incidents import (
    COOLANT,
    CORNERS,
    CRASH_SPEED,
    HARD_CRASH_SPEED,
    PANELS,
    Incidents,
    campaign_batch,
    measured_contact,
)
from .internals import CRITICAL
from .internals import PARTS as INTERNAL_PARTS
from .steering import JOBS as STEERING_JOBS
from .stint import WET

REPAIR_TIME = {"Engine": 14, "Clutch": 12, "Brakes": 8, "Front": 10, "Rear": 11}
# Keep the original five fault draws in their seeded order. The extra
# components fail from measured mechanical loads, not a second random draw.
PARTS = tuple(REPAIR_TIME)
REPAIR_TIME.update(Gearbox=16, Driveshaft=9, Differential=14, Radiator=8, Oil=5, Pump=12)
WING_JOBS = ("Front wing", "Rear wing")
REPAIR_TIME.update(zip(WING_JOBS, (12, 20), strict=True))
COMPONENTS = tuple(REPAIR_TIME)
ENGINE_JOBS = (*INTERNAL_PARTS, "Bearings")
SERVICE_PARTS = COMPONENTS + ENGINE_JOBS + IGNITION_JOBS + (FUEL_PUMP,) + CHARGING_JOBS + HYDRAULIC_JOBS + STEERING_JOBS
REPAIR_TIME.update(zip(STEERING_JOBS, (12, 8), strict=True))
REPAIR_TIME.update(zip(HYDRAULIC_JOBS, (4, 9, 12), strict=True))
REPAIR_TIME.update(Battery=5, Alternator=10)
REPAIR_TIME[FUEL_PUMP] = 8
REPAIR_TIME.update(Plugs=6, Electrics=10)
REPAIR_TIME.update(zip(ENGINE_JOBS, (9, 7, 10, 12, 6, 8, 7), strict=True))
# A shared manufacturing defect always points to the same part on both cars.
DEFECTS = {"Batch": "Valves", "Design": "Head gasket", "Part": "Rods"}
MODES = ("normal", "trial", "off")
FLAT_LIMIT = 1.35  # laps on a puncture
COOLANT_SPILL_DAMAGE = 0.50
FAILURE = {
    "Engine": "Engine failure",
    "Pump": "Oil pump failure",
    "Clutch": "Clutch failure",
    "Gearbox": "Gearbox failure",
    "Driveshaft": "Driveshaft failure",
    "Differential": "Differential failure",
    "Brakes": "Brake failure",
    "Front": "Front suspension",
    "Rear": "Rear suspension",
}


def valid_work(work):
    return (
        len(work) == len(set(work)) and all(p in SERVICE_PARTS for p in work)
        and not ("Engine" in work and any(p in ENGINE_JOBS + IGNITION_JOBS for p in work))
        and not (HYDRAULIC_JOBS[0] in work and any(p in work for p in HYDRAULIC_JOBS[1:]))
    )


def repair_time(work):
    return sum(REPAIR_TIME[p] for p in work)


def fitted_wings(wing):
    return tuple(part for part, angle in zip(WING_JOBS, (wing.front, wing.rear), strict=True) if angle)


@dataclass
class Hazard:
    kind: str
    x: float
    y: float
    radius: float
    expires: float
    source: int
    dropped: float
    detail = ""  # Optional incident save data, outside the original hazard schema.


@dataclass
class Fault:
    part: str
    origin: str
    threshold: float
    stress: float = 0.0
    diagnosed: bool = False


class Health:
    """Each corner can lose a tyre. The two suspension assemblies wear independently."""

    def __init__(self):
        self.damage = dict.fromkeys(COMPONENTS, 0.0)
        self.warned = dict.fromkeys(COMPONENTS, 0)
        self.fault = None
        # Part of the legacy engine gauge covered by a diagnosed component.
        # Exclude it from the block penalty and remove only this much on repair.
        self.defect_share = 0.0
        self.puncture = None
        self.flat_distance = 0.0
        self.latent = {}
        self.slow_punctures = {}
        self.detached = set()
        self.last_coolant_spill = -10.0
        self.last_impact = self.last_spill = -10.0
        self.last_shift = 1
        self.pace_factor = 1.0
        self.repairs = []
        self.legacy_wing_laps = ()
        self.cause = {}

    @property
    def leaking(self):
        # A newly critical engine can rupture a seal. The Oil service can
        # reseal it independently while the engine itself remains worn.
        return self.cause.get("Oil") in ("Oil line leak", "Engine seal") or (
            self.damage["Engine"] >= 0.67 and self.warned["Engine"] < 2
        )

    @property
    def worst(self):
        return max(self.damage, key=self.damage.get)

    @property
    def urgent(self):
        return bool(self.puncture or self.detached or max(self.damage.values()) >= 0.61)

    @property
    def suspect(self):
        return self.fault.part if self.fault and self.fault.diagnosed else None

    @property
    def engine_defect(self):
        if self.fault and self.fault.part == "Engine" and self.fault.diagnosed:
            return DEFECTS[self.fault.origin]
        return None

    def apply_wings(self, car):
        # The DF-89's aero model includes the underfloor in the axle loads.
        share = 0.65 if getattr(car.wing, "year", None) == 1989 else 1.0
        car.front_wing_factor = 1 - share * self.damage["Front wing"]
        car.rear_wing_factor = 1 - share * self.damage["Rear wing"]

    def apply(self, car):
        """Healthy parts run at their nominal output. A fault has physical costs."""
        engine, clutch, brakes, front, rear = (max(0.0, self.damage[p] - 0.16) for p in PARTS)
        engine = max(0.0, engine - self.defect_share)
        car.drive_factor = (1 - 0.52 * engine) * (1 - 0.45 * clutch)
        car.brake_factor = 1 - 0.48 * brakes
        car.front_grip = 1 - 0.32 * front
        car.rear_grip = 1 - 0.34 * rear
        self.apply_wings(car)
        if "Front" in self.detached:
            car.front_grip *= 0.91
        if "Rear" in self.detached:
            car.rear_grip *= 0.88
        car.puncture = self.puncture
        # The neural driver's target accounts for longer stops and less cornering grip.
        self.pace_factor = min(
            1 - 0.23 * max(front, rear),
            1 - 0.24 * brakes,
            1 - 0.12 * max(engine, clutch),
            0.67 if self.puncture else 1,
            0.80 if self.detached else 1,
            1 - 0.14 * max(self.damage[p] for p in WING_JOBS),
        )

    def service(self, car, parts, new_tyres, lap, *, ambient=20.0):
        if new_tyres:
            self.puncture = None
            self.flat_distance = 0
            self.slow_punctures.clear()
            car.grime = car.grime._replace(wheels=0.0)
            car.tyre_scrub = None
        if parts and car.clutch:
            car.clutch.service(parts, ambient)
        if parts and car.internals:
            car.internals.service(parts)
        if parts:
            car.rack.service(parts)
        if parts and car.hydraulics:
            car.hydraulics.service(parts)
        if parts and car.electrical:
            car.electrical.service(parts)
        if FUEL_PUMP in parts and car.delivery:
            car.delivery.service()
        if parts and car.ignition:
            car.ignition.service(parts)
        if "Engine" in parts:
            self.defect_share = 0.0
        elif self.engine_defect and self.engine_defect in parts:
            self.damage["Engine"] = max(0.0, self.damage["Engine"] - self.defect_share)
            self.defect_share = 0.0
            self.warned["Engine"] = 0
            if self.cause.get("Engine") == self.fault.origin + " fault":
                self.cause.pop("Engine")
            if self.fault.origin == "Design":
                self.fault.stress = 0.0
            else:
                self.fault = None
        if parts and car.lube:
            car.lube.service(parts)
            if "Engine" in parts and self.cause.get("Oil") == "Engine seal":
                self.cause.pop("Oil")
                car.lube.leak = 0.0
                self.damage["Oil"] = 1 - car.lube.level
        for part in parts:
            if part not in COMPONENTS:
                continue
            self.damage[part] = 0.0
            if part == "Gearbox":
                car.gear_wear = 0.0
            if part == "Brakes" and car.brakes:
                car.brakes.replace(ambient)
            if part == "Radiator" and car.thermal:
                car.thermal.service(ambient)
                self.last_coolant_spill = -10.0
            if part in ("Engine", "Oil"):
                self.last_spill = -10.0
            self.warned[part] = 0
            self.latent.pop(part, None)
            self.detached.discard(part)
            self.cause.pop(part, None)
            if self.fault and self.fault.part == part:
                # A new batch removes a production defect. The same design
                # remains vulnerable, even with fresh parts.
                if self.fault.origin == "Design":
                    self.fault.stress = 0
                else:
                    self.fault = None
        if parts:
            self.repairs.append((lap, parts))
            jobs = [p for p in parts if p in ENGINE_JOBS + IGNITION_JOBS or p in ("Engine", "Pump")]
            if jobs and car.engine_unit:
                car.engine_unit.capture(car, self)
                for job in jobs:
                    car.engine_unit.log(f"Lap {lap} / {job} service")
        self.apply(car)


class Reliability:
    def __init__(self, gp, mode):
        if mode not in MODES:
            raise ValueError("Unknown reliability setting")
        self.gp = gp
        self.mode = mode
        self.cars = [Health() for _ in gp.cars]
        self.hazards = []
        self.log = []
        self.incidents = Incidents()
        if mode == "off":
            return
        # Keep the starting order, weather and each driver's RNG independent.
        rng = Random(gp.seed ^ 0x196706)
        for team in range(3):
            pair = self.cars[2 * team : 2 * team + 2]
            if mode == "trial":
                if team == 0:
                    for c, life in zip(pair, (0.54, 1.47)):
                        c.fault = Fault("Engine", "Batch", life)
                continue
            shared = rng.random()
            if shared < 0.16:
                part = rng.choice(PARTS)
                origin = "Design" if shared < 0.05 else "Batch"
                limit = rng.uniform(1.6, 8.2)
                for car in pair:
                    car.fault = Fault(part, origin, limit * rng.uniform(0.82, 1.23))
            else:
                for car in pair:
                    if rng.random() < 0.20:
                        car.fault = Fault(rng.choice(PARTS), "Part", rng.uniform(1.6, 10.0))
        if mode == "normal":
            batch = campaign_batch(getattr(gp, "world_setup", None) or {}, PARTS)
            for car, defect in zip(self.cars, batch):
                car.fault = Fault(*defect)

    def note(self, i, msg, alert=True):
        self.log.append((self.gp.race.elapsed, i, msg))
        self.gp.post(f"{i + 7:02}  {msg}", "alert" if i < 2 and alert else "pit")

    def drop(self, i, kind, *, detail="", position=None):
        now = self.gp.race.elapsed
        c = self.gp.cars[i]
        if kind == "oil":
            radius, lifetime = (2.3, 22) if detail == COOLANT else (2.0, 35)
        else:
            radius, lifetime = (1.55, 80) if detail else (1.15, 65)
        x, y = (c.x, c.y) if position is None else position
        hazard = Hazard(kind, x, y, radius, now + lifetime, i, now)
        hazard.detail = detail
        self.hazards.append(hazard)
        self.hazards[:] = self.hazards[-32:]

    def road(self, running):
        """Apply local hazards before advancing the field. Debris is consumed once."""
        now = self.gp.race.elapsed
        if self.hazards:
            self.hazards[:] = [h for h in self.hazards if h.expires > now]
        for i in running:
            car = self.gp.cars[i]
            car.surface_factor = 1.0
            picked_up = None
            for h in self.hazards:
                if h.source == i and now - h.dropped < 1:
                    continue
                dx, dy = h.x - car.x, h.y - car.y
                if dx * dx + dy * dy > h.radius * h.radius:
                    continue
                if h.kind == "oil":
                    grip = 0.83 if h.detail == COOLANT else 0.70
                    car.surface_factor = min(car.surface_factor, grip)
                elif picked_up is None and not self.cars[i].puncture and abs(car.speed) > 4:
                    offset = dy * cos(car.heading) - dx * sin(car.heading)
                    side = "left" if offset < 0 else "right"
                    car.record_strike(Strike("debris", abs(car.speed), 0.0, "front", side))
                    if car.thermal:
                        car.thermal.blockage = min(1.0, car.thermal.blockage + 0.19)
                        self.cars[i].cause["Radiator"] = "Debris in inlet"
                    wheel = "F" + side[0].upper()
                    if h.detail and abs(car.speed) < 23:
                        self._slow_cut(i, wheel, 0.11)
                    else:
                        self.flat(i, wheel)
                    picked_up = h
            if picked_up is not None:
                self.hazards.remove(picked_up)

    def flat(self, i, wheel):
        state = self.cars[i]
        if not state.puncture:
            # Standalone contact simulations have cars but no fitted stint.
            if hasattr(self.gp, "stints"):
                self.gp.stints[i].rubber.risk[CORNERS.index(wheel)] = 1.0
                self.gp.stints[i].pressure.flat(wheel)
                self.gp.stints[i].apply_tread(self.gp.cars[i])
            state.puncture = wheel
            state.slow_punctures.pop(wheel, None)
            state.flat_distance = 0.0
            state.apply(self.gp.cars[i])
            self.note(i, f"{wheel} puncture, box now")

    def _slow_cut(self, i, wheel, life):
        pending = self.cars[i].slow_punctures
        if self.cars[i].puncture != wheel:
            pending[wheel] = min(pending.get(wheel, life), life)

    def _shed_panel(self, i, hit, part):
        state = self.cars[i]
        if part in state.detached:
            return
        state.detached.add(part)
        state.damage[part] = max(0.60, state.damage[part])
        car = self.gp.cars[i]
        along = 1.75 if part == "Front" else -1.45
        across = (0.8 if hit.side == "right" else -0.8) if hit.side != "centre" else 0.0
        u, v = cos(car.heading), sin(car.heading)
        position = car.x + along * u - across * v, car.y + along * v + across * u
        panel = PANELS[part]
        self.drop(i, "debris", detail=panel, position=position)
        self.note(i, f"Lost {panel} on track")

    def _spill(self, i, detail=""):
        state = self.cars[i]
        now = self.gp.race.elapsed
        stamp = "last_coolant_spill" if detail == COOLANT else "last_spill"
        last = getattr(state, stamp)
        if now - last >= 4:
            if last < 0:
                name = "Coolant" if detail == COOLANT else "Oil"
                self.note(i, f"{name} leak on track")
            setattr(state, stamp, now)
            position = None
            if detail == COOLANT:
                car = self.gp.cars[i]
                position = car.x + 0.6 * cos(car.heading), car.y + 0.6 * sin(car.heading)
            self.drop(i, "oil", detail=detail, position=position)

    def loose_on_release(self, i):
        gp = self.gp
        car = gp.cars[i]
        if car.loose_wheel is None or car.speed < wheel_loss.ROLLOUT_SPEED:
            return False
        loss = wheel_loss.release(
            car, car.loose_wheel, gp.race.elapsed, wet=gp.stints[i].compound == WET,
        )
        if loss is None:
            return False
        reason = "Loose wheel"
        self.note(i, f"{loss.corner} wheel came off after the stop, out")
        engine_life.capture(gp, i, reason)
        car.secure_after_crash()
        gp.reasons[i] = reason
        gp.race.retire(i)
        return True

    def impact(self, i, hit):
        """The normal load crushes the car. Tangential load cuts the nearby tyre."""
        state = self.cars[i]
        car = self.gp.cars[i]
        now = self.gp.race.elapsed
        if hit.speed < 2.2 or (now - state.last_impact < 0.4 and hit.speed < 10):
            return
        state.last_impact = now
        severity = min(1.35, ((hit.speed - 1.5) / 18) ** 1.35)
        slide = getattr(hit, "slide", 0.0)
        self.incidents.impact(i, now, car, hit, severity)
        front = hit.end == "front"
        if hit.end == "side":
            # A side swipe bends both axles on that side and stresses the transmission.
            losses = {"Front": 0.60, "Rear": 0.69, "Clutch": 0.32}
        elif front:
            losses = {"Front": 1.0, "Brakes": 0.51}
        else:
            losses = {"Rear": 0.95, "Engine": 0.80, "Clutch": 0.42}
        main = max(losses, key=losses.get)
        # The tub transmits the blow through its suspension pick-ups.
        # Direct hits on exposed ancillaries still use the original closing speed.
        transfer = car.impact_transfer
        flex = car.flex
        if flex:
            transfer *= min(1.35, flex.shell.stiffness() / flex.stiffness)
            flex.strike(hit.end, severity)
        for part, multiplier in losses.items():
            if part in ("Front", "Rear"):
                multiplier *= transfer
            state.damage[part] = min(1, state.damage[part] + severity * multiplier)
            state.cause[part] = f"{hit.side.title()} {hit.end} impact"
        if self.mode != "off":
            for part in fitted_wings(car.wing):
                end = "front" if part == "Front wing" else "rear"
                if hit.end not in (end, "side"):
                    continue
                multiplier = 1.25 if hit.end == end else 0.42
                state.damage[part] = min(1.0, state.damage[part] + severity * multiplier)
                state.cause[part] = f"{hit.side.title()} {hit.end} impact"
        if self.mode != "off" and hit.end in ("front", "side") and hit.side != "centre":
            car.rack.strike(hit.side, severity * (1.0 if front else 0.45))
        lines = car.hydraulics
        if lines and self.mode != "off" and hit.speed >= 8:
            lines.strike(hit.end, severity)
        power = car.electrical
        if power and hit.speed >= 8:
            # A rear impact can throw the belt. Side damage pinches the loom.
            if hit.end == "rear":
                power.belt = min(1.0, power.belt + 1.35 * severity)
            elif hit.end == "side":
                power.wiring = min(1.0, power.wiring + 1.15 * severity)
        oil = car.lube
        if oil and hit.end in ("side", "rear") and hit.speed >= 8:
            oil.leak = min(1.0, oil.leak + severity * (0.55 if hit.end == "side" else 0.85))
            state.damage["Oil"] = max(oil.leak, 1 - oil.level)
            state.cause["Oil"] = "Oil line leak"
            if hit.end == "rear":
                oil.pump_wear = min(1.0, oil.pump_wear + 0.46 * severity)
                state.damage["Pump"] = oil.pump_wear
                state.cause["Pump"] = "Rear impact"
            self._spill(i)
        heat = car.thermal
        if heat and front and hit.speed >= 5:
            heat.damage = min(1.0, heat.damage + severity * 0.83)
            state.damage["Radiator"] = max(heat.damage, state.damage["Radiator"])
            state.cause["Radiator"] = "Coolant leak" if heat.damage > 0.35 else "Bent fins"
        if hit.speed >= 5:
            # Latent cracks progress over subsequent loaded laps, unless repaired.
            state.latent[main] = max(state.latent.get(main, 0), 0.18 * severity * transfer)
        if hit.speed >= 15:
            self._shed_panel(i, hit, main)
        elif hit.speed >= 8:
            self.drop(i, "debris")
            self.note(i, "Shed debris on track", False)
        stints = getattr(self.gp, "stints", ())
        loss = wheel_loss.crash(car, hit, now, wet=bool(stints and stints[i].compound == WET))
        if loss:
            self.note(i, f"Lost {loss.corner} wheel in crash")
        elif hit.side != "centre":
            wheel = ("F" if front or hit.end == "side" else "R") + hit.side[0].upper()
            tyre_load = hypot(hit.speed, 0.24 * slide)
            limit = 8.5 if hit.end == "side" else 12.5
            if tyre_load >= limit:
                self.flat(i, wheel)
            elif tyre_load >= 0.58 * limit:
                self._slow_cut(i, wheel, 0.36 * (1 - tyre_load / limit) + 0.065)
        state.apply(car)

    def _wear(self, i):
        gp = self.gp
        c = gp.cars[i]
        s = self.cars[i]
        distance = hypot(c.vx, c.vy) * 0.1 / gp.track.length
        pace = gp.running_pace(i)
        # Durability reduces wear and the rate a latent fault is stressed.
        # Impact severity and distance driven on a flat stay unchanged.
        load = (0.64, 1.0, 1.44)[pace] * c.wear_factor
        revs = max(0, (c.rpm - 9000) / 1500)
        heat = max(0, (gp.temperature[i] - 96) / 12, (c.thermal.oil - 115) / 18)
        # Loose rubber and grass collect in the inlet, even without a strike.
        core = c.thermal
        off_track = gp.track.surface_at(c.x, c.y) != 1
        if off_track:
            core.blockage = min(1.0, core.blockage + distance * (0.33 + max(c.pickup)))
        s.damage["Radiator"] = max(core.damage, core.blockage, 1 - core.level)
        if core.blockage > core.damage and core.blockage >= 0.1:
            s.cause["Radiator"] = "Blocked inlet"
        braking = gp.pack.drivers[i].brake
        bumps = gp.track.bump_at(c.x, c.y)
        rough = 1 + 6 * bumps + (0.7 if off_track else 0)
        shifted = s.last_shift != c.gear
        s.last_shift = c.gear
        work = distance * load
        d = s.damage
        oil = c.lube
        d["Oil"] = max(oil.leak, 1 - oil.level)
        d["Pump"] = oil.pump_wear
        if oil.leak and "Oil" not in s.cause:
            s.cause["Oil"] = "Oil line leak"
        fatigue = c.turbo.fatigue if c.turbo else 1.0
        boost = c.turbo.stress if c.turbo else 0.0
        engine_work = work * WEAR[c.engine_mode] * c.supplier_wear
        d["Engine"] += engine_work * (
            0.0065 + 0.015 * heat**2 + 0.013 * revs**2 + 0.04 * oil.bearing_wear**2
        ) * fatigue
        d["Clutch"] += (work * (0.003 + 0.009 * c.slip) + 0.00025 * shifted * load) * fatigue
        # Plate friction is integrated at 120 Hz. The existing service-life
        # model adds distance, impact, boost and supplier fatigue at 10 Hz.
        assembly = c.clutch
        d["Clutch"] = max(d["Clutch"], assembly.wear)
        if c.flex:
            # Large end displacement works the suspension mounts.
            strain = min(1.0, abs(c.flex.twist)) + c.flex.distress
            d["Front"] += work * rough * strain * 0.016
            d["Rear"] += work * rough * strain * 0.012
        if c.build_stress:
            gears, joints, discs = c.build_stress
            c.gear_wear = min(1.0, c.gear_wear + work * gears * 0.045)
            d["Front"] += work * rough * joints * 0.025
            d["Rear"] += work * rough * joints * 0.025
            d["Brakes"] += work * discs * (0.012 + 0.08 * braking)
        d["Gearbox"] = max(c.gear_wear, 0.66 if assembly.lost else 0.0)
        d["Driveshaft"] = assembly.shaft
        d["Differential"] = assembly.differential
        if i >= 2 and (assembly.lost or assembly.temperature > HOT or s.urgent):
            assembly.mode = 0
        if boost:
            # Cylinder pressure amplifies thermal fatigue. Torque loads the
            # clutch most heavily as it takes up drive again after a shift.
            d["Engine"] += engine_work * 0.010 * boost * (1 + 0.35 * boost + 0.5 * heat)
            d["Clutch"] += boost * (work * 0.0015 + 0.00010 * shifted * load)
        # Line and caliper fatigue coexist with physical pad/disc damage.
        d["Brakes"] = max(c.brakes.damage, d["Brakes"] + work * (0.001 + 0.008 * braking))
        d["Front"] += work * rough * (0.002 + 0.003 * abs(c._lat_g))
        d["Rear"] += work * rough * (0.002 + 0.004 * abs(c._long_g))
        if s.puncture:
            s.flat_distance += distance
        elif distance and s.slow_punctures:
            casing_load = distance * (0.86 + 0.12 * abs(c._lat_g) + 0.16 * rough)
            for wheel, remaining in s.slow_punctures.items():
                s.slow_punctures[wheel] = max(0.0, remaining - casing_load)
            failed = min(s.slow_punctures, key=s.slow_punctures.get)
            if s.slow_punctures[failed] == 0:
                self.flat(i, failed)
        for part, rate in s.latent.items():
            d[part] += work * rate
        f = s.fault
        if f:
            effort = work
            if f.part == "Engine":
                effort = engine_work * (1 + 0.48 * heat + 0.35 * revs + 0.28 * boost) * fatigue
            elif f.part == "Clutch":
                effort *= (1 + 0.18 * boost) * fatigue
            elif f.part == "Brakes":
                effort *= 0.85 + braking
            elif f.part in ("Front", "Rear"):
                effort *= rough
            newly_loaded = f.stress < f.threshold or not f.diagnosed
            f.stress += effort
            if f.stress >= f.threshold:
                if newly_loaded:
                    if f.part == "Engine":
                        component = DEFECTS[f.origin]
                        c.internals.damage(component, 0.34, f.origin + " fault")
                        s.defect_share += max(0.0, 0.34 - d["Engine"])
                        s.warned["Engine"] = max(1, s.warned["Engine"])
                        if c.engine_unit:
                            c.engine_unit.log(f"{component} / {f.origin} fault")
                        self.note(i, f"{component} defect, inspect F8")
                    d[f.part] = max(0.34, d[f.part])
                    s.cause[f.part] = f.origin + " fault"
                    f.diagnosed = True
                    self._warn_teammate(i, f)
                if f.part == "Engine":
                    component = DEFECTS[f.origin]
                    before = c.internals.wear[component]
                    c.internals.damage(component, effort * 0.28, f.origin + " fault")
                    if before < CRITICAL <= c.internals.wear[component] < 1.0:
                        self.note(i, f"{component} critical, box now")
                else:
                    d[f.part] += effort * 0.28
        assembly.wear = min(1.0, d["Clutch"])

    def _warn_teammate(self, i, fault):
        j = i ^ 1
        if fault.origin == "Part" or j >= len(self.cars):
            return
        other = self.cars[j].fault
        if not other or other.diagnosed or (other.part, other.origin) != (fault.part, fault.origin):
            return
        other.diagnosed = True
        part = DEFECTS[fault.origin] if fault.part == "Engine" else fault.part
        self.note(j, f"Check {part.lower()}, shared {fault.origin.lower()}")

    def check(self, i):
        s = self.cars[i]
        car = self.gp.cars[i]
        oil = car.lube
        if car.thermal and car.thermal.damage >= COOLANT_SPILL_DAMAGE and car.thermal.level > 0.02:
            self._spill(i, COOLANT)
        if car.flex:
            flex = car.flex
            if self.mode != "off" and flex.remaining < 200:
                return "Chassis failure"
            level = 2 if flex.remaining < 400 else int(flex.state.peak > 0.65 or flex.remaining < 600)
            if level > flex.state.warning:
                flex.state.warning = level
                msg = "Tub critical, ease off" if level == 2 else "Chassis flex, ease off"
                self.note(i, msg, level == 2)
        if car.internals and car.internals.failure:
            s.damage["Engine"] = 1.0
            s.cause["Engine"] = car.internals.failure
            return car.internals.failure
        # A crushed front suspension also snaps the steering linkage. Keep
        # the primary impact on the recovery sheet and retain both failures.
        if s.damage["Front"] >= 1:
            s.damage["Front"] = 1.0
            return FAILURE["Front"]
        if car.rack.failure:
            return car.rack.failure
        if car.hydraulics and car.hydraulics.failure:
            return car.hydraulics.failure
        if car.electrical and car.electrical.failure:
            return car.electrical.failure
        if car.delivery and car.delivery.failure:
            return car.delivery.failure
        if car.ignition and car.ignition.failure:
            return car.ignition.failure
        if oil and oil.failure:
            part = "Pump" if oil.failure == "Oil pump failure" else "Engine"
            s.damage[part] = 1.0
            s.cause[part] = oil.failure
            return oil.failure
        if car.thermal and car.thermal.failure:
            part = "Radiator" if car.thermal.failure == "Coolant loss" else "Engine"
            s.damage[part] = 1.0
            return car.thermal.failure
        if car.clutch.failure:
            s.damage[car.clutch.failure.removesuffix(" failure")] = 1.0
            return car.clutch.failure
        if car.gear_wear >= 1:
            s.damage["Gearbox"] = 1.0
            return "Gearbox failure"
        if car.clutch.lost:
            lost = f"Gear {car.clutch.lost} lost"
            if s.cause.get("Gearbox") != lost:
                s.cause["Gearbox"] = lost
                self.note(i, f"{lost}, skipping ratio")
        if oil and s.damage["Engine"] >= 0.67 and s.warned["Engine"] < 2 and not oil.leak:
            oil.leak = 0.42
            s.cause["Oil"] = "Engine seal"
            s.damage["Oil"] = max(oil.leak, 1 - oil.level)
        for part, value in s.damage.items():
            # Fluid loss stops the engine through heat or pressure starvation.
            if value >= 1 and part in FAILURE:
                s.damage[part] = 1.0
                return FAILURE[part]
            critical = 0.67 if part == "Engine" else 0.65
            level = 2 if value >= critical else 1 if value >= 0.30 else 0
            if level > s.warned[part]:
                s.warned[part] = level
                if part == "Oil":
                    # The pressure gauge and spill report carry the actionable warning.
                    continue
                if part == "Gearbox" and car.clutch.lost:
                    continue
                elif part in WING_JOBS:
                    condition = "missing, box now" if value >= 1 else "damaged, check pit plan"
                    self.note(i, f"{part} {condition}")
                elif level == 2:
                    self.note(i, part + " critical, box now")
                elif part == "Radiator":
                    self.note(i, s.cause.get(part, "Radiator damage") + ", check cooling")
                elif part in s.latent:
                    self.note(i, part + " crack spreading")
                elif part == s.suspect:
                    self.note(i, part + " fault, inspect")
                else:
                    self.note(i, part + " wear, inspect")
        if s.flat_distance > FLAT_LIMIT:
            return "Tyre failure"
        if s.leaking:
            self._spill(i)
        return ""

    def advance(self, running, *, old=None):
        """Impacts are immediate. Slower temperature and fatigue integration is 10 Hz."""
        gp = self.gp
        sample = gp.steps % 12 == 0
        candidates = tuple(i for i in running if i in gp.race.active)
        if getattr(getattr(gp, "pits", None), "route", None):
            candidates += tuple(
                i for i in gp.race.active if i not in candidates and gp.pits.visits[i]
                and gp.pits.visits[i].phase in ("in", "out", "merge")
            )
        struck = set()
        for hit in wheel_loss.collide(gp.track, gp.cars, candidates, gp.race.elapsed, old=old):
            i, corner, speed = hit.driver, hit.corner, hit.speed
            struck.add(i)
            state = self.cars[i]
            part = "Front" if corner[0] == "F" else "Rear"
            state.damage[part] = min(1, state.damage[part] + min(0.68, 0.015 * speed))
            state.cause[part] = "Hit a loose wheel"
            state.apply(gp.cars[i])
            self.note(i, "Hit a loose wheel", speed >= 12)
            if hit.puncture:
                self.flat(i, hit.puncture)
        for i in running:
            if i not in gp.race.active:
                continue
            car = gp.cars[i]
            if car.impact:
                self.impact(i, measured_contact(car, car.impact))
            if self.loose_on_release(i):
                continue
            # Tread failures use the same slow lap and recovery rules as debris damage.
            risk = gp.stints[i].rubber.risk
            if not self.cars[i].puncture and 1.0 in risk:
                self.flat(i, CORNERS[risk.index(1.0)])
            if sample:
                self._wear(i)
            if car.brakes.failed:
                self.cars[i].damage["Brakes"] = 1.0
            if sample or i in struck or car.impact or car.brakes.failed or car.gear_wear >= 1 or car.clutch.failure:
                reason = self.check(i)
                self.cars[i].apply(car)
                if car.engine_unit and not reason:
                    health = self.cars[i]
                    car.engine_unit.block = max(0.0, health.damage["Engine"] - health.defect_share)
                closing = car.impact.speed if car.impact else 0.0
                if closing >= HARD_CRASH_SPEED:
                    reason = reason or "Accident"
                if reason:
                    engine_life.capture(gp, i, reason)
                    if closing >= CRASH_SPEED:
                        car.secure_after_crash()
                    gp.reasons[i] = reason
                    self.log.append((gp.race.elapsed, i, reason))
                    gp.race.retire(i)
