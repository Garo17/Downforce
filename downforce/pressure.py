"""GP1 tyre inflation and thermal inertia, one chamber per wheel.

Gauge pressures are PSI at a fixed atmosphere. Temperatures are Celsius,
converted to Kelvin for the gas law. Heat paths, time constants, contact
patch response and damage thresholds are game calibrations.
"""

from dataclasses import dataclass

from .neural import DT

MIN_PSI, MAX_PSI = 13, 24
PRESETS = ("Low", "Standard", "High")
_COLD = (
    (16.0, 16.0, 15.0, 15.0),
    (18.0, 18.0, 17.0, 17.0),
    (20.0, 20.0, 19.0, 19.0),
)
HOT_PSI = (24.0, 24.0, 23.0, 23.0)
_ATM = 14.7
_K = 273.15
_REFERENCE = 20.0
_CASING = 40.0
_LIMIT = 30.0


def valid_setup(setup):
    return (type(setup) is int and 0 <= setup < 3) or (
        type(setup) is tuple
        and len(setup) == 4
        and all(type(p) in (int, float) and MIN_PSI <= p <= MAX_PSI and (2 * p) % 1 == 0 for p in setup)
    )


def cold_psi(setup):
    if not valid_setup(setup):
        raise ValueError("Choose a preset or four cold tyre pressures in half PSI steps.")
    return _COLD[setup] if type(setup) is int else tuple(map(float, setup))


def setup_name(setup):
    return PRESETS[setup] if type(setup) is int else "Custom"


def _shape(delta):
    # A small dead band keeps the contact patch flat close to its design
    # pressure. At the preset offsets, ±2 psi, the shift is one full step.
    if delta < -0.25:
        return max(-1.45, (delta + 0.25) / 1.75)
    if delta > 0.25:
        return min(1.45, (delta - 0.25) / 1.75)
    return 0.0


def _wear(shape):
    return 1.0 - (0.065 if shape < 0 else 0.055) * shape


def wear_factor(setup):
    """Nominal average for future sets, before any heat or pressure loss."""
    return sum(_wear(_shape(p - n)) for p, n in zip(cold_psi(setup), _COLD[1])) / 4


def _inflated(cold, air):
    return (cold + _ATM) * (air + _K) / (_REFERENCE + _K) - _ATM


@dataclass(slots=True, init=False)
class Pressure:
    cold: tuple[float, ...]
    psi: list[float]
    carcass: list[float]
    air: list[float]
    leak: list[float]
    shape: list[float]
    abrasion: list[float]
    grip: list[float]
    rolling: list[float]

    def __init__(self, setup, temp=None):
        self.cold = cold_psi(setup)
        # A fresh tread is preheated to 58 C. Its casing is only partly
        # warm, and the gas has just been filled from the cold supply.
        if temp is None:
            self.carcass = [_CASING] * 4
            self.air = [_REFERENCE] * 4
        else:
            self.carcass = [float(temp)] * 4 if type(temp) in (float, int) else list(temp)
            self.air = self.carcass.copy()
        self.leak = [0.0] * 4
        self.shape = [0.0] * 4
        self.abrasion = [1.0] * 4
        self.grip = [0.0] * 4
        self.rolling = [0.0] * 4
        self._fill()

    def _fill(self):
        self.psi = [p if t == _REFERENCE else _inflated(p, t) for p, t in zip(self.cold, self.air)]
        for k in range(4):
            self._profile(k)

    @classmethod
    def legacy(cls, setup, tread, age):
        """Estimate missing thermal history from old saves without changing the tread."""
        result = cls(setup)
        warm = min(1.0, max(0.0, age / 2))
        for k in range(4):
            surface = sum(tread.temps[3 * k : 3 * k + 3]) / 3
            result.carcass[k] += warm * (surface - _CASING)
            result.air[k] += warm * 0.85 * (surface - _REFERENCE)
        result._fill()
        return result

    def to_dict(self):
        return {name: getattr(self, name).copy() for name in ("psi", "carcass", "air", "leak")}

    @classmethod
    def from_dict(cls, data, setup):
        limits = {"psi": 60, "carcass": 250, "air": 250, "leak": 2}
        if type(data) is not dict or data.keys() != limits.keys():
            raise ValueError("Invalid tyre chamber data.")
        result = cls(setup)
        for key, limit in limits.items():
            values = data[key]
            if (
                type(values) is not list
                or len(values) != 4
                or any(type(v) not in (int, float) or not 0 <= v <= limit for v in values)
            ):
                raise ValueError(f"Invalid tyre chamber readings for {key}.")
            setattr(result, key, list(map(float, values)))
        for k, psi in enumerate(result.psi):
            if psi > _inflated(result.cold[k], result.air[k]) + 1e-6 or (not psi and result.leak[k]):
                raise ValueError("Inconsistent tyre inflation.")
            result._profile(k)
        return result

    def flat(self, wheel):
        k = ("FL", "FR", "RL", "RR").index(wheel) if isinstance(wheel, str) else wheel
        self.psi[k] = self.leak[k] = 0.0
        self._profile(k)

    def _minimum(self, k):
        # Allow for the expected pressure gain on an out lap.
        return _COLD[1][k] - 3.5 + min(5.5, max(0.0, 0.1 * (self.air[k] - _REFERENCE)))

    def concern(self, k):
        p = self.psi[k]
        if p >= _LIMIT:
            return "high"
        return "low" if p < self._minimum(k) else ""

    def target(self, k):
        # The softer hot casing needs more support. Its target rises during
        # warm-up, then stops at the design pressure even if heat keeps rising.
        rise = 0.065 * (self.air[k] - _REFERENCE) + 0.055 * (self.carcass[k] - _CASING)
        return min(HOT_PSI[k], _COLD[1][k] + max(0.0, rise))

    def _profile(self, k):
        delta = self.psi[k] - self.target(k)
        if not self.psi[k]:
            # The vehicle's flat-tyre branch already supplies drag and grip loss.
            delta = 0.0
        shape = self.shape[k] = _shape(delta)
        self.abrasion[k] = _wear(shape)
        collapse = min(1.0, max(0.0, (-delta - 2.5) / 6))
        self.grip[k] = -0.009 * shape - 0.14 * collapse
        # Increment on the chassis rolling resistance, as a fraction of load.
        self.rolling[k] = -0.0015 * shape + 0.012 * collapse

    def advance(self, tread, wheels, movement, water, risk, failures, *, temperatures=None, rims=None):
        """Transfer tread, flex and brake heat into the casing, then into the gas."""
        if temperatures is None:
            ambient, roads = 20 - 5 * water, (30 - 12 * water,) * 4
        else:
            ambient, roads = temperatures
        temps = tread.temps
        for k in range(4):
            if wheels:
                speed, load, _, _, brake, _, _, _, _ = wheels[k]
                load = min(1.8, load / 1500)
                brake *= min(1.25, abs(speed) / 40) * (22 if k < 2 else 15)
            else:
                load, brake = 1.0, 0.0
            if rims is not None:
                # A hot wheel continues to soak the casing and gas after
                # pedal release, including when stationary in the box.
                brake = 0.085 * max(0.0, rims[k] - ambient)
            road = roads[k]
            if temperatures is not None and load < 0.5:
                road = ambient + (road - ambient) * max(0.0, load * 2)
            i = 3 * k
            surface = (temps[i] + temps[i + 1] + temps[i + 2]) / 3
            flex = movement * load * (10 - 3 * self.shape[k])
            case_target = 0.81 * surface + 0.08 * road + 0.11 * ambient + flex + brake - 5 * water
            self.carcass[k] += (min(250.0, case_target) - self.carcass[k]) * (DT / 29)
            air_target = 0.86 * self.carcass[k] + 0.14 * ambient + 0.22 * brake
            old = self.air[k]
            self.air[k] += (air_target - old) * (DT / 17)
            p = self.psi[k]
            if not p:
                continue
            # Apply the gas law to the remaining charge, so reheating a
            # damaged wheel never restores the gas it has already lost.
            p += (p + _ATM) * (self.air[k] - old) / (old + _K)
            if failures:
                if p >= _LIMIT or p < 20:
                    excess = max(p - _LIMIT, self._minimum(k) - p)
                    if excess > 0:
                        risk[k] = min(1.0, risk[k] + DT * movement * load * min(0.05, 0.011 * excess))
                if risk[k] >= 0.65:
                    self.leak[k] = max(self.leak[k], 0.1 + 0.65 * (risk[k] - 0.65))
                if self.leak[k]:
                    p = max(1.0, p - self.leak[k] * DT)
                    if p <= 12:
                        risk[k] = 1.0
            self.psi[k] = p
            self._profile(k)
