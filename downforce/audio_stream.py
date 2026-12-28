"""Keep the live sound clock independent of the renderer and 16x simulation."""

import multiprocessing as mp
from dataclasses import dataclass

import numpy as np
import pygame as pg

from .aerodynamics import Wing
from .electrical_audio import ElectricalReading
from .fuel_audio import FuelReading
from .hydraulic_audio import HydraulicReading
from .lubrication_audio import OilReading
from .sound import Motor, take_strikes
from .steering_audio import SteeringReading
from .turbo_audio import TurboReading
from .vehicle import Car


@dataclass(frozen=True, slots=True)
class _ClutchReading:
    """Detach the mixer from the mutable clutch and gearbox simulation."""

    active: bool
    temperature: float
    wear: float
    slip: float
    engagement: float
    stalled: bool
    misses: int
    grind: float
    lost: int
    shaft: float
    differential: float
    failure: str

    @classmethod
    def capture(cls, car):
        c = getattr(car, "clutch", None)
        if c is None:
            return None
        return cls(
            c.active, c.temperature, c.wear, c.slip, c.engagement, c.stalled,
            c.misses, c.grind, c.lost, c.shaft, c.differential, c.failure,
        )


@dataclass(frozen=True, slots=True)
class _IgnitionReading:
    miss_mask: int

    @classmethod
    def capture(cls, car):
        mask = getattr(getattr(car, "ignition", None), "miss_mask", 0)
        return cls(mask) if mask else None


@dataclass(frozen=True, slots=True, eq=False)
class _Reading:
    """Immutable telemetry for one car at one instant."""

    identity: int
    x: float
    y: float
    vx: float
    vy: float
    speed: float
    rpm: float
    gear: int
    _shift_time: float
    contact: bool
    wheels: tuple
    wing: Wing
    heading: float
    yaw_rate: float
    road_height: float
    turbo_reading: TurboReading | None = None
    gear_speed: float = 0.0
    SHIFT_TIME: float = Car.SHIFT_TIME
    clutch: _ClutchReading | None = None
    gear_wear: float = 0.0
    lube: OilReading | None = None
    ignition: _IgnitionReading | None = None
    delivery: FuelReading | None = None
    electrical: ElectricalReading | None = None
    hydraulics: HydraulicReading | None = None
    rack: SteeringReading | None = None

    @classmethod
    def capture(cls, c):
        return cls(
            id(c),
            c.x,
            c.y,
            c.vx,
            c.vy,
            c.speed,
            c.rpm,
            c.gear,
            c._shift_time,
            c.contact,
            c.wheels,
            c.wing,
            c.heading,
            c.yaw_rate,
            c.road_height,
            c.turbo_reading,
            c.REDLINE_SPEED[c.gear],
            c.SHIFT_TIME,
            _ClutchReading.capture(c),
            c.gear_wear,
            OilReading.capture(c),
            _IgnitionReading.capture(c),
            FuelReading.capture(c),
            ElectricalReading.capture(c),
            HydraulicReading.capture(c),
            SteeringReading.capture(c),
        )

    def __hash__(self):
        return self.identity

    def __eq__(self, other):
        return isinstance(other, _Reading) and self.identity == other.identity


class _RaceQueue:
    """Keep one extra block ready when several cars share the SDL channel."""

    def __init__(self, channel):
        self.channel = channel
        self.reserve = False
        self.spare = None

    def get_queue(self):
        # SDL only queues one sound behind the playing block. Refill it
        # first, then use spare CPU time to prepare for a burst of impacts.
        queued = self.channel.get_queue()
        if queued is None and self.spare is not None:
            self.channel.queue(self.spare)
            queued, self.spare = self.spare, None
        return self.spare if self.reserve else queued

    def queue(self, sound):
        if self.channel.get_queue() is None:
            self.channel.queue(sound)
        else:
            self.spare = sound

    def get_busy(self):
        return self.channel.get_busy()

    def stop(self):
        self.spare = None
        self.channel.stop()


def _worker(pipe, scope, gauges):
    """Own the SDL channel and refill from the latest telemetry between frames."""
    try:
        motor = Motor()
        pipe.send(motor.output is not None)
        if motor.output is None:
            return
        motor.output = _RaceQueue(motor.output)
        trace = np.frombuffer(scope, np.int16)
        live = None
        while True:
            if pipe.poll(0.002 if live else None):
                message = pipe.recv()
                if message is None:
                    break
                if message == "stop":
                    live = None
                    motor.silence()
                    trace.fill(0)
                    gauges[:] = (0.0,) * 4
                    pipe.send("stopped")
                    continue
                live = message
            elif motor.output.get_queue() is not None:
                continue
            args, kwargs, motor.levels = live
            # Solo, duels and the Sound Lab benefit from shorter latency.
            motor.output.reserve = len(kwargs.get("traffic", ())) >= 2
            # A full pack costs more to render. Leave extra time between
            # refills during fast forward, where the simulation is busiest.
            if kwargs.get("fast"):
                kwargs["block_ms"] = 100
            elif kwargs.get("traffic"):
                kwargs["block_ms"] = 60
            motor.update(*args, **kwargs)
            pressure = motor.turbo
            gauges[:] = pressure.rpm, pressure.boost, pressure.gate, pressure.flutter
            # Continuous controls repeat between messages. Impulses were
            # latched even if the SDL queue was full and must not repeat.
            kwargs["strikes"] = ()
            kwargs["breakdowns"] = ()
            scoped = any(kwargs.get(key) for key in ("bench", "pits", "crowd", "radio"))
            if scoped and motor.last_block is not None:
                samples = motor.last_block
                if samples.ndim > 1:
                    samples = samples.mean(axis=1)
                n = min(len(trace), len(samples))
                trace[:n] = samples[:n]
    except (EOFError, BrokenPipeError, ConnectionResetError):
        pass
    finally:
        pg.mixer.quit()
        pipe.close()


class LiveAudio:
    """Send compact, immutable snapshots. Offline tests still render synchronously."""

    def __init__(self, motor):
        self.levels = motor.levels
        self.team_engine = motor.team_engine
        self.local = None
        self.active = False
        ctx = mp.get_context("spawn")
        try:
            self.scope = ctx.RawArray("h", 882)
            # One locked snapshot. Reading the gauges never advances the turbo.
            self.gauges = ctx.Array("d", 4)
            self.pipe, child = ctx.Pipe()
        except (OSError, RuntimeError):
            # A minimal Linux session may lack /dev/shm or named semaphores.
            # The original mixer is still open, so it can keep synthesising.
            self.local = motor
            return
        self.worker = ctx.Process(target=_worker, args=(child, self.scope, self.gauges), daemon=True)
        # Opening two devices simultaneously fails on exclusive audio drivers.
        pg.mixer.quit()
        try:
            self.worker.start()
            child.close()
            if not self.pipe.poll(10) or not self.pipe.recv():
                self._fallback()
        except (EOFError, OSError, RuntimeError):
            self._fallback()
        finally:
            child.close()

    @property
    def output(self):
        return self.local.output if self.local else self.pipe

    @property
    def turbo(self):
        if self.local:
            return self.local.turbo
        return TurboReading(*self.gauges[:]) if self.active else TurboReading()

    @property
    def last_block(self):
        if self.local:
            return self.local.last_block
        return np.frombuffer(self.scope, np.int16).copy() if self.active else None

    def _fallback(self):
        self.close()
        self.local = Motor()
        self.local.levels = self.levels

    def update(
        self,
        car,
        gas,
        on_grass,
        rival=None,
        rival_gas=0.0,
        contact=False,
        angle=0.0,
        **kwargs,
    ):
        args = (car, gas, on_grass, rival, rival_gas, contact, angle)
        if not self.local:
            traffic = kwargs.get("traffic", ())
            kwargs["strikes"] = take_strikes(
                car, rival, traffic, kwargs.pop("departed", ())
            )
            readings = {car: _Reading.capture(car)}
            if rival is not None:
                readings[rival] = _Reading.capture(rival)
            for other, _ in traffic:
                readings[other] = _Reading.capture(other)
            options = dict(
                kwargs,
                traffic=tuple((readings[c], pedal) for c, pedal in traffic),
                strikes=tuple(
                    (readings[c] if c in readings else _Reading.capture(c), hits)
                    for c, hits in kwargs["strikes"]
                ),
            )
            for key in (
                "conditions", "engine_damage", "engines", "obstruction", "elevations", "ignitions"
            ):
                if kwargs.get(key):
                    options[key] = {
                        readings[c]: v for c, v in kwargs[key].items() if c in readings
                    }
            try:
                row = (
                    readings[car],
                    gas,
                    on_grass,
                    readings.get(rival),
                    rival_gas,
                    contact,
                    angle,
                )
                self.pipe.send((row, options, self.levels))
                self.active = True
                return
            except (EOFError, OSError):
                self._fallback()
        self.local.update(*args, **kwargs)

    def silence(self):
        if self.local:
            self.local.silence()
        elif self.active:
            self.active = False
            try:
                self.pipe.send("stop")
                if not self.pipe.poll(1.0) or self.pipe.recv() != "stopped":
                    self._fallback()
            except (EOFError, OSError):
                self._fallback()

    def close(self):
        if self.local:
            self.local.silence()
            return
        if not self.pipe.closed:
            try:
                self.pipe.send(None)
            except (EOFError, OSError):
                pass
            self.pipe.close()
        if self.worker.pid is not None:
            self.worker.join(1)
            if self.worker.is_alive():
                self.worker.terminate()
                self.worker.join()
