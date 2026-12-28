"""GP tyre and fuel model. Distances are expressed in circuit lengths.

The tank and tyre scales belong to the exhibition rules, including on custom
circuits. The grip, fuel density and temperature curves are game calibration.
"""

from dataclasses import dataclass
from math import degrees, hypot, sqrt

from .combustion import MAP_FUEL, MAP_POWER
from .contact_data import footprints
from .neural import DT
from .pressure import PRESETS, Pressure, wear_factor
from .rubber import Rubber
from .tread import Tread, scrub

TYRES = ("Hard", "Soft", "Supersoft", "Wet")
WET = 3
LIFE = (25, 20, 10, 22)
MIX = ("Lean", "Standard", "Rich")
PRESSURE = PRESETS
CAPACITY = 30
KG_PER_UNIT = 1.8
BOOST_LIMIT = (0.65, 1.0, 1.0)  # lean, standard, rich
COOLING_LIMIT = 0.55
FUEL_PER_BAR = 0.25
CYCLE_DRY = (65, 45)  # mean casing temperatures in C for heating and cooling
CYCLE_WET = (50, 35)


def cycle_loss(cycles):
    """Peak grip lost to hardening after full hot-to-cold cycles."""
    return min(0.045, 0.0025 * cycles)


def scrubbed(cycles, age):
    return cycles == 1 and age <= 3.5


@dataclass(frozen=True, slots=True)
class FuelAllowance:
    """One tank for the race. The lap count scales burn, not the legal capacity."""

    litres: int | None
    scale: float

    def volume(self, fuel):
        return fuel * (self.litres or 100) / CAPACITY

    def label(self, fuel):
        return f"{self.volume(fuel):.1f} L" if self.litres else f"{self.volume(fuel):.0f}%"


def race_fuel(era, laps, turbo):
    """Map the game's 30 tank divisions to an era-specific race allocation."""
    if era is None or era.rules.refuelling:
        return None
    litres = era.rules.tank(turbo)
    # The engine's nominal full-race consumption falls as the rules tighten.
    # Game calibration before throttle, boost, pace and mixture. Unrestricted
    # atmospheric cars carry a 20% reserve, displayed as tank percentage.
    nominal = {220: 175, 195: 167, 150: 137, None: 80}[litres]
    return FuelAllowance(litres, CAPACITY * nominal / ((litres or 100) * laps))


def _planned_duty(mixture, turbo):
    # On a mixed lap, acceleration zones and gear changes leave roughly
    # 12% of full-load boost averaged over distance. The live estimate
    # replaces this starting point with measured demand.
    return 1 + FUEL_PER_BAR * 0.12 * turbo.boost * BOOST_LIMIT[mixture]


def burn_rate(pace, mixture, turbo=None):
    """Nominal tank units per lap before measured engine demand."""
    rate = (0.90, 1.0, 1.065)[pace] * MAP_FUEL[mixture]
    return rate * _planned_duty(mixture, turbo) if turbo else rate


def tyre_wear_factor(compound, water):
    """Baseline abrasion for the planner and car, before heat and sliding."""
    if compound == WET:
        # A soft tread needs water to cool and lubricate the blocks.
        return 1 + 2.2 * max(0, 1 - water / 0.45) ** 2
    return 1 - 0.2 * water


def alignment_scrub(alignment):
    """Extra dry abrasion as a fraction of the baseline for one set of four."""
    if not alignment:
        return 0.0
    # Camber concentrates wear on a shoulder. Toe drags the patch sideways
    # even on a straight. Use road-relative camber, so caster contributes
    # through steering lock and never as a fixed straight-line penalty.
    return sum(min(0.75, scrub(degrees(a.camber), degrees(a.toe))) for a in alignment) / 4


class Stint:
    """A single car's fuel and fitted set. The race director owns pit timing."""

    def __init__(self, compound, fuel, setup=1, mixture=1, *, allowance=None, tyre_supplier=None):
        self.fuel = 0.0
        self.mixture = mixture
        self._pace = 1
        self._duty = 1.0
        self._abrasion = 1.0
        self.roughness = (1.0,) * 4
        self.film = (0.0,) * 4
        self._ticks = 0
        self.water = self._speed = 0.0
        self.allowance = None
        self.tyre_supplier = tyre_supplier
        self.service(compound, fuel, setup)
        self.allowance = allowance
        self.fuel_scale = allowance.scale if allowance else 1.0
        self.spec_fuel = 1.0

    def service(self, compound, fuel, setup):
        """Fill to a target. Keeping the old set also keeps its pressure and heat."""
        if not self.allowance:
            self.fuel = max(self.fuel, min(CAPACITY, fuel))
        if compound is not None:
            self.pressure = Pressure(setup)
            self.compound = compound
            self.setup = setup
            self.set_id = None
            self.cycles = 0
            self.heated = False
            self.age = self.km = 0.0
            self.tread = Tread.uniform(58.0, 0.0)
            self.rubber = Rubber()
            self._stress = wear_factor(setup)
            self.set_water(self.water, self._speed, self.film)

    @property
    def temp(self):
        return self.tread.mean_temp

    @temp.setter
    def temp(self, value):
        self.tread.temps[:] = [float(value)] * 12

    @property
    def wear(self):
        return self.tread.mean_wear

    @wear.setter
    def wear(self, value):
        self.tread.wear[:] = [float(value)] * 12

    def sample_water(self, weather, car, speed):
        film = tuple(weather.water_at(x, y) for x, y in footprints(car))
        self.set_water(sum(film) * 0.25, speed, film)

    def set_water(self, water, speed, film=None):
        """Sample the local film, 0 dry to 1 flooded, and speed in m/s."""
        self.water = max(0.0, min(1.0, water))
        self._speed = speed
        self._wear_factor = tyre_wear_factor(self.compound, self.water)
        # Water pressure rises with speed squared. Worn grooves evacuate
        # less water. The speed thresholds are GP1 gameplay calibration.
        threshold = 43 - 12 * self.wear if self.compound == WET else 26 - 2 * self.wear
        threshold *= 1 + 0.01 * sum(self.pressure.shape)
        supply = self.tyre_supplier
        if supply is not None:
            if self.compound == WET:
                self._wear_factor *= supply.wet_wear
                threshold *= supply.evacuation
            else:
                self._wear_factor *= supply.dry_wear
        self.film = film if film is not None else (self.water,) * 4
        speed_factor = (speed / threshold) ** 2
        self.aquaplaning = max(self.film) * speed_factor >= 1.0
        self.lift = tuple(min(0.16, 0.18 * max(0, w * speed_factor - 0.75)) for w in self.film)
        self._lift_loss = sum(self.lift) * .25

    @property
    def burn(self):
        return burn_rate(self._pace, self.mixture) * self._duty * self.fuel_scale * self.spec_fuel

    @property
    def life(self):
        """Laps until the hardest-working strip reaches the wear limit."""
        peak, mean = self.tread.peak, self.wear
        concentration = peak / mean if mean else 1.0
        return (1 - peak) * LIFE[self.compound] / (concentration * self._wear_rate(self._stress))

    @property
    def heat_delta(self):
        return (-5.0, 0.0, 7.0)[self.mixture]

    def _wear_rate(self, stress):
        return (0.84, 1.0, 1.19)[self._pace] * stress * self._wear_factor

    def sample_cycle(self):
        """Arm on a hot casing, then count only after a proper cooldown."""
        hot, cold = CYCLE_WET if self.compound == WET else CYCLE_DRY
        mean = sum(self.pressure.carcass) * 0.25
        if mean >= hot:
            self.heated = True
        elif self.heated and mean <= cold:
            self.cycles += 1
            self.heated = False

    def _grips(self):
        base = (0.987, 1.02, 1.046, 0.909)[self.compound]
        if self.compound == WET:
            losses = self.tread.penalties(57, 80)
            water_loss = 0.068
        else:
            losses = self.tread.penalties(82, 98)
            water_loss = 0.45
        supply = self.tyre_supplier
        if supply is not None:
            base += supply.wet_grip if self.compound == WET else supply.dry_grip
        if self.cycles:
            base -= cycle_loss(self.cycles)
            # A lightly scrubbed set is easier to bring in. The advantage
            # fades with surface heat and never increases peak adhesion.
            if scrubbed(self.cycles, self.age):
                low = 57 if self.compound == WET else 82
                base += min(0.006, 0.0003 * max(0, low - self.temp))
        # Preserve enough grip to limp back on spent slicks in deep water.
        # Even at the low-speed floor an aquaplaning car can still lose grip.
        base -= 0.0005 * self.fuel
        return [
            max(0.76 - 0.36 * self.film[i], 0.48 - 0.12 * self.lift[i],
                base - water_loss * self.film[i] - self.lift[i]
                + self.pressure.grip[i] - loss - self.rubber.loss(i))
            for i, loss in enumerate(losses)
        ]

    def _grip(self):
        # The AI leaves a margin when one corner falls behind the others.
        grips = self._grips()
        return sum(grips) * 0.20 + min(grips) * 0.20

    def apply_tread(self, car):
        """Restore the wheel multipliers from the fitted set, including on resume."""
        grips = self._grips()
        mean = sum(grips) * 0.25
        car.tread_grip = tuple(g / mean for g in grips)
        car.tyre_drag = tuple(self.pressure.rolling)
        car.spots = tuple(self.rubber.spots)
        car.TYRE_GRIP = mean * car.chassis_grip

    @property
    def pace_factor(self):
        # At a fixed bend radius the safe speed scales with sqrt(lateral grip).
        mix = (0.982, 1.0, 1.006)[self.mixture]
        safe = sqrt(self._grip()) * mix * (1 - self.fuel * 0.0004)
        return max(0.84 - 0.25 * self.water, min(1.025, safe * (1 - 0.045 * self.water)))

    def calibrate(self, car):
        car.fuel_map = self.mixture
        self.spec_fuel = car.engine_tune.fuel_at(car.engine_trim[0]) if car.engine_tune is not None else 1.0

    def apply(self, car):
        """Update only this car, always measuring mass and power from dry values."""
        fuel_mass = self.fuel * KG_PER_UNIT
        if self.allowance and self.allowance.litres:
            fuel_mass *= self.allowance.litres / 220
        fluid_mass = fuel_mass + (car.lube.extra_mass if car.lube else 0.0)
        if car.delivery:
            fluid_mass += 2.0 * car.delivery.tank
        if car.electrical:
            fluid_mass += car.electrical.extra_mass
        if car.physio:
            # Standard dry weight includes a full 0.8 L bottle. A sip merely
            # transfers the water from the bottle to the driver.
            fluid_mass += car.physio.capacity - 0.8
        car.MASS = car.dry_mass + fluid_mass
        car.YAW_INERTIA = car.dry_inertia + 0.45 * fluid_mass
        car.POWER = car.rated_power * MAP_POWER[self.mixture] if self.fuel else 0.0
        self.calibrate(car)
        self.apply_tread(car)
        if car.turbo:
            car.boost_limit = BOOST_LIMIT[self.mixture]
            if self._ticks == 0:
                self._duty = _planned_duty(self.mixture, car.turbo.spec)

    def _tyres(self, car, movement, target, contact, rate, laps, failures, climate, *, in_lane=False):
        """Sample the same patch temperatures for the tread and the casing."""
        temperatures = None
        if climate is not None:
            temperatures = float(climate.ambient), tuple(map(float, climate.wheels(car)))
        work = self.tread.advance(
            car, movement, target, self.pressure, contact, rate, self.rubber,
            temperatures=temperatures, water=self.water, film=self.film, roughness=self.roughness,
        )
        wheels = () if in_lane else car._contacts
        self.rubber.advance(self.tread, wheels, laps, self.compound == WET, contact)
        self.pressure.advance(
            self.tread, wheels, movement, self.water, self.rubber.risk, failures,
            temperatures=temperatures, rims=car.brakes.rim if car.brakes else None,
        )
        return work

    def _idle_demand(self, car, gas, in_lane=False):
        # The calibrated lap budget already includes low-load running. Below
        # walking pace charge for crank revolutions, even at zero distance.
        if not self.fuel or car.rpm < car.IDLE_RPM * .5 or car.clutch and car.clutch.stalled:
            return 0.0
        revs = car.IDLE_RPM if in_lane else car.rpm
        return DT * .00045 * (revs / car.IDLE_RPM) * (1 + gas) * MAP_FUEL[self.mixture]

    def stationary(self, car, *, in_lane=False):
        """Run the engine against the clutch on the grid or at pit-lane idle."""
        gas = 0 if in_lane or not car.clutch else car.clutch.throttle
        demand = self._idle_demand(car, gas, in_lane)
        supply = 1 - car.delivery.starvation if car.delivery else 1
        self.fuel = max(0.0, self.fuel - demand * supply * self.spec_fuel)
        self.apply(car)

    def in_lane(self, car, *, failures=True, climate=None):
        """One clock tick in the pit lane, without racing load or mileage."""
        if car.delivery:
            car.delivery.advance(car, self.fuel / CAPACITY, 0, 1, climate.ambient if climate else 20,
                                 failures, lane=True)
        if self._speed:
            self.set_water(self.water, 0.0, self.film)
        if car.brakes:
            car.brakes.step(
                DT, ambient=climate.ambient if climate else 20, water=self.water, failures=failures
            )
        self._tyres(car, 0, 30 - 12 * self.water, 0, 0, 0, failures, climate, in_lane=True)
        self.sample_cycle()
        self.apply_tread(car)

    def step(self, car, track, driver, pace, *, failures=True, climate=None):
        """Consume the distance travelled in one 120 Hz tick after integration."""
        self._pace = pace
        speed = hypot(car.vx, car.vy)
        laps = speed * DT / track.length
        self.age += laps
        self.km += speed * (DT / 1000)

        # The fuel gauge reacts immediately. The run-out and tyre forecasts
        # average out straights and braking zones over roughly half a lap.
        load = 1 + 0.25 * (driver.gas - 0.22) + 0.12 * (car.rpm / 10_000 - 0.735)
        if car.turbo:
            # Charge trapped on a lift is not burnt. Pay only for air
            # reaching the cylinders, after spool, cut and wastegate.
            load *= 1 + FUEL_PER_BAR * car.turbo.boost * car.turbo.load
        burn = laps * burn_rate(pace, self.mixture) * load * self.fuel_scale
        if speed < 4:
            burn = max(burn, self._idle_demand(car, driver.gas))
        if car.delivery:
            car.delivery.advance(car, self.fuel / CAPACITY, driver.gas,
                                 MAP_FUEL[self.mixture] * self.spec_fuel,
                                 climate.ambient if climate else 20, failures)
            # The line can only supply part of the requested fuel. Keep the
            # range forecast at normal demand so a cut cannot promise extra laps.
            burn *= 1 - car.delivery.starvation
        self.fuel = max(0.0, self.fuel - burn * self.spec_fuel)
        blend = min(1.0, 2 * laps)
        self._duty += blend * (load - self._duty)

        # Sample the painted surface and bump layers at 10 Hz. A rough,
        # grippy track or a trip through the verge takes more out of a set.
        if self._ticks % 12 == 0:
            self.sample_cycle()
            surface = []
            for x, y in footprints(car):
                rough = 0.6 + 0.4 * track.grip_at(x, y) + 2 * track.bump_at(x, y)
                surface.append(rough if track.surface_at(x, y) == 1 else rough * 1.4)
            # Keep the average for stint forecasts and assign each corner
            # its own share. A clipped kerb cannot abrade all four tyres.
            self._abrasion = sum(surface) * 0.25
            self.roughness = tuple(value / self._abrasion for value in surface)
        self._ticks += 1
        effort = min(2.5, abs(car._lat_g) + abs(car._long_g))
        target = (74, 87, 99)[pace] + (-2, 0, 3, 31)[self.compound]
        target += 13 * (effort - 0.9) + 35 * car.slip
        contact = (1 - 0.45 * self.water) * (1 - 4 * self._lift_loss)
        if self.compound == WET:
            target -= 40 * min(1, self.water / 0.45) + 12 * self.water
        else:
            target -= 33 * self.water
        movement = min(1, speed / 14)
        road = 30 - 12 * self.water
        target = road + (target - road) * movement
        stress = self._abrasion * (0.82 + 0.2 * effort + 1.5 * car.slip)
        rate = laps * self._wear_rate(stress) / LIFE[self.compound]
        stress *= self._tyres(car, movement, target, contact, rate, laps, failures, climate)
        self._stress += blend * (stress - self._stress)
        self.apply(car)
