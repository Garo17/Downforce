"""Per-cylinder spark and combustion faults, sampled every tenth of a second.

Bit zero is physical cylinder 1, irrespective of the firing order. A miss
cuts that cylinder for the whole sample. It still pumps air and takes fuel.
Temperature and life curves are calibrated for GP1 race distances.
"""

from dataclasses import asdict, dataclass

from .combustion import FUEL_STEP, MAP_FUEL

JOBS = ("Plugs", "Electrics")
GRADES = ("Cold", "Standard", "Hot")
COUNTS = (4, 6, 8, 10, 12, 16)


def cylinders(car, i):
    from .engine_specs import for_number

    return car.ignition_count or for_number(i + 7).cylinders


def _unit(x):
    return min(1.0, max(0.0, x))


def _check(ok):
    if not ok:
        raise ValueError("Invalid ignition record.")


def _number(x, limit=1):
    return type(x) in (int, float) and 0 <= x <= limit


def _draw(tick, index, seed):
    # Independent of the race RNG, audio frame rate and cylinder iteration.
    value = (tick * 1664525 + index * 1013904223 + seed * 22695477) & 0xffffffff
    value = ((value ^ (value >> 16)) * 0x45d9f3b) & 0xffffffff
    return (value ^ (value >> 16)) / 4294967296


@dataclass(slots=True)
class Plug:
    temp: float = 280.0
    wear: float = 0.0
    fouling: float = 0.0
    damage: float = 0.0
    knock: float = 0.0
    preignition: float = 0.0
    misses: int = 0


class Ignition:
    def __init__(self, count, grade=1):
        _check(type(count) is int and count in COUNTS and type(grade) is int and grade in range(3))
        self.count, self.grade = count, grade
        self.plugs = [Plug() for _ in range(count)]
        self.coil = self.distributor = self.wiring = 0.0
        self.tick = self.miss_mask = self.warning = 0
        self.power = 1.0

    @property
    def electrics(self):
        return max(self.coil, self.distributor, self.wiring)

    @property
    def plug_wear(self):
        return max(max(p.wear, p.fouling) for p in self.plugs)

    @property
    def recorded(self):
        return bool(self.tick or self.grade != 1 or self.electrics or self.plug_wear
                    or self.miss_mask or any(p.damage or p.misses for p in self.plugs))

    @property
    def failure(self):
        if self.coil >= 1 or self.distributor >= 1:
            return "Ignition failure"
        if all(p.wear >= 1 or p.damage >= 1 for p in self.plugs):
            return "No firing cylinders"
        return ""

    def _output(self):
        available = 0.0
        for j, p in enumerate(self.plugs):
            if self.coil >= 1 or self.distributor >= 1 or p.wear >= 1 or p.damage >= 1:
                self.miss_mask |= 1 << j
            elif not self.miss_mask & (1 << j):
                available += 1 - 0.5 * p.damage
        self.power = available / self.count

    def prepare(self):
        """Start cold at each outing, retaining the serial's physical wear."""
        self.warning = self.miss_mask = 0
        for p in self.plugs:
            p.temp = 280.0
            p.knock = p.preignition = 0.0
        self._output()

    def service(self, parts):
        if "Engine" in parts:
            self.__init__(self.count, self.grade)
            return
        if "Pistons" in parts:
            for p in self.plugs:
                p.damage = 0.0
        if "Plugs" in parts:
            self.plugs = [Plug(damage=p.damage) for p in self.plugs]
        if "Electrics" in parts:
            self.coil = self.distributor = self.wiring = 0.0
        if any(p in parts for p in (*JOBS, "Pistons")):
            self.miss_mask = self.warning = 0
            self._output()

    def step(self, car, dt, mixture, throttle, seed=0, *, in_pit=False):
        if dt <= 0 or car.rpm < car.IDLE_RPM * 0.5 or (car.clutch and car.clutch.stalled):
            return
        self.tick += 1
        rev = min(1.15, car.rpm / car.REDLINE_RPM) if not in_pit else 0.2
        gas = _unit(throttle) if not in_pit else 0.0
        boost = car.turbo.boost * gas if car.turbo else 0.0
        heat = max(0, car.thermal.coolant - 94)
        charge = car.combustion if not in_pit else None
        knock = charge.knock if charge else 0
        supply = car.delivery if not in_pit else None
        if supply and supply.starvation:
            # A partly lean charge can knock. A fully cut cylinder cannot.
            knock = supply.knock(knock, gas)
        trim = (car.engine_tune.mixture if car.engine_tune else 0) + car.engine_trim[0]
        rich = MAP_FUEL[mixture] * (1 + FUEL_STEP * trim) - 1
        load = 0.30 + 0.40 * rev + 0.30 * gas
        stress = dt * load * car.wear_factor * car.supplier_wear
        self.coil = min(1.0, self.coil + stress * (0.000091 + 0.000004 * heat + 0.000042 * boost))
        self.distributor = min(1.0, self.distributor + stress * (0.000038 + 0.000098 * rev**2))
        self.wiring = min(1.0, self.wiring + stress * (0.000071 + 0.000005 * heat))
        # Coils struggle under boost. A worn rotor loses its timing at speed.
        # A damaged harness consistently affects the same pair of leads.
        weak = max(0, self.coil - 0.55) * (0.45 + 1.1 * gas + 0.55 * boost)
        if car.electrical:
            weak += car.electrical.spark_loss
        scatter = max(0, self.distributor - 0.6) * 1.75 * rev**2
        lead = max(0, self.wiring - 0.48) * 2
        target = (310 + 183 * rev + 256 * gas + 38 * boost + 3.2 * heat
                  + 116 * (self.grade - 1) - 460 * rich + 88 * knock)
        old = self.miss_mask
        self.miss_mask = 0
        max_pre = max_knock = 0.0
        for j, p in enumerate(self.plugs):
            bit = 1 << j
            # Small, fixed differences in cooling and electrode alignment.
            spread = ((7 * j + 3 * seed) % 17 - 8) / 8
            firing = not old & bit and not (supply and supply.cut_mask & bit)
            aim = target + 22 * spread if firing else 245 + 90 * rev
            p.temp += (aim - p.temp) * min(1.0, dt / (3.4 + 0.5 * spread))
            cold = _unit((430 - p.temp) / 155)
            hot = _unit((p.temp - 850) / 155)
            soot = cold * (0.002 + 0.040 * max(0.0, rich)) * (1.15 - 0.65 * gas)
            cleaning = _unit((p.temp - 470) / 170) * 0.009
            p.fouling = _unit(p.fouling + dt * (soot - cleaning))
            p.knock = _unit(knock * (1 + 0.15 * spread)) if firing else 0.0
            p.preignition = _unit((p.temp - 900) / 105) * gas if firing else 0.0
            max_pre, max_knock = max(max_pre, p.preignition), max(max_knock, p.knock)
            p.wear = min(1.0, p.wear + stress * (1 + 0.12 * spread)
                         * (0.00024 + 0.0026 * hot**2 + 0.004 * p.preignition))
            p.damage = min(1.0, p.damage + dt * (0.006 * p.knock**2 + 0.035 * p.preignition**2))
            risk = weak + scatter + (lead if (j + seed) % (self.count // 2) == 0 else 0)
            risk += 2.2 * max(0, p.fouling - 0.50) + 1.85 * max(0, p.wear - 0.62)
            risk += 0.5 * p.preignition + 0.55 * max(0, p.damage - 0.45)
            if (p.wear >= 1 or p.damage >= 1 or self.coil >= 1 or self.distributor >= 1
                    or (risk > 0 and _draw(self.tick, j, seed) < risk)):
                self.miss_mask |= bit
                p.misses += max(1, round(car.rpm * dt / 120))
        self._output()
        # The hottest bore limits the whole engine. Keep the original wear
        # and failure thresholds of the F8 inspection and repair system.
        if max_pre or max_knock:
            rate = dt * (max_knock**2 + 5 * max_pre**2)
            cause = "Pre-ignition" if max_pre > max_knock * 0.45 else "Detonation"
            for part, factor in (("Pistons", 0.003), ("Rings", 0.004), ("Head gasket", 0.002)):
                car.internals.damage(part, rate * factor, cause)
        level = 3 if max_pre > 0.1 else 2 if max_knock >= 0.30 else 1 if self.miss_mask else 0
        # Latch a warning through intermittent misses to avoid radio chatter.
        if level or (self.plug_wear < 0.5 and self.electrics < 0.48):
            self.warning = level

    def to_dict(self):
        return {"plugs": [asdict(p) for p in self.plugs], "grade": self.grade, "coil": self.coil,
                "distributor": self.distributor, "wiring": self.wiring, "tick": self.tick,
                "miss_mask": self.miss_mask, "warning": self.warning}

    @classmethod
    def from_dict(cls, data):
        _check(type(data) is dict and data.keys() == {
            "plugs", "grade", "coil", "distributor", "wiring", "tick", "miss_mask", "warning"
        })
        _check(type(data["plugs"]) is list)
        obj = cls(len(data["plugs"]), data["grade"])
        for name in ("coil", "distributor", "wiring"):
            _check(_number(data[name]))
            setattr(obj, name, data[name])
        for name, stop in (("tick", 10**10), ("miss_mask", 1 << obj.count), ("warning", 4)):
            _check(type(data[name]) is int and 0 <= data[name] < stop)
            setattr(obj, name, data[name])
        for j, row in enumerate(data["plugs"]):
            _check(type(row) is dict and row.keys() == set(Plug.__slots__))
            _check(_number(row["temp"], 3000))
            _check(type(row["misses"]) is int and 0 <= row["misses"] < 10**12)
            _check(all(_number(row[k]) for k in ("wear", "fouling", "damage", "knock", "preignition")))
            obj.plugs[j] = Plug(**row)
        obj._output()
        _check(obj.miss_mask == data["miss_mask"])
        return obj
