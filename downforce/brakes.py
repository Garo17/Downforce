"""Four independent disc, pad and wheel heat balances in FL, FR, RL, RR order.

Temperatures are in Celsius. These are tunings for the short GP1 circuits.
The calendar and Reliability thresholds describe fictional supplier adoption.
"""

from dataclasses import dataclass
from math import exp

from .brake_setup import BrakeSetup, check_pair, setup_at


@dataclass(frozen=True, slots=True)
class Compound:
    cold: int
    hot: int
    cold_loss: float
    capacity: int  # J/K for the thermally active portion
    disc_life: float  # MJ at normal temperature
    pad_life: float


MATERIALS = {
    "Iron": Compound(90, 555, 0.10, 310, 17, 12),
    "Steel": Compound(125, 630, 0.14, 285, 21, 15),
    "Carbon": Compound(300, 900, 0.32, 203, 27, 21),
}
_LIMITS = {"temperature": 1500, "rim": 450, "disc_wear": 1, "pad_wear": 1, "crack": 1}
_ZERO = (0.0,) * 4
_STOCK = BrakeSetup()


def _disc_glow(temperatures):
    return tuple(min(1.0, max(0.0, (t - 510) / 405)) for t in temperatures)


class DiscHeat:
    """Display temperatures for the DF-89's fixed-force brakes, in FL to RR order."""

    __slots__ = ("temperature",)
    capacity = (360.0, 360.0, 320.0, 320.0)  # J/K
    still_air = 26.0

    def __init__(self):
        self.temperature = [20.0] * 4

    @property
    def glow(self):
        return _disc_glow(self.temperature)

    def step(self, dt, power, speed):
        # Effective heat capacity includes nearby hardware. Smaller rear
        # discs have less mass, and the ducts cool both axles at speed.
        cooling = self.still_air + 0.82 * speed
        for i, t in enumerate(self.temperature):
            net = power[i] - cooling * (t - 20.0)
            self.temperature[i] = min(1500.0, t + dt * net / self.capacity[i])

    @classmethod
    def parked_glow(cls, temperatures, seconds):
        """Sample still-air cooling from the frozen readings at retirement."""
        return _disc_glow(
            20 + (t - 20) * exp(-cls.still_air * max(0.0, seconds) / capacity)
            for t, capacity in zip(temperatures, cls.capacity, strict=True)
        )


def material_for(year, reliability):
    """Better-funded works can bring the supplier's next material forward."""
    if year >= 1977 and year + reliability >= 1984:
        return "Carbon"
    if year >= 1968 and year + reliability >= 1971:
        return "Steel"
    return "Iron"


def development(year, level):
    """Additional cost in thousands when a reliability project converts both cars."""
    current = material_for(year, level)
    upgrade = material_for(year, min(8, level + 1))
    return upgrade, (32 if upgrade == "Carbon" else 12) if current != upgrade else 0


def fit_brakes(run):
    pair = getattr(run, "brake_setup", None)
    check_pair(pair)
    year = run.era.year if run.era else 1967
    for i, car in enumerate(run.cars):
        spec = material_for(year, run.designs[i // 2].reliability)
        car.brakes = Brakes(spec, run.climate.ambient, setup_at(pair, i))


class Brakes:
    def __init__(self, material="Iron", ambient=20.0, setup=_STOCK):
        if type(setup) is not BrakeSetup:
            raise ValueError("Invalid brake setup.")
        self.setup = setup
        # Per-wheel fractions of total hydraulic effort before local fade.
        self.front_share = setup.bias / 200
        self.rear_share = (100 - setup.bias) / 200
        self.pressure_scale = setup.pressure / 100
        # The stock body drag already includes two level-three duct pairs.
        self.duct_drag = 0.006 * (setup.front + setup.rear - 6)
        self.airflow = ((setup.front + 1) / 4, (setup.rear + 1) / 4)
        # Plan for a longer stop at reduced pressure. Allow a smaller cushion
        # if either axle is easier to lock than the driver's usual 60:40 car.
        peak = self.pressure_scale * max(
            self.front_share / 0.30, self.rear_share / 0.20
        )
        self._setup_margin = max(1 - self.pressure_scale, 0.5 * (peak - 1))
        self.material = material
        self.spec = MATERIALS[material]
        self.critical = self.spec.hot + 140
        self.temperature = [float(ambient)] * 4
        self.rim = self.temperature.copy()
        self.disc_wear = [0.0] * 4
        self.pad_wear = [0.0] * 4
        self.crack = [0.0] * 4
        self.fade = [0.0] * 4
        self.efficiency = [1.0] * 4
        self.warning = 0
        self.refresh()

    @property
    def glow(self):
        return _disc_glow(self.temperature)

    @property
    def worst(self):
        return self.fade.index(max(self.fade))

    @property
    def damage(self):
        return max(max(self.disc_wear), max(self.pad_wear), max(self.crack))

    def replace(self, ambient=20.0):
        # A brake job fits cold hardware. The wheel can still be heat soaked.
        rims = self.rim
        self.__init__(self.material, ambient, self.setup)
        self.rim = rims

    def refresh(self):
        """Update wheel torque and driver margins for the next physics step."""
        spec = self.spec
        worst = 0.0
        loss = 0.0
        for k, t in enumerate(self.temperature):
            fade = self.fade[k] = min(0.79, max(0.0, (t - spec.hot) / 310))
            cold = spec.cold_loss * max(0.0, 1 - t / spec.cold)
            thin = max(0.0, max(self.pad_wear[k], self.disc_wear[k]) - 0.72)
            torque = (1 - cold - fade) * (1 - 1.4 * thin) * (1 - 0.44 * self.crack[k])
            self.efficiency[k] = torque
            loss += (1 - torque) * (self.front_share if k < 2 else self.rear_share)
            worst = max(worst, fade)
        self.failed = self.damage >= 1
        if self.failed:
            self.efficiency[:] = _ZERO
        # Drivers add line pressure when the pedal goes long. A cool wheel
        # can now lock sooner, while the total force still falls with fade.
        self.compensation = 1 + min(0.22, 0.52 * loss, worst * 0.4)
        self.margin = min(1.0, loss + 0.3 * worst + self._setup_margin)
        self.coast = min(1.0, max(0.0, (max(self.temperature) - spec.hot + 65) / 150))

    def step(
        self,
        dt,
        power=_ZERO,
        speed=0.0,
        ambient=20.0,
        water=0.0,
        *,
        failures=True,
        wear=1.0,
    ):
        """Integrate delivered friction power (W), air wash, radiation and conduction."""
        spec = self.spec
        water = float(water)
        # Duct openings affect forced airflow. Static cooling and rain spray
        # on the exposed rotors are independent of the inlet size.
        spray = water * (12 + 0.35 * speed)
        front = 2.0 + 0.21 * speed * self.airflow[0] + spray
        rear = 2.0 + 0.21 * speed * self.airflow[1] + spray
        rim_air = 9.0 + 0.55 * speed + 26 * water
        for k, t in enumerate(self.temperature):
            wash = front if k < 2 else rear
            rim = self.rim[k]
            conduction = 3.0 * (t - rim)
            radiated = 1.3e-9 * ((t + 273) ** 4 - (ambient + 273) ** 4)
            net = power[k] - wash * (t - ambient) - conduction - radiated
            self.temperature[k] = min(1500.0, t + dt * net / spec.capacity)
            self.rim[k] = min(
                450.0, rim + dt * (conduction - rim_air * (rim - ambient)) / 1500
            )
            if power[k] > 0:
                # A glazed pad sheds material much more quickly above its window.
                energy = dt * power[k] * wear * 1e-6
                excess = max(0.0, (t - spec.hot) / 130)
                cap = 1.0 if failures else 0.99
                disc = energy * (1 + 4 * excess**2) / spec.disc_life
                pad = energy * (1 + 6 * excess**2) / spec.pad_life
                self.disc_wear[k] = min(cap, self.disc_wear[k] + disc)
                self.pad_wear[k] = min(cap, self.pad_wear[k] + pad)
            if failures and t > self.critical:
                # Thermal stress continues on the straight. Water can shock a hot rotor.
                stress = ((t - self.critical) / 160) ** 2
                self.crack[k] = min(
                    1.0, self.crack[k] + dt * stress * (0.09 + 0.14 * water)
                )
        self.refresh()

    def to_dict(self):
        return {
            "material": self.material,
            "warning": self.warning,
            **{key: getattr(self, key).copy() for key in _LIMITS},
        }

    @classmethod
    def from_dict(cls, row, material, setup=_STOCK):
        if (
            type(row) is not dict
            or row.keys() != _LIMITS.keys() | {"warning", "material"}
            or row["material"] != material
            or type(row["warning"]) is not int
            or row["warning"] not in range(3)
        ):
            raise ValueError("Invalid brake assembly.")
        result = cls(material, setup=setup)
        for key, limit in _LIMITS.items():
            values = row[key]
            if (
                type(values) is not list
                or len(values) != 4
                or any(
                    type(v) not in (float, int) or not 0 <= v <= limit for v in values
                )
            ):
                raise ValueError("Invalid brake readings.")
            setattr(result, key, list(map(float, values)))
        result.warning = row["warning"]
        result.refresh()
        return result
