"""Elastic monocoques for the bench and the 120 Hz car model.

Game calibrations. The additional coordinate is front minus rear roll in
radians. The axle roll moments drive it in Nm. Rig readings use degrees.
"""

from copy import copy
from dataclasses import asdict, dataclass
from math import degrees, isfinite, pi, radians, sqrt

from .suspension import SuspensionState, factory

ZONES = ("Front bulkhead", "Cockpit", "Rear bulkhead")
FAULTS = ("loose rivets", "bond separation", "matrix cracks", "delamination")
# Nominal Nm per degree, proof torque (Nm), fatigue exponent and damping ratio.
PROFILES = (
    (2700, 4550, 3.1, 0.34),
    (4350, 5200, 3.5, 0.30),
    (5100, 5400, 3.8, 0.38),
    (9900, 7200, 4.6, 0.23),
)
# Stress concentration factors at front, cockpit and engine mounts.
SECTIONS = ((1.12, 0.99, 1.05), (1.02, 1.13, 1.06),
            (1.04, 1.08, 1.12), (1.09, 1.02, 1.14))
SHARE = 1.03 / 2.45
HALF = 0.72


def _limit(value, bound):
    return max(-bound, min(bound, value))


@dataclass(frozen=True)
class Shell:
    material: int
    new: int
    proof: int
    exponent: float
    damping: float
    condition: int

    @classmethod
    def from_build(cls, build):
        if build is None:
            return cls(0, 2500, 4300, 3.1, 0.34, 1000)
        material, skin = divmod(build.recipe, 3)
        rate, proof, exponent, damping = PROFILES[material]
        # Use the signed impact test after removing the existing wear penalty.
        load = build.transfer - (1000 - build.condition) // 50
        factor = (0.80, 1.0, 1.22)[skin]
        nominal = (99, 96, 89, 87)[material] + (14, 0, -11)[skin]
        quality = 1 + (nominal - load) / 100
        return cls(material, round(rate * factor * quality), round(proof * factor * quality),
                   exponent, damping, build.condition)

    def stiffness(self, loss=0):
        wear = min(1, (1000 - self.condition + loss) / 1000)
        # Bond and matrix damage soften rapidly near the withdrawal limit.
        return round(self.new * (1 - 0.32 * wear - (0.13 + self.material * 0.08) * wear**2))

    def stress(self, torque, fore=0.0, side=0.0, loss=0):
        proof = self.proof * (0.5 + 0.5 * self.stiffness(loss) / self.new)
        a, b, c = SECTIONS[self.material]
        shear = abs(torque)
        return ((a * shear + max(0, -fore) * 930 + 230 * abs(side)) / proof,
                (b * shear + 405 * abs(fore) + 530 * abs(side)) / proof,
                (c * shear + max(0, fore) * 1130 + 270 * abs(side)) / proof)

    def fatigue(self, stress, cycles):
        # Loss in thousandths. Limit overload above proof, where the separate
        # strike model accounts for crushing and other permanent damage.
        return cycles * 0.19 * min(1.5, stress) ** self.exponent


@dataclass(frozen=True)
class Reading:
    name: str
    material: int
    standard: bool
    stiffness: int
    new: int
    twist: float
    stress: tuple
    condition: int
    projected: int
    finding: str
    advice: str
    peak: float


def bench(c, seat, torque, cycles):
    """Non-destructive virtual load sweep on a copy of the registered build."""
    if (type(seat) is not int or seat not in (0, 1) or type(torque) is not int
            or abs(torque) > 6000 or type(cycles) is not int or not 0 <= cycles <= 10000):
        raise ValueError("Invalid torsion test.")
    lab = c.materials
    tub = lab.fitted[seat]
    spec = Shell.from_build(lab.effect(seat))
    name = lab.samples[tub.recipe].name if tub else "Standard chassis"
    rate = spec.stiffness()
    stress = spec.stress(torque)
    # Extrapolate in blocks so a softening panel carries more local stress.
    loss = 0.0
    for start in range(0, cycles, 250):
        loss += spec.fatigue(max(spec.stress(torque, loss=loss)), min(250, cycles - start))
        if loss >= spec.condition:
            break
    projected = max(0, spec.condition - round(loss))
    finding = "No structural defects detected"
    if tub and tub.condition < 800:
        finding = f"{ZONES[tub.zone]} / {FAULTS[spec.material]}"
    if not tub:
        advice = "Reference only. Build a tub to run dynamic flex on track."
    elif tub.condition < 600:
        advice = ("Order a replacement before the next race." if tub.repaired
                  else "Repair in Materials before the next race.")
    elif max(stress) >= 1:
        advice = "Above proof load. Reduce torque or reinforce the panel."
    elif projected < 300:
        advice = "Below 30% after this test. Consider a stronger lay-up."
    elif tub.condition < 800:
        advice = "Check the mounts and monitor stiffness after each race."
    else:
        advice = "Within the test envelope. Check again after a heavy impact."
    return Reading(name, spec.material, not tub, rate, spec.new, torque / rate, stress,
                   spec.condition, projected, finding, advice, tub.peak if tub else 0.0)


@dataclass
class Motion:
    angle: float = 0.0  # radians
    velocity: float = 0.0  # rad/s
    fore: float = 0.0  # mm, positive under acceleration
    side: float = 0.0  # mm
    torque: float = 0.0
    peak: float = 0.0  # degrees
    fatigue: float = 0.0
    shock: float = 0.0
    front: float = 0.0  # section maxima, fraction of proof
    centre: float = 0.0
    rear: float = 0.0
    warning: int = 0


class Flex:
    """One torsion mode coupled to two sprung axle centres and body roll."""

    def __init__(self, build):
        self.shell = Shell.from_build(build)
        self.state = Motion()
        self.stock = SuspensionState(factory())

    @property
    def loss(self):
        return min(1000, self.state.fatigue + self.state.shock)

    @property
    def stiffness(self):
        return self.shell.stiffness(self.loss)

    @property
    def remaining(self):
        return max(0, self.shell.condition - self.loss)

    @property
    def stress(self):
        state = self.state
        return state.front, state.centre, state.rear

    @property
    def twist(self):
        return degrees(self.state.angle)

    @property
    def distress(self):
        return max(0, min(1, (500 - self.remaining) / 300), min(1, abs(self.twist) - 0.55))

    def integrate(self, dt, torque):
        # Backward Euler for the stiff elastic mode. Spring reactions use
        # the previous end velocities, so a kerb can excite a damped ring-down.
        s = self.state
        rate = self.stiffness * 180 / pi  # Nm/degree to Nm/radian
        inertia = 34.0
        damping = 2 * self.shell.damping * sqrt(inertia * rate)
        torque = _limit(torque, 16000)
        s.velocity = _limit((inertia * s.velocity + dt * (torque - rate * s.angle))
                            / (inertia + dt * (damping + dt * rate)), 9.0)
        s.angle = _limit(s.angle + dt * s.velocity, radians(5))
        s.peak = max(s.peak, abs(self.twist))
        s.torque = torque

    def observe(self, dt, long_g, lat_g, downforce, previous):
        s = self.state
        # Bulkhead displacement lags load application. Downforce adds to
        # vertical bending, but lateral and longitudinal motion retain sign.
        compliance = 3400 / self.stiffness
        response = min(1, dt * 24)
        s.fore += (_limit(long_g * 1.6 * compliance, 12) - s.fore) * response
        s.side += (_limit(lat_g * 2.1 * compliance, 12) - s.side) * response
        stress = self.shell.stress(abs(s.torque) + 0.09 * downforce, long_g, lat_g, self.loss)
        s.front = min(10, max(s.front, stress[0]))
        s.centre = min(10, max(s.centre, stress[1]))
        s.rear = min(10, max(s.rear, stress[2]))
        # A full reversal pair travels four times the amplitude. Add a
        # small dwell term for sustained cornering and braking loads.
        cycles = abs(s.torque - previous) / max(800, 4 * abs(s.torque)) + 0.45 * dt
        s.fatigue = min(1000, s.fatigue + self.shell.fatigue(max(stress), cycles))

    def strike(self, end, severity):
        s = self.state
        load = min(3, severity * 5300 / self.shell.proof)
        field = {"front": "front", "side": "centre", "rear": "rear"}[end]
        setattr(s, field, max(getattr(s, field), load))
        s.shock = min(1000, s.shock + 300 * load**1.35)

    def record(self, custom):
        return {"state": asdict(self.state), "platform": None if custom else self.stock.to_dict()}

    def restored(self, data, custom):
        if (type(data) is not dict or data.keys() != {"state", "platform"}
                or type(data["state"]) is not dict or data["state"].keys() != Motion.__dataclass_fields__.keys()
                or (data["platform"] is None) != bool(custom)):
            raise ValueError("Invalid chassis motion.")
        state = Motion(**data["state"])
        bounds = {"angle": radians(5), "velocity": 9, "fore": 12, "side": 12, "torque": 16000,
                  "peak": 5, "fatigue": 1000, "shock": 1000, "front": 10, "centre": 10, "rear": 10,
                  "warning": 2}
        for name, value in asdict(state).items():
            if (type(value) not in (int, float) or not isfinite(value) or abs(value) > bounds[name]
                    or (name not in ("angle", "velocity", "fore", "side", "torque") and value < 0)):
                raise ValueError("Invalid chassis motion.")
        if type(state.warning) is not int or state.peak < abs(degrees(state.angle)):
            raise ValueError("Invalid chassis peak.")
        new = copy(self)
        new.state = state
        new.stock = SuspensionState(self.stock.setup)
        if not custom:
            new.stock.restore(data["platform"])
        return new
