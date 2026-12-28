"""Real-time car, pit, weather and circuit sounds."""

from dataclasses import replace
from math import cos, hypot, sin
from types import SimpleNamespace

import numpy as np
import pygame as pg

from .acoustics import listen
from .air_audio import Airflow, wake_strength
from .circuit_audio import LAYERS as CIRCUIT_LAYERS
from .circuit_audio import Reflections, Travel, distance
from .contact_data import Strike
from .crash_audio import Crashes
from .crowd_audio import LAYERS as CROWD_LAYERS
from .crowd_audio import CrowdAudio
from .distant_audio import DistantCar, DistantEngines
from .drivetrain_audio import Transmission
from .electrical_audio import ElectricalAudio
from .engine_audio import COCKPIT_ENGINE_GAIN, Engine
from .engine_specs import V12, is_1989, rpm_for
from .failure_audio import HEALTHY, Breakdowns, Symptoms, WearAudio
from .failure_audio import LAYERS as FAILURE_LAYERS
from .fuel_audio import FuelPumpAudio
from .helicopter_audio import RotorAudio
from .hydraulic_audio import HydraulicAudio
from .ignition_audio import LAYERS as IGNITION_LAYERS
from .ignition_audio import Ignition
from .mic_transition import MicTransition
from .pit_audio import LAYERS as PIT_LAYERS
from .pit_audio import PitAudio
from .radio_audio import LAYERS as RADIO_LAYERS
from .radio_audio import RadioAudio
from .road_audio import Chassis
from .steering_audio import SteeringAudio
from .turbo_audio import LAYERS as TURBO_LAYERS
from .turbo_audio import TurboReading
from .tyre_audio import LAYERS as TYRE_LAYERS
from .vehicle import Car
from .wet_audio import LAYERS as WEATHER_LAYERS
from .wet_audio import WetAudio
from .wheel_data import Condition, Wheel

# Relative pressure from exhaust, intake, engine block and transaxle.
_MICS = {
    "chase": (1.0, 0.29, 0.24, 0.66),
    "cockpit": (0.61, 0.55, 0.38, 1.0),
    "broadcast": (0.88, 0.37, 0.23, 0.53),
    "trackside": (1.06, 0.25, 0.12, 0.32),
}


def _df89_mic(mic, source, listener):
    """Pressure at the 1989 cars' open pipes, airbox and valve gear."""
    if mic == "chase":
        return 0.91, 0.30, 0.38, 0.61
    if mic == "broadcast":
        return 0.89, 0.38, 0.37, 0.51
    if listener is None or listener.station is None:
        return 1.15, 0.33, 0.26, 0.32
    # The lens follows the car, but the microphone stays put. Project
    # the two rearward-facing outlets onto the actual line of sight.
    x, y, dz = listener.station
    dx, dy = source.x - x, source.y - y
    rear = (dx * cos(source.heading) + dy * sin(source.heading)) / max(2, hypot(dx, dy, dz))
    return 1.78 + 0.80 * rear, 0.51 - 0.22 * rear, 0.52, 0.32


def _levels_1989(levels, mic):
    """Trim airflow before it masks the induction pulses, retaining the user's faders."""
    onboard = mic == "cockpit"
    return dict(
        levels,
        wind=levels["wind"] * (0.61 if onboard else 0.84),
        aero=levels["aero"] * (0.62 if onboard else 0.85),
        buffeting=levels["buffeting"] * 0.80,
        cockpit=levels["cockpit"] * 0.74,
        tyres=levels["tyres"] * 1.22,
        brakes=levels["brakes"] * 1.32,
        suspension=levels["suspension"] * 1.12,
        clutch=levels["clutch"] * 1.17,
        differential=levels["differential"] * 1.15,
    )


def _position_1989(position, mic, station, car, source):
    """Set the perspective trim before the voice ramps its panning gains."""
    left, right, pitch = position
    if station is not None:
        # At the rail every car passes the same microphone. Its distance
        # from the camera's subject has no bearing on its sound pressure.
        gain = 0.92 + 0.48 * max(0.0, 1 - hypot(left, right)) ** 2
    else:
        if mic == "cockpit":
            # Retain the throttle pick-up out of a slow corner. Leave more
            # headroom as speed, wing noise and helmet buffeting build.
            gain = 0.92 - 0.15 * min(1.0, abs(car.speed) / 80) ** 2
        else:
            gain = 0.81 if mic == "chase" else 0.86
        if source is not car and mic != "broadcast":
            gain *= 0.54
    return left * gain, right * gain, pitch


class _Voice:
    def __init__(self, seed, spec=V12):
        self.seed = seed
        self.engine = Engine(seed, spec)
        self.ignition = Ignition(seed)
        self.wear = None
        self.reference_gain = 0.0
        self.previous = None
        self.fuel_pump = None
        self.charging = None
        self.hydraulic_audio = None
        self.steering_audio = None
        self.transmission = Transmission(seed)
        self.chassis = Chassis(seed)
        self.air = Airflow(seed)
        self.level = None
        self.exterior = None
        self.pan = None
        self.travel = None
        self.history = np.zeros(8)

    def fit(self, spec):
        # Keep the transmission, chassis and pan history. The workshop can
        # change the exhaust geometry while the engine is under load.
        if spec != self.engine.spec:
            turbo = self.engine.turbo
            if (
                turbo and spec.turbo
                and turbo.spec.name == spec.turbo.name
                and replace(self.engine.spec, turbo=spec.turbo) == spec
            ):
                self.engine.spec = spec
                turbo.configure(spec.turbo)
                return
            self.previous = self.engine if self.engine.rev is not None else None
            self.engine = Engine(self.seed, spec)

    def _engine(
        self,
        car,
        gas,
        damage,
        mic,
        levels,
        position,
        frames,
        hz,
        stereo,
        wheels,
        condition,
        bench,
        drivetrain,
        turbo_only,
        switch,
        failure_test,
        failure_reference,
    ):
        left, right, pitch = position
        # Lab sweeps and the matched-speed hold already supply crank rpm.
        # On track the tachometer and the tyre solver keep their own units.
        delivery = getattr(car, "delivery", None)
        source = car if bench else SimpleNamespace(
            rpm=rpm_for(self.engine.spec, car.rpm), gear=car.gear, _shift_time=car._shift_time,
            clutch=getattr(car, "clutch", None),
            lube=getattr(car, "lube", None),
            ignition=getattr(car, "ignition", None),
            delivery=delivery,
            SHIFT_TIME=getattr(car, "SHIFT_TIME", Car.SHIFT_TIME),
            turbo_reading=car.turbo_reading,
        )
        faults = failure_test
        if faults is None:
            faults = HEALTHY if bench or switch else Symptoms.live(damage, condition)
        self.engine.valve_loss = min(1.0, faults.valves**2 * levels["internals"])
        self.engine.df89_exterior = self.exterior is not None
        layers, effects, running = self.ignition.render(
            self.engine, source, gas, switch, levels, mic, frames, hz, damage, pitch, bench
        )
        turbo = self.engine.turbo
        air = turbo.mix(levels, mic) if turbo else None
        if self.previous is not None:
            old = self.previous
            state = SimpleNamespace(
                rpm=old.rev, gear=old.gear, _shift_time=0.0, delivery=delivery
            )
            n = min(frames, round(hz * 0.012))
            fade = np.linspace(0, 1, n)
            before = old.render(state, old.gas, n, hz, damage, pitch)
            for layer, prior in zip(layers, before, strict=True):
                layer[:n] = prior + fade * (layer[:n] - prior)
            if old.turbo or turbo:
                if air is None:
                    air = np.zeros((2, frames))
                old_air = old.turbo.mix(levels, mic) if old.turbo else np.zeros((2, n))
                for channel, prior in zip(air, old_air, strict=True):
                    channel[:n] = prior + fade * (channel[:n] - prior)
            self.previous = None
        a, b, intake, case = layers
        # The banks have different pipe lengths. Keep both audible on either
        # side of the car, with the nearer outlet louder at a close mic.
        exhaust, induction, mechanics, transaxle = self.exterior or _MICS[mic]
        if self.engine.atmospheric_89 and not bench and mic == "cockpit":
            exhaust, induction, mechanics, transaxle = 0.73, 0.47, 0.44, 0.93
        if mic == "cockpit":
            exhaust *= COCKPIT_ENGINE_GAIN
            induction *= COCKPIT_ENGINE_GAIN
            mechanics *= COCKPIT_ENGINE_GAIN
        if bench and drivetrain:
            exhaust = induction = 0.0
        if bench and turbo_only:
            exhaust = induction = mechanics = 0.0
        level = (
            exhaust * levels["exhaust"],
            induction * levels["intake"],
            mechanics * levels["mechanics"],
            transaxle * levels["gearbox"],
            transaxle * levels["clutch"],
            transaxle * levels["differential"],
        )
        if self.level is not None and self.level != level:
            gains = np.linspace(self.level, level, frames).T
        else:
            gains = level
        self.level = level
        exhaust, induction, mechanics, gearbox, clutch, differential = gains
        if self.engine.atmospheric_89 and not bench:
            pipes = self.engine.exhaust_1989(a, b)
        else:
            pipes = a * 0.67 + b * 0.33
        mono = pipes * exhaust + intake * induction + case * mechanics
        if not bench or drivetrain:
            gears, plates, axle = self.transmission.render(
                car, gas, wheels, condition, pitch, frames, hz
            )
            mono += gears * gearbox + plates * clutch + axle * differential
        if air is not None:
            mono += 0.5 * (air[0] + air[1])
        if self.fuel_pump is None and delivery is not None and delivery.running:
            self.fuel_pump = FuelPumpAudio(self.seed)
        if self.fuel_pump is not None:
            pump = self.fuel_pump.render(delivery, gas, frames, hz, pitch)
            mono += pump * mechanics * (1.15 if mic == "cockpit" else 0.50)
            if self.fuel_pump.level == 0:
                self.fuel_pump = None
        electrical = getattr(car, "electrical", None)
        if electrical is not None and self.charging is None:
            self.charging = ElectricalAudio(self.seed)
        if self.charging is not None:
            mono += self.charging.render(electrical, frames, hz, pitch) * mechanics
            if electrical is None:
                self.charging = None
        hydraulics = getattr(car, "hydraulics", None)
        if hydraulics is not None and self.hydraulic_audio is None:
            self.hydraulic_audio = HydraulicAudio(self.seed)
        if self.hydraulic_audio is not None:
            mono += self.hydraulic_audio.render(hydraulics, frames, hz, pitch) * mechanics
            if hydraulics is None:
                self.hydraulic_audio = None
        rack = getattr(car, "rack", None)
        if rack is not None and self.steering_audio is None:
            self.steering_audio = SteeringAudio(self.seed)
        if self.steering_audio is not None:
            steering = self.steering_audio.render(rack, frames, hz, pitch)
            mono += steering * mechanics * (1.25 if mic == "cockpit" else 0.42)
            if rack is None:
                self.steering_audio = None
        # Distant engines lose the sharp edges of the pressure wave first.
        # Fade the filter in with distance instead of changing it at a cut.
        signal = np.concatenate((self.history, mono))
        self.history[:] = signal[-8:]
        if mic == "trackside":
            loss = min(0.95, max(0, 1 - (left + right) * 0.56))
            if self.exterior:
                # Equal-power panning must not darken a close pass. The
                # treble starts to roll off as the car clears the rail.
                loss = min(0.95, max(0, 1 - 1.14 * hypot(left, right)) ** 2)
            mono += loss * (np.convolve(signal, np.full(9, 1 / 9), mode="valid") - mono)
        width = (a - b) * (0.16 * exhaust) if stereo else 0.0
        if stereo and air is not None:
            width += 0.5 * (air[0] - air[1])
        if stereo and (not bench or drivetrain):
            # The selector sits beside the driver and the final drive behind.
            width += 0.13 * gearbox * gears - 0.09 * differential * axle
        if switch is not None:
            mono = mono * running + effects
            width = width * running + 0.11 * effects
        if failure_test is not None:
            gain = 0.28 if failure_reference and not faults.seized else 0.0
            fade = np.linspace(self.reference_gain, gain, frames)
            self.reference_gain = gain
            mono = mono * fade
            width = width * fade
        if faults != HEALTHY and not faults.seized and not self.engine.stalled:
            if self.wear is None:
                self.wear = WearAudio(self.seed)
            a, b = self.wear.render(
                self.engine, car, gas, faults, levels, mic, stereo, frames, hz, pitch
            )
            return mono + width + a, mono - width + b
        self.wear = None
        return mono + width, mono - width

    def render(
        self,
        car,
        gas,
        damage,
        mic,
        levels,
        position,
        frames,
        hz,
        stereo,
        condition,
        on_grass,
        bench,
        chassis,
        drivetrain,
        airflow,
        wake,
        turbo_only=False,
        metres=None,
        shadow=0.0,
        switch=None,
        failure_test=None,
        failure_reference=False,
    ):
        left, right, pitch = position
        a = b = 0.0
        wheels = car.wheels
        if not bench or not (chassis or airflow):
            a, b = self._engine(
                car,
                gas,
                damage,
                mic,
                levels,
                position,
                frames,
                hz,
                stereo,
                wheels,
                condition,
                bench,
                drivetrain,
                turbo_only,
                switch,
                failure_test,
                failure_reference,
            )
        if not bench or chassis:
            if not wheels:
                # Stationary grid, just-restored save or externally supplied pose.
                wheels = (Wheel(speed=car.speed, grass=on_grass),) * 4
            road_l, road_r = self.chassis.render(
                wheels,
                condition,
                levels,
                mic,
                pitch,
                frames,
                hz,
                stereo,
                surface_hiss=bench,
            )
            a, b = a + road_l, b + road_r
        if not bench or airflow:
            if switch is not None:
                levels = dict(levels, cockpit=0.0)
            wind_l, wind_r = self.air.render(
                car, wheels, condition, wake, mic, levels, pitch, frames, hz, stereo
            )
            a, b = a + wind_l, b + wind_r
        # A remote car is mono before panning. Keep its emitted waveform
        # through camera cuts, then read it at the new microphone's range.
        if metres is not None:
            if self.travel is None:
                self.travel = Travel(hz)
                if self.engine.atmospheric_89:
                    # Fade at emission so the fade travels with the first
                    # audible wave, even when it arrives several blocks later.
                    n = min(frames, round(0.008 * hz))
                    a[:n] *= 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n))
            a = b = self.travel.render(a, metres, shadow, hz)
        elif self.engine.atmospheric_89 and not bench:
            if self.travel is None:
                self.travel = Travel(hz)
            self.travel.remember(0.5 * (a + b))
        else:
            self.travel = None
        pan = left, right
        l, r = np.linspace(self.pan or pan, pan, frames).T
        self.pan = pan
        return a * l, b * r


def take_strikes(car, rival, traffic, departed):
    """Drain each car once, including the last tick of a retired car."""
    hits = []
    for source in (car, rival, *(c for c, _ in traffic), *departed):
        if source is not None and (events := source.strikes):
            hits.append((source, events))
            source.strikes = ()
    return tuple(hits)


class Motor:
    def __init__(self):
        self.output = None
        self.team_engine = None
        self.levels = dict.fromkeys(
            (
                "exhaust",
                "intake",
                "mechanics",
                "gearbox",
                "clutch",
                "differential",
                "tyres",
                "brakes",
                "suspension",
                "wind",
                "aero",
                "buffeting",
                "cockpit",
                "impact",
                "crumple",
                "scrape",
                "debris",
                *WEATHER_LAYERS,
                *PIT_LAYERS,
                *CROWD_LAYERS,
                *RADIO_LAYERS,
                *TURBO_LAYERS,
                *CIRCUIT_LAYERS,
                *IGNITION_LAYERS,
                *FAILURE_LAYERS,
                *TYRE_LAYERS,
            ),
            1.0,
        )
        self.last_block = None
        self.turbo = TurboReading()
        self.voices = {}
        self.next_seed = 1967
        self.field = self.receiver = None
        self.transition = MicTransition()
        self.rotor = RotorAudio()
        self.distant = None
        self.crashes = Crashes()
        self.breakdowns = Breakdowns()
        self.weather = WetAudio()
        self.pit = PitAudio()
        self.crowd = None
        self.radio = RadioAudio()
        self.touching = False
        try:
            if not pg.mixer.get_init():
                pg.mixer.init(44100, -16, 2, 512)
            self.hz, bits, self.channels = pg.mixer.get_init()
            if bits == -16:
                self.output = pg.mixer.Channel(0)
        except pg.error:
            pass

    def silence(self, *, keep_crashes=False):
        if self.output:
            self.output.stop()
            # SDL_mixer can promote the queued block to the playing slot on
            # stop. Clear it immediately too, e.g. when opening the pause menu.
            if self.output.get_busy():
                self.output.stop()
        self.last_block = None
        self.turbo = TurboReading()
        self.field = self.receiver = None
        self.transition = MicTransition()
        self.rotor = RotorAudio()
        self.distant = None
        self.voices.clear()
        self.next_seed = 1967
        self.touching = False
        if not keep_crashes:
            self.crashes = Crashes()
            self.breakdowns = Breakdowns()
        self.weather = WetAudio()
        self.pit = PitAudio()
        self.crowd = None
        self.radio = RadioAudio()

    def update(
        self,
        car,
        gas,
        on_grass,
        rival=None,
        rival_gas=0.0,
        contact=False,
        angle=0.0,
        *,
        rain=None,
        water=0.0,
        listener=None,
        space=None,
        obstruction=None,
        elevations=None,
        propagate=True,
        traffic=(),
        distant=(),
        engines=None,
        ignitions=None,
        failure_test=None,
        failure_reference=False,
        breakdowns=(),
        engine_damage=None,
        conditions=None,
        chassis=False,
        drivetrain=False,
        airflow=False,
        crash=False,
        weather=False,
        pits=(),
        crowd=None,
        radio=None,
        departed=(),
        strikes=None,
        bench=False,
        turbo_only=False,
        fast=False,
        block_ms=None,
    ):
        if strikes is None:
            strikes = take_strikes(car, rival, traffic, departed)
        if not self.output:
            return
        engines = engines or {}
        race_89 = not bench and not pits and is_1989(engines.get(car))
        if not race_89 and not pits and rival is None and not traffic and not distant and len(self.voices) > 1:
            # Clear the previous opponent's engine without cutting off the
            # collision that just took them out of the race.
            self.silence(keep_crashes=True)
        mic = listener.mode if listener else "chase"
        if bool(pits) != bool(self.pit.last):
            # Do not carry the on-track car's frozen wheel speeds, gear
            # and spray into the virtual lane, or crew sounds back out.
            self.voices.clear()
            self.field = self.receiver = None
            self.crashes = Crashes()
            self.weather = WetAudio()
            if not pits:
                self.pit = PitAudio()
        if pits:
            self.pit.observe(pits)
        if crowd is None:
            self.crowd = None
        else:
            # An overtake may last just one video frame. Catch the edge
            # even when the device hasn't accepted the next block yet.
            if self.crowd is None:
                self.crowd = CrowdAudio()
            self.crowd.observe(crowd)
        # Older callers only supply a wheel-contact flag. Real car events
        # carry speed and slide and always take precedence over that hint.
        if contact and not self.touching and not strikes:
            strikes = ((car, (Strike("car", 4, 0, "side", "centre"),)),)
        self.touching = contact
        if not pits and (not bench or crash):
            for source, hits in strikes:
                local = source is car and mic != "trackside"
                self.crashes.submit(
                    source,
                    hits,
                    listen(car, source, angle, listener),
                    mic if local else "trackside",
                    local and listener is not None and self.channels > 1,
                )
        cars = {car: gas}
        if rival is not None:
            cars[rival] = rival_gas
        cars.update(traffic)
        conditions = conditions or {}
        if pits:
            cars.clear()
        if not bench or weather:
            # A tyre may leave a puddle before the next SDL block is free.
            local = conditions.get(car) or Condition(water=water)
            states = {c: conditions[c] for c in cars if c in conditions}
            if not pits:
                states[car] = local
            observed = self.weather.observe(car, states, angle, listener)
        self.breakdowns.observe(breakdowns, bool(failure_test and failure_test.seized), self.hz)
        if self.output.get_queue() is not None:
            return
        # At 8x and 16x a frame includes many more physics steps. Allow
        # longer between refills there while keeping live pedal latency low.
        frames = round(self.hz * (block_ms or (60 if fast else 40)) / 1000)
        damage = engine_damage or {}
        source_levels = self.levels
        if race_89:
            source_levels = _levels_1989(self.levels, mic)
        if bench and (space is not None or ignitions or failure_reference):
            # The reference impulse must survive soloing a reflection layer.
            source_levels = dict(self.levels, exhaust=1, intake=1, mechanics=1)
        mix = np.zeros((frames, 2))
        active = {}
        station = listener.station[:2] if listener and listener.station else None
        receiver = station if station is not None else car
        if self.receiver != (receiver, propagate) or space is None:
            # Consecutive rail shots can share the reflection tail while
            # the old and new direct paths crossfade. A change to or from
            # the car, or a change of simulation speed, starts fresh.
            handover = (
                station is not None
                and space is not None
                and propagate
                and self.receiver is not None
                and self.receiver[1]
                and isinstance(self.receiver[0], tuple)
                and race_89
            )
            if not handover:
                self.field = None
            for voice in self.voices.values():
                if voice.travel is not None:
                    voice.travel.relocate(handover)
        self.receiver = (receiver, propagate)
        if bench and (crash or weather or crowd is not None or radio is not None):
            cars.clear()
        for source, throttle in cars.items():
            position = listen(car, source, angle, listener)
            voice = self.voices.get(source)
            if max(position[:2]) < 0.008 and (voice is None or max(voice.pan) < 0.008):
                continue
            spec = engines.get(source, V12)
            if voice is None:
                voice = _Voice(self.next_seed, spec)
                self.next_seed += 1
            else:
                voice.fit(spec)
            active[source] = voice
            close = source is car and mic != "trackside"
            source_mic = mic if close else "trackside"
            voice.exterior = (
                _df89_mic(source_mic, source, listener)
                if is_1989(spec) and not bench and source_mic != "cockpit"
                else None
            )
            if race_89:
                position = _position_1989(position, mic, station, car, source)
            # At accelerated race speeds keep the velocity-based Doppler
            # model. The simulation clock then runs faster than the audio.
            remote = not close and space is not None and listener is not None
            metres = None
            if remote and propagate:
                position = (*position[:2], 1.0)
                metres = distance(car, source, listener, elevations)
            elif remote:
                metres = 0.0
            left, right = voice.render(
                source,
                throttle,
                damage.get(source, 0),
                source_mic,
                source_levels,
                position,
                frames,
                self.hz,
                close and listener is not None and self.channels > 1,
                conditions.get(
                    source, Condition(water=water if source is car else 0.0)
                ),
                source is car and on_grass,
                bench,
                chassis,
                drivetrain,
                airflow,
                wake_strength(source, cars) if len(cars) > 1 else 0.0,
                turbo_only,
                metres,
                (obstruction or {}).get(source, 0.0),
                (ignitions or {}).get(source),
                failure_test,
                failure_reference,
            )
            mix[:, 0] += left
            mix[:, 1] += right
        if race_89:
            # A change in the nearest cars can happen mid-pass.
            # Release just the outgoing voice, keeping the lead car continuous.
            for source, voice in self.voices.items():
                if source not in active and voice.travel is not None:
                    voice.travel.fade_out(mix, voice.pan, self.hz)
        switching_live = any(source.rpm > 0 or not cue.off for source, cue in (ignitions or {}).items())
        if race_89 and listener and mic in ("trackside", "broadcast") and not switching_live:
            if self.distant is None:
                self.distant = DistantEngines()
            field = list(distant)
            for c, pedal in cars.items():
                if not is_1989(engines.get(c)) or c in (ignitions or {}):
                    continue
                # Keep the compact exhaust until the incoming detailed
                # voice has enough emitted sound to reach the microphone.
                voice = active.get(c)
                pass_by = 0.0
                if voice is None:
                    pass_by = 1.0
                elif voice.travel is not None:
                    pass_by = voice.travel.missing_fraction(frames)
                field.append(DistantCar.sample(c, pedal, engines[c], pass_by=pass_by))
            self.distant.mix(
                mix, self.hz, field, listener, car, angle,
                crowd.crowd if crowd else 0.0, self.levels["exhaust"],
            )
        else:
            self.distant = None
        focus = active.get(car)
        turbine = focus.engine.turbo if focus is not None else None
        self.turbo = turbine.reading if turbine else TurboReading()
        self.voices = active
        if pits:
            self.pit.mix(mix, self.levels, self.hz, mic == "cockpit", bench)
        elif not bench or crash:
            self.crashes.mix(mix, self.levels, self.hz)
        self.breakdowns.mix(mix, self.levels)
        if space is not None and not pits:
            if self.field is None:
                self.field = Reflections(self.hz)
            self.field.mix(mix, space, self.levels, mic)
        # The selected opponents can also change at a rail cut.
        self.transition.mix(mix, self.hz, (mic, car, station) if race_89 else None)
        if self.crowd is not None:
            self.crowd.mix(
                mix, self.levels, self.hz, mic, bool(pits), bench,
                distant=bool(self.distant and self.distant.previous and self.levels["exhaust"]),
            )
        if not bench or weather:
            self.weather.mix(
                mix,
                self.levels,
                self.hz,
                car,
                local,
                mic,
                local.rain if rain is None else rain,
                observed,
            )
        alongside = listener and listener.alongside and not pits and not bench
        self.rotor.mix(mix, self.hz, self.levels["wind"] if alongside else 0.0)
        self.radio.mix(mix, self.levels, self.hz, radio, mic)
        if self.channels == 1:
            mix = mix.mean(axis=1)
        elif self.channels > 2:
            mix = np.pad(mix, ((0, 0), (0, self.channels - 2)))
        data = (np.tanh(mix * 0.68) * 22100).astype(np.int16)
        if self.last_block is None:
            n = round(self.hz * 0.004)
            data[:n] = (data[:n].T * np.linspace(0, 1, n)).T
        self.last_block = data
        self.output.queue(pg.sndarray.make_sound(data))
