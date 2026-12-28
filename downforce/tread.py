"""Independent thermal and abrasion state for the four GP1 contact patches.

Rows are FL, FR, RL, RR. Each row runs from the inboard shoulder, through
the middle, to the outboard shoulder, regardless of which side the wheel is on.
Thermal response, pressure distribution and tread work are game calibrations.
"""

from dataclasses import dataclass
from math import degrees, fsum

from .neural import DT


def _reading(value, limit):
    if type(value) not in (int, float) or not 0 <= value <= limit:
        raise ValueError("Invalid tread reading.")
    return float(value)


def _values(values, limit):
    if type(values) is not list or len(values) != 12:
        raise ValueError("Expected three readings per tyre.")
    return [_reading(v, limit) for v in values]


def scrub(camber, toe):
    """Fraction of extra abrasion from road-relative angles in degrees."""
    return 0.010 * camber * camber + 0.55 * toe * toe


@dataclass(slots=True)
class Tread:
    temps: list[float]
    wear: list[float]

    @classmethod
    def uniform(cls, temp, wear):
        return cls([_reading(temp, 250)] * 12, [_reading(wear, 1)] * 12)

    def to_dict(self):
        return {"temps": self.temps.copy(), "wear": self.wear.copy()}

    @classmethod
    def from_dict(cls, obj):
        if type(obj) is not dict or obj.keys() != {"temps", "wear"}:
            raise ValueError("Invalid tread data.")
        return cls(_values(obj["temps"], 250), _values(obj["wear"], 1))

    @property
    def peak(self):
        return max(self.wear)

    @property
    def mean_wear(self):
        return fsum(self.wear) / 12

    @property
    def mean_temp(self):
        return fsum(self.temps) / 12

    def advance(
        self, car, movement, target, pressure, contact, rate, rubber=None, *, temperatures=None, water=0,
        film=None, roughness=None,
    ):
        """Advance all twelve regions one physics tick and return mean work.

        The base temperature and wear rate already include surface and driver
        effort. Redistribute the load among the four corners before integrating
        local scrub, tread flex and heat. Use raw solver contacts to avoid
        allocating four audio telemetry objects at each physics step.
        """
        wheels = car._contacts
        angles = car.alignment
        temps, wear = self.temps, self.wear
        work = 0.0
        floor = 20.0
        if temperatures is not None:
            ambient, roads = temperatures
            # The original rolling targets include cooling on a wet track.
            # Apply only the departures from their reference air and asphalt.
            reference = 30 - 12 * water
            air_delta = ambient - (20 - 5 * water)
            floor = min(20.0, ambient)
        if wheels:
            load_scale = 4 / max(1.0, sum(w[1] for w in wheels))
        for wheel in range(4):
            index = wheel * 3
            shape = pressure.shape[wheel]
            middle = shape * 0.26
            shoulder = 1 - middle * 0.5
            heat, duty, bias = 0.0, 1.0, 0.0
            patch = contact
            if wheels:
                _, load, side, drive, brake, _, grass, flat, _ = wheels[wheel]
                load *= load_scale
                patch *= min(1.0, load * 2)
                # Saturating slip work keeps lock-ups finite even when a
                # wheel is almost unloaded. A lifted wheel sheds heat.
                lateral = min(1.0, max(-1.0, side))
                longitudinal = min(1.5, abs(drive))
                effort = 0.22 * abs(lateral) + 0.27 * longitudinal + 0.07 * brake
                duty = min(1.0, load * 2) * (0.61 + 0.29 * load + effort)
                heat = 23 * (load - 1) + 54 * effort - 5
                if wheel >= 2 and car.diff_scrub:
                    # Locked shafts scrub the rear treads in a turn, even
                    # below the threshold for wheelspin or a brake lock.
                    extra = car.diff_scrub * patch
                    duty *= 1 + extra
                    heat += 30 * extra
                if grass or flat:
                    duty *= 1.35 if grass else 1.6
                # The loaded outside tyre rolls onto its outer shoulder.
                bias = (0.21 if wheel % 2 else -0.21) * lateral
            if angles:
                a = angles[wheel]
                camber = degrees(a.camber)
                extra = min(0.75, scrub(camber, degrees(a.toe))) * contact
                duty *= 1 + extra
                heat += 20 * extra
                bias = min(0.58, max(-0.58, bias - 0.105 * camber))

            # A soft tyre bends more as it rolls onto the shoulders. Heat
            # stored in its casing slows surface cooling on a light lap.
            heat += 0.08 * (pressure.carcass[wheel] - target) - (7 if shape < 0 else 6) * shape
            duty *= pressure.abrasion[wheel]
            local_target = target
            if roughness:
                duty *= roughness[wheel]
            if film:
                local_target += (water - film[wheel]) * (12 + 21 * movement)
            if temperatures is not None:
                road = roads[wheel]
                # The patch conducts less through loose pickup or when unloaded.
                # At rest the bulk of the exposed tyre cools towards the air.
                transfer = patch * (1 - 0.30 * car.pickup[wheel])
                heat += 0.23 * (road - reference) * transfer + 0.15 * air_delta
                local_target += (1 - movement) * (0.62 * ambient + 0.38 * road - reference)
            # Read all three old values first. Conduction through the rubber
            # conserves heat between neighbouring strips.
            inside, centre, outside = temps[index : index + 3]
            for j, share, flow in (
                (index, shoulder + bias, centre - inside),
                (index + 1, 1 + middle, inside + outside - 2 * centre),
                (index + 2, shoulder - bias, centre - outside),
            ):
                local = local_target + movement * (heat + 47 * (share - 1))
                equilibrium = floor if local < floor else 220.0 if local > 220 else local
                temps[j] += (equilibrium - temps[j] + 0.32 * flow) * (DT / 11)
                abrasion = duty * share
                if rubber:
                    # Torn tread and a localised flat shed rubber faster.
                    # Include the extra work in the live stint forecast.
                    abrasion *= (
                        1 + 0.19 * rubber.grain[j] * rubber.grain[j]
                        + 0.16 * rubber.blister[j] + 0.4 * rubber.spots[wheel]
                    )
                if temps[j] > 95:
                    abrasion *= 1 + 0.018 * (temps[j] - 95)
                used = wear[j] + rate * abrasion
                wear[j] = 1.0 if used > 1 else used
                work += abrasion
        return work / 12

    def penalties(self, low, high):
        """Grip loss at each corner. Each shoulder can reach the cliff first."""
        result = []
        for start in (0, 3, 6, 9):
            loss = 0.0
            for i in range(start, start + 3):
                temp, used = self.temps[i], self.wear[i]
                loss += 0.05 * used
                if used > 0.8:
                    loss += 0.65 * (used - 0.8)
                if temp < low:
                    loss += 0.0012 * (low - temp)
                elif temp > high:
                    loss += 0.002 * (temp - high)
            result.append(loss / 3)
        return result
