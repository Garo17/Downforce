"""Deterministic engine fatigue, sampled with cooling and lubrication at 10 Hz.

Wear is the spent fraction of a part's life. Rates are tuned for game sessions.
The lubrication model owns the main bearings and the cooling model owns fluids.
"""

FAILURES = {
    "Pistons": "Piston seizure",
    "Rings": "Broken piston ring",
    "Rods": "Thrown rod",
    "Crankshaft": "Crankshaft fracture",
    "Valves": "Dropped valve",
    "Head gasket": "Blown head gasket",
}
PARTS = tuple(FAILURES)
WARN = 0.30
CRITICAL = 0.65


def _excess(wear):
    """Healthy clearances absorb the first part of the service life."""
    return max(0.0, wear - WARN) / (1.0 - WARN)


def _check(part, amount, cause):
    if part not in PARTS or type(amount) not in (int, float) or not 0 <= amount <= 1:
        raise ValueError("Invalid engine part wear.")
    if type(cause) is not str or len(cause) > 32 or not cause.isprintable():
        raise ValueError("Invalid engine wear cause.")


class EngineInternals:
    """One fitted engine. All effects derive from the six independent wear values."""

    __slots__ = ("cause", "wear")

    def __init__(self):
        self.wear = dict.fromkeys(PARTS, 0.0)
        self.cause = dict.fromkeys(PARTS, "")

    @property
    def severity(self):
        return max(self.wear.values())

    @property
    def worst(self):
        return max(PARTS, key=self.wear.get)

    @property
    def failure(self):
        return FAILURES[self.worst] if self.severity >= 1.0 else ""

    @property
    def power(self):
        severity = self.severity
        if severity <= WARN:
            return 1.0
        if severity >= 1.0:
            return 0.0
        # Lost compression, sealing and valve lift cost more power than fatigue.
        loss = sum(
            weight * _excess(self.wear[part])
            for part, weight in zip(PARTS, (0.27, 0.22, 0.07, 0.10, 0.24, 0.18))
        )
        return max(0.45, 1.0 - loss)

    @property
    def heat(self):
        """Extra coolant temperature rise in degrees C per second."""
        return (0.30 * _excess(self.wear["Pistons"]) + 0.15 * _excess(self.wear["Crankshaft"])
                + 0.40 * _excess(self.wear["Head gasket"]))

    @property
    def oil_burn(self):
        """Litres per second passing worn rings and scored bores."""
        return 0.040 * _excess(self.wear["Rings"]) + 0.010 * _excess(self.wear["Pistons"])

    @property
    def coolant_loss(self):
        """Fraction of full coolant capacity lost per second."""
        return 0.010 * _excess(self.wear["Head gasket"])

    def damage(self, part, amount, cause="Supplier fault"):
        """Apply a discrete defect without drawing another random number."""
        _check(part, amount, cause)
        if amount and not self.failure:
            self.wear[part] = min(1.0, self.wear[part] + amount)
            self.cause[part] = cause

    def service(self, parts):
        for part in PARTS:
            if "Engine" in parts or part in parts:
                self.wear[part] = 0.0
                self.cause[part] = ""

    def _advance(self, part, seconds, normal, first, first_name, second, second_name):
        before = self.wear[part]
        after = min(1.0, before + seconds * (normal + first + second))
        self.wear[part] = after
        # Keep the reason for an inspection flag readable on the next straight.
        # Record a stronger stress again if it carries the part into the red.
        if before < WARN or before < CRITICAL <= after or after == 1.0:
            if first > normal and first >= second:
                self.cause[part] = first_name
            elif second > normal:
                self.cause[part] = second_name
            elif not self.cause[part]:
                self.cause[part] = "Running wear"

    def step(self, car, dt, *, pace, mixture, throttle, in_pit=False, failures=True):
        if dt <= 0 or not failures or self.failure:
            return
        if car.rpm < 0.5 * car.IDLE_RPM or (car.clutch and car.clutch.stalled):
            return

        rpm = min(1.30, (car.IDLE_RPM if in_pit else car.rpm) / car.REDLINE_RPM)
        gas = 0.0 if in_pit else max(0.0, min(1.0, throttle))
        # Compressor stress is smoothed gauge pressure in bar. The most
        # powerful race specification runs at 3 bar above atmospheric.
        boost = car.turbo.stress * car.turbo.fatigue / 3 if car.turbo and not in_pit else 0.0
        load = gas * (0.78, 1.0, 1.22)[pace] * (0.93, 1.0, 1.09)[mixture]
        pressure = load * (1 + 0.65 * boost)
        duty = rpm * (0.30 + 0.70 * pressure)
        seconds = dt * car.wear_factor * car.supplier_wear
        charge = None if in_pit else getattr(car, "combustion", None)
        if charge:
            seconds *= charge.wear

        # Pressure deficit is already integrated over time by the oil system.
        # Bearings carry the crank, so excessive clearance adds bending load.
        dry = car.lube.starvation**2 if car.lube else 0.0
        cold = car.lube.cold if car.lube else 0.0
        play = _excess(car.lube.bearing_wear) if car.lube else 0.0
        water = max(0.0, (car.thermal.coolant - 100) / 20) if car.thermal else 0.0
        oil = max(0.0, (car.thermal.oil - 115) / 30) if car.thermal else 0.0
        scuff = dry + 0.25 * oil**2 + 0.08 * (cold * gas)**2
        lean = 1.45 if mixture == 0 else 1.0
        wash = 1.65 if mixture == 2 else 1.0
        knock = 0.002 * pressure * charge.knock**2 if charge else 0.0
        piston_heat = 0.013 * pressure * water**2 * lean

        # At high piston speed the oil film thins. Rich mixtures can wash the
        # bores, while a loaded lean engine has less charge cooling.
        self._advance("Pistons", seconds, 0.00027 * duty,
                      0.032 * rpm * scuff, "Bore scuffing",
                      piston_heat + knock, "Knock" if knock > piston_heat else "Piston heat")
        self._advance("Rings", seconds, 0.00021 * duty * wash,
                      0.021 * duty * scuff * wash, "Oil film loss",
                      0.00028 * rpm * load**2 * boost, "Blow-by")

        # Inertia persists on a closed throttle. The limiter cannot prevent the
        # wheels driving the engine beyond its mechanical limit on a downshift.
        sustained = max(0.0, (rpm - 0.90) / 0.10)**2
        overspeed = max(0.0, (rpm - 1.01) / 0.09)**2
        self._advance("Rods", seconds, 0.000285 * rpm**3,
                      0.00042 * sustained + 0.048 * overspeed,
                      "Over-rev" if overspeed else "High revs",
                      0.00032 * rpm * pressure**2 * boost, "Boost load")
        self._advance("Crankshaft", seconds, 0.00021 * duty,
                      0.042 * rpm * dry + 0.0025 * duty * play**2, "Journal wear",
                      0.00020 * rpm * pressure**2 * boost, "Torque fatigue")
        self._advance("Valves", seconds, 0.00033 * rpm**3,
                      0.00065 * sustained + 0.18 * overspeed,
                      "Valve float" if overspeed else "High revs",
                      0.005 * pressure * water**2 * lean, "Exhaust heat")
        self._advance("Head gasket", seconds, 0.000165 * duty,
                      0.020 * duty * water**2 * lean, "Coolant heat",
                      0.00055 * rpm * pressure**2 * boost, "Boost load")

    def to_dict(self):
        return {"wear": self.wear.copy(), "cause": self.cause.copy(), "failure": self.failure}

    @classmethod
    def from_dict(cls, raw):
        if type(raw) is not dict or raw.keys() != {"wear", "cause", "failure"}:
            raise ValueError("Invalid engine internals.")
        for name in ("wear", "cause"):
            if type(raw[name]) is not dict or raw[name].keys() != set(PARTS):
                raise ValueError("Invalid engine parts.")
        obj = cls()
        for part in PARTS:
            _check(part, raw["wear"][part], raw["cause"][part])
            obj.wear[part] = float(raw["wear"][part])
            obj.cause[part] = raw["cause"][part]
        if raw["failure"] != obj.failure:
            raise ValueError("Engine failure does not match wear.")
        return obj

    @classmethod
    def from_legacy(cls, engine_damage):
        """Preserve an older car's history without an immediate second power hit."""
        if type(engine_damage) not in (int, float) or not 0 <= engine_damage <= 1:
            raise ValueError("Invalid legacy engine damage.")
        obj = cls()
        if engine_damage:
            for part in PARTS:
                obj.damage(part, 0.27 * engine_damage, "Prior wear")
        return obj
