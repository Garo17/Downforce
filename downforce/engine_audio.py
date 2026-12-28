"""Four-stroke engine audio from timed pressure pulses and short impulse responses.

Lengths and losses are ear-tuned. The clock covers two crank revolutions
and the exhaust paths follow the firing order of the individual cylinders.
"""

from functools import lru_cache
from math import tau

import numpy as np

from .engine_specs import V12, is_1989
from .lubrication_audio import OilAudio, distress
from .turbo_audio import Turbo
from .vehicle import Car

COCKPIT_ENGINE_GAIN = 1.20

# Cylinder-indexed charge and follower tolerances. The first twelve are
# the original DF-01 values, converted from ignition to physical order.
_FILL = np.array(
    [
        1.11,
        0.96,
        1.06,
        0.94,
        0.88,
        1.03,
        1.05,
        1.10,
        0.94,
        1.04,
        0.98,
        0.87,
        0.98,
        0.89,
        1.03,
        1.11,
    ]
)
_LASH = np.array(
    [
        0.91,
        0.82,
        1.46,
        0.67,
        1.19,
        0.73,
        0.68,
        1.09,
        0.96,
        1.32,
        0.77,
        1.25,
        1.08,
        0.74,
        1.17,
        0.86,
    ]
)
HOT_GAS = 545.0  # m/s


def _response(t, spec, bank, df89_exterior=False):
    """Pressure at the outlet after one valve opens, including return waves."""
    volume = (spec.litres * 4 / spec.cylinders) ** (1 / 3)
    if bank is None:
        attack, body, length, speed, loss = 0.00011, 0.00043, spec.intake, 345, -0.69
        scale = 0.194 / length
        modes = ((395, 0.55, 0.0028), (1280, 0.37, 0.0014), (2420, 0.12, 0.0008))
        if is_1989(spec):
            # The driver's ear is close to the open trumpets. Let the larger
            # plenum answer each intake stroke below the firing frequency.
            modes = (
                (224, 0.49, 0.0035),
                (395, 0.57, 0.0026),
                (1280, 0.25, 0.0013),
                (2420, 0.14, 0.0008),
            )
    else:
        attack, body = 0.000048, 0.00031
        length, speed, loss = spec.collectors[bank], HOT_GAS, -0.54
        primary = np.mean([h for h, b in zip(spec.headers, spec.banks) if b == bank])
        reference = (0.705 + 4.16 / 6, 0.752 + 4.49 / 6)[bank % 2]
        scale = reference / (primary + length)
        modes = (
            (151 + 8 * bank, 0.26, 0.0049),
            (238 + 13 * bank, 0.36, 0.0031),
            (683 + 29 * bank, 0.31, 0.0019),
            (1530 - 42 * bank, 0.16, 0.0014),
            (3120, 0.085, 0.0007),
        )
        if is_1989(spec):
            # Broad, overlapping collector modes carry the individual bank
            # pulses. The longer V8 primaries put these lower than the V10's.
            # Shorten the high ringing so the firing note can cut through
            # without turning into a whistle at sustained full throttle.
            modes = (
                (122 + 9 * bank, 0.71 if df89_exterior else 0.57, 0.0052),
                (203 + 13 * bank, 0.47, 0.0035),
                (345 + 18 * bank, 0.38, 0.0025),
                (683 + 29 * bank, 0.24, 0.0016),
                (1530 - 42 * bank, 0.11, 0.0012),
                (3120, 0.085, 0.0007),
            )
            if df89_exterior:
                attack *= 0.65
                modes += (
                    (1760 - 55 * bank, 0.12, 0.0010),
                    (2840 + 85 * bank, 0.11, 0.00074),
                )
    # Larger chambers empty over a longer interval with a softer leading edge.
    attack *= volume
    body *= volume
    wave = np.zeros_like(t)
    for bounce in range(6):
        time = np.maximum(0.0, t - bounce * 2 * length / speed)
        # An outgoing pulse, followed by rarefaction. Higher frequencies
        # dissipate faster than the body of the pulse on each return.
        edge = attack * (1 + bounce * 0.43)
        pulse = np.exp(-time / body) - np.exp(-time / edge)
        pulse -= (
            (body - edge)
            / (0.0015 - body)
            * (np.exp(-time / 0.0015) - np.exp(-time / body))
        )
        wave += loss**bounce * pulse
    for frequency, level, decay in modes:
        wave += level * np.sin(tau * frequency * scale * t) * np.exp(-t / decay)
    # Radiation at the opening rejects steady pressure.
    tail = t * np.exp(-t / 0.001)
    wave -= tail * (wave.sum() / tail.sum())
    return wave * volume**1.2


@lru_cache(maxsize=32)
def _filters(hz, frames, spec, df89_exterior=False):
    # Include primary travel and the latest head impact at 600 rpm with
    # a receding listener. The head decays within 8 ms of the impact.
    tail = round(hz * 0.028)
    t = np.arange(round(hz * 0.022)) / hz
    size = 1 << (frames + tail - 1).bit_length()
    # A valve closing excites short, bright modes in the cylinder head.
    time = t * (spec.cylinders / (4 * spec.litres)) ** (1 / 3)
    head = (
        0.21 * np.sin(tau * 1620 * time) * np.exp(-1020 * t)
        + 0.34 * np.sin(tau * 3460 * time) * np.exp(-1540 * t)
        + 0.19 * np.sin(tau * 5120 * time) * np.exp(-2010 * t)
    )
    head[t > 0.008] = 0
    pipes = [_response(t, spec, bank, df89_exterior) for bank in range(len(spec.collectors))]
    pipes.extend((_response(t, spec, None), head))
    return size, tail, np.fft.rfft(pipes, n=size)


def _pulse(pipes, channel, position, level):
    """Split a pressure impulse between its two nearest samples."""
    n = position.astype(np.intp)
    fraction = position - n
    np.add.at(pipes, (channel, n), (1 - fraction) * level)
    np.add.at(pipes, (channel, n + 1), fraction * level)


class Engine:
    """One voice per car. All state is local to the mixer, including its RNG."""

    def __init__(self, seed, spec=V12):
        self.spec = spec
        self.atmospheric_89 = is_1989(spec)
        self.df89_exterior = False
        self.turbo = Turbo(seed, spec.turbo) if spec.turbo else None
        self.rng = np.random.default_rng(seed)
        self.fault_slot = seed % spec.cylinders
        self.fault_strokes = ()
        self.valve_loss = 0.0
        self.crank = float(self.rng.uniform(0, spec.cylinders))
        self._offsets = np.array(spec.angles) * (spec.cylinders / 720)
        if self.atmospheric_89:
            self._scavenging = np.sin(self._offsets * (tau / spec.cylinders) + 0.45)
        self._order = np.array(spec.order) - 1
        self._banks = np.array(spec.banks)
        self._travel = np.array(spec.headers) / HOT_GAS
        self._lash = _LASH[self._order]
        self.oil_seed = seed
        self.oil_audio = None
        self.rev = self.load = self.gas = self.gear = None
        self.airbox_load = None
        self.tail = None
        self.shift = self.overrun = self.blip = 0.0
        self.bang = False
        self.cuts = 0
        self.wander = 0.0
        self.pitch = None
        self.hot = False
        self.fired = 0
        self.stalled = False
        self.restart_age = 1.0

    def exhaust_1989(self, a, b):
        """Keep individual bank pulses audible even when played in mono."""
        bank = 0.80 if self.df89_exterior else 0.73
        return a * bank + b * (1 - bank)

    def _events(self, car, gas):
        # Detect changes across the audio clock, even if a simulation tick
        # that opened the clutch fell between two queued mixer blocks.
        limit = self.spec.redline
        if self.gear is not None and self.gear != car.gear:
            self.shift = getattr(car, "SHIFT_TIME", Car.SHIFT_TIME)
            if self.gear > 0 and car.gear > 0:
                if car.gear < self.gear and max(self.rev, car.rpm) > 0.285 * limit:
                    self.blip = self.shift
                elif self.rev > 0.65 * limit and self.gas > 0.42:
                    self.bang = True
        if gas > 0.55:
            self.hot = True
            self.overrun = 0
        if self.hot and gas < 0.15:
            if car.rpm > 0.505 * limit and self.shift == 0:
                self.overrun = 0.38
            self.hot = False
        self.gear, self.gas = car.gear, gas

    def _pulses(self, crank, rpm, gas, t, hz, damage, pitch, spark=None, *, miss_mask=0):
        """Place fractional firings in the audio block and return the pressure."""
        spec = self.spec
        banks = len(spec.collectors)
        size, tail, filters = _filters(hz, len(t), spec, self.df89_exterior)
        if self.tail is None:
            self.tail = np.zeros((banks + 2, tail))
        # Keep phase in mean firing intervals. Crossings lie at the actual
        # crank angles, which can be uneven and may span several whole cycles.
        count_per_cycle = spec.cylinders
        start = self._offsets.searchsorted(self.crank, side="right")
        cycles, end = divmod(crank[-1], count_per_cycle)
        stop = int(cycles) * count_per_cycle + self._offsets.searchsorted(
            end, side="right"
        )
        turn, slots = np.divmod(np.arange(start, stop), count_per_cycle)
        events = turn * count_per_cycle + self._offsets[slots]
        cylinders = self._order[slots]
        count = len(events)
        i = np.searchsorted(crank, events)
        where = i - (crank[i] - events) * (120 * hz / count_per_cycle) / (
            rpm[i] * pitch[i]
        )
        if self.oil_audio is not None:
            self.oil_audio.strokes = where[slots == self.oil_audio.slot]
        # This pressure scatter is much larger with the butterflies closed.
        jitter, fill, cut, pop = self.rng.random((4, count))
        load = gas[i]
        variation = (1 - load) ** 2
        when = where + hz * (
            self._travel[cylinders] + (jitter - 0.5) * (0.000088 + 0.00027 * variation)
        )
        intensity = _FILL[cylinders] * (1 + (fill - 0.5) * (0.25 + 0.87 * variation))
        if self.atmospheric_89:
            # At wide throttle the individual charges excite the collectors
            # unevenly. Vary pressure on actual firing strokes, so the growl
            # follows engine speed, misfires, the shift cut and the limiter.
            intensity *= 1 + load * (0.28 * (fill - 0.5) + 1.48 * (_FILL[cylinders] - 1))
            when += hz * (jitter - 0.5) * 0.000082 * load
        # At idle the charge can be poor enough for alternate cycles to
        # catch unevenly. Unburnt fuel can light in the collector on a lift.
        idle = np.clip((spec.idle + 1600 - rpm[i]) / 1600, 0, 1) * variation
        intensity *= 1 + idle * (0.35 - 1.1 * (cut < 0.26))
        # Above the torque cut-off, drop clusters of ignitions. The acoustic
        # effect doesn't feed back into the simulated drivetrain.
        hard_cut = (
            (rpm[i] > spec.redline * 0.988)
            & (load > 0.6)
            & (np.mod(t[i] + self.cuts, 0.069) < 0.027)
        )
        weak = (cut < max(0.0, damage - 0.2) * 0.52) | hard_cut
        exhaust = (0.53 + 0.60 * load) * intensity * np.where(weak, 0.07, 1)
        # A few uneven afterfires as a hot engine runs down.
        exhaust += (t[i] < self.overrun) * (pop < 0.022) * (1.0 + 1.6 * fill)
        # One crankpin supplies the timing for the bearing, follower and port.
        affected = slots == self.fault_slot
        self.fault_strokes = where[affected]
        if self.valve_loss:
            exhaust[affected] *= 1 - self.valve_loss
        # Gate combustion in physical cylinder order and leave the crank,
        # induction and valve impacts on their existing strokes.
        lit = (miss_mask & (1 << cylinders)) == 0 if miss_mask else None
        if spark is not None:
            # Individual cylinders light on their own firing strokes. A
            # cold cylinder can miss its first stroke as the charge builds.
            catching = spark[i] > (slots + 0.45 * jitter) / spec.cylinders
            lit = catching if lit is None else catching & lit
        if lit is not None:
            exhaust *= lit
            self.fired += int(lit.sum())
        else:
            self.fired += count
        intake = (0.10 + 0.81 * load**1.5) * intensity
        pipes = np.zeros((banks + 2, size))
        outlets = self._banks[cylinders]
        if self.atmospheric_89:
            # The near row of trumpets is louder at the roll hoop. A quick
            # opening draws a short bark before the airbox pressure settles.
            # Sample the change on each real stroke, including rev matching.
            if self.airbox_load is None:
                self.airbox_load = gas[0]
            opening = np.maximum(0, load - self.airbox_load) * np.exp(-t[i] / 0.085)
            self.airbox_load += (gas.mean() - self.airbox_load) * (
                1 - np.exp(-len(t) / (0.085 * hz))
            )
            intake *= (1.13 - 0.26 * outlets) * (1 + 0.70 * opening)
            exhaust *= 1 + 0.25 * opening
            # Uneven scavenging over the two crank turns puts a growl under
            # the firing note. Back off the steady tone as the ports open.
            drive = load**2
            cycle = self._scavenging[slots]
            intake *= 1 + drive * (0.25 * cycle - 0.08)
            exhaust *= 1 + drive * (0.30 * cycle - 0.21)
            # Steepen each loaded pressure front with a short dip and
            # rebound. The three taps sum to zero and travel down the same
            # primary, so a cut spark can't produce a separate rasp.
            edge = exhaust * drive * (0.41 + 0.42 * pop) * (1 + 0.55 * opening)
            delay = hz * (0.000135 + 0.00006 * fill)
            _pulse(pipes, outlets, when + delay, -2 * edge)
            _pulse(pipes, outlets, when + 2 * delay, edge)
            exhaust += edge
        _pulse(pipes, outlets, when, exhaust)
        _pulse(pipes, banks, where + hz * 0.0006, intake)
        # At each firing two other cylinders are near the end of their
        # inlet and exhaust strokes. The valve seats transmit through metal
        # even if that cylinder misfires. Keep the delays in crank degrees.
        interval = 10 * hz / (rpm[i] * pitch[i])  # time for 60 crank degrees
        seat = (0.40 + 0.65 * rpm[i] / spec.redline) * (0.68 + 0.64 * jitter)
        inlet = seat * self._lash[slots - count_per_cycle // 2]
        outlet = seat * self._lash[(slots + 2) % count_per_cycle] * 0.63
        _pulse(pipes, banks + 1, where + 0.18 * interval, inlet)
        _pulse(pipes, banks + 1, where + 0.71 * interval, outlet)
        if self.bang:
            # Several pressure peaks from one pocket of fuel, through the
            # collector response rather than a burst of white noise.
            peaks = np.array([0.004, 0.0044, 0.0047, 0.006, 0.0098, 0.013])
            pipes[0, (hz * peaks).astype(int)] += [2.0, 1.5, 0.58, 1.45, 0.67, 0.32]
            self.bang = False
        # A turbulent component at the valves excites the very same pipes.
        turbulence = self.rng.standard_normal((banks + 1, len(t)))
        flow = 0.008 + 0.024 * gas
        if self.atmospheric_89:
            # Let induction rush and exhaust rasp build with mass flow. Run
            # them through the same pipes and return waves as the cylinders.
            flow += 0.016 * gas * rpm / spec.redline
        pipes[:-1, : len(t)] += turbulence * (flow * (hz / 44100) ** -0.5)
        response = np.fft.irfft(np.fft.rfft(pipes) * filters)
        response[:, : self.tail.shape[1]] += self.tail
        self.tail[:] = response[:, len(t) : len(t) + self.tail.shape[1]]
        return self._outlets(response[:, : len(t)])

    @staticmethod
    def _outlets(out):
        # One common outlet for each straight engine. Combine the two
        # cranks of the H16 by side only after all four pipes have rung.
        banks = len(out) - 2
        if banks == 1:
            mono = out[0] * 0.68
            return np.stack((mono, mono, out[-2], out[-1]))
        if banks == 4:
            out[2:4] += out[:2]
            return out[2:]
        return out

    def _stall(self, frames):
        """Let the last valve strokes ring out without firing at the RPM floor."""
        self.stalled = True
        self.oil_audio = None
        self.rev = self.load = self.gas = self.restart_age = 0.0
        self.shift = self.blip = self.overrun = self.wander = 0.0
        self.hot = self.bang = False
        self.gear = None
        self.fault_strokes = ()
        if self.turbo is not None:
            self.turbo.reset()
            self.turbo.reading = self.turbo.snapshot()
            self.turbo.stems = (np.zeros(frames),) * 4
        out = np.zeros((len(self.spec.collectors) + 2, frames))
        if self.tail is not None:
            n = min(frames, self.tail.shape[1])
            out[:, :n] = self.tail[:, :n]
            self.tail = self.tail[:, n:] if n < self.tail.shape[1] else None
        return self._outlets(out)

    def render(self, car, gas, frames, hz, damage=0.0, pitch=1.0, *, spark=None):
        """Return two exhaust banks, induction and mechanics on one timebase."""
        clutch = getattr(car, "clutch", None)
        oil = getattr(car, "lube", None)
        if (oil and oil.failure) or (clutch is not None and (clutch.stalled or clutch.failure)):
            return self._stall(frames)
        knock, pump = distress(oil)
        if self.oil_audio is None and (knock or pump):
            self.oil_audio = OilAudio(self.oil_seed, self.spec)
        if self.stalled:
            self.stalled = False
            self.tail = None
        spec = self.spec
        t = np.arange(frames) / hz
        dt = frames / hz
        self._events(car, gas)
        if self.rev is None:
            self.rev, self.load = float(car.rpm), gas
        self.shift = max(self.shift, car._shift_time)
        blip = 0.82 if self.atmospheric_89 else 0.59
        target = np.where(t < self.blip, blip, np.where(t < self.shift, gas * 0.04, gas))
        # Moving butterfly with a short attack and slightly longer release.
        load = target + (self.load - target) * np.exp(-t / 0.014)
        if 0 < self.shift < dt or 0 < self.blip < dt:
            for n in np.flatnonzero(np.diff(target)) + 1:
                load[n:] = target[n] + (load[n - 1] - target[n]) * np.exp(
                    -t[: frames - n] / 0.010
                )
        rpm = np.linspace(self.rev, float(car.rpm), frames)
        self.rev, self.load = float(car.rpm), float(load[-1])
        # Uneven combustion at idle, small torsional fluctuations under load.
        wobble = 0.62 * self.wander + self.rng.normal() * 0.74
        rpm += np.linspace(self.wander, wobble, frames) * (
            16 + np.maximum(0, spec.idle + 1400 - rpm) * 0.055
        )
        self.wander = wobble
        rpm = np.clip(rpm, 600, 18000)
        ratio = np.linspace(self.pitch or pitch, pitch, frames)
        self.pitch = pitch
        turns = np.cumsum(rpm * ratio) / (120 * hz / spec.cylinders)
        crank = self.crank + turns
        miss_mask = getattr(getattr(car, "ignition", None), "miss_mask", 0)
        miss_mask |= getattr(getattr(car, "delivery", None), "cut_mask", 0)
        left, right, intake, followers = self._pulses(
            crank, rpm, load, t, hz, damage, ratio, spark, miss_mask=miss_mask
        )
        self.crank = float(crank[-1] % spec.cylinders)
        self.cuts = (self.cuts + dt) % 0.069

        # The timing drive runs even with the transmission in neutral.
        phase = crank * (2 * tau / spec.cylinders)
        timing = np.sin(spec.teeth * phase + 0.53 * np.sin(phase * 0.5))
        first, second, third = spec.harmonics
        if self.atmospheric_89:
            # Bring out the rotating assembly and the individual valve
            # strikes without raising the constant timing gear whistle.
            first *= 1.95 if spec.cylinders == 10 else 1.26
            second *= 1.18
            followers *= 1.8 if self.df89_exterior else 1.16
        case = (
            first * np.sin(phase)
            + second * np.sin(phase * 2 + 0.8)
            + third * np.sin(phase * 3 + 1.5)
        ) * (0.32 + 0.39 * load)
        case += 0.50 * followers + timing * (0.020 + 0.027 * rpm / spec.redline)
        if self.oil_audio is not None and not self.oil_audio.mix(
            case, phase, load, ratio, hz, knock, pump
        ):
            self.oil_audio = None
        if len(spec.collectors) == 4:
            # The two crankshafts also drive a common gear train.
            case += (0.09 + 0.15 * load) * np.sin(28 * phase + 0.64 * np.sin(4 * phase))
        if self.turbo is not None:
            outlet, inlet = self.turbo.render(
                rpm / spec.redline, load, damage, ratio, crank, hz, getattr(car, "turbo_reading", None)
            )
            left, right, intake = left * outlet, right * outlet, intake * inlet
        if self.restart_age < 0.12:
            # Brief starter pinion whirr and uneven catch. Advance on the
            # audio clock so repeated worker snapshots never restart the cue.
            age = self.restart_age + t
            self.restart_age += dt
            gate = np.clip((age - 0.019) / 0.085, 0, 1)
            catch = gate * (1 + (1 - gate) * 0.78 * np.sin(tau * 31 * age))
            starter = tau * pitch * (225 * age + 1550 * age**2)
            whirr = np.sin(starter) + 0.45 * np.sin(2 * starter + np.sin(phase))
            case = case * gate + 0.17 * whirr * (1 - gate) * np.minimum(1, age / 0.005)
            left, right, intake = left * catch, right * catch, intake * gate
        for name in ("shift", "blip", "overrun"):
            setattr(self, name, max(0, getattr(self, name) - dt))
        return left, right, intake, case
