"""Record the Sound Lab and stress-test the moving field in dry and wet conditions."""

import argparse
import os
import sys
import wave
from dataclasses import replace
from math import sin
from pathlib import Path
from time import perf_counter

os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pygame as pg

from downforce import (
    acousticbench,
    airbench,
    crashbench,
    crowdbench,
    enginebench,
    failurebench,
    gearbench,
    ignitionbench,
    pitbench,
    radiobench,
    roadbench,
    turbobench,
    tyrebench,
    wetbench,
)
from downforce.acoustics import Listener
from downforce.aerodynamics import Wing
from downforce.circuit_audio import LAYERS as CIRCUIT_STEMS
from downforce.contact_data import Strike
from downforce.crash_audio import LAYERS as CRASH_STEMS
from downforce.crowd_data import CrowdState
from downforce.dyno import DEMO_DURATION, demo
from downforce.engine_specs import SPECS, race_engines
from downforce.failure_audio import LAYERS as FAILURE_STEMS
from downforce.ignition_audio import LAYERS as IGNITION_STEMS
from downforce.pit_audio import LAYERS as PIT_STEMS
from downforce.radio_audio import LAYERS as RADIO_STEMS
from downforce.radio_data import RadioCall
from downforce.sound import Motor
from downforce.turbo_audio import LARGE, RACE, SMALL
from downforce.turbo_audio import LAYERS as TURBO_STEMS
from downforce.tyre_audio import LAYERS as TYRE_STEMS
from downforce.vehicle import Car
from downforce.wet_audio import LAYERS as WET_STEMS
from downforce.wheel_data import Condition

HZ = 44_100
STEP_HZ = 120
BLOCK_HZ = 25
DRIVE_STEMS = ("gearbox", "clutch", "differential", "mechanics")
# cockpit.wav is the longstanding V12 sweep from the driving seat.
AIR_STEMS = ("wind", "aero", "buffeting", "interior")
# Keep trackside.wav for the original six-car pass and crowd.wav for the full sweep.
CROWD_STEMS = {
    "murmur": "crowd",
    "cheers": "cheers",
    "claps": "claps",
    "ambience": "trackside",
}
LAYOUTS = {spec.code.lower(): spec for spec in SPECS}
TURBOS = {"small": SMALL, "race": RACE, "large": LARGE}
BENCHES = {
    **dict.fromkeys(("turbo", "isolated", *TURBO_STEMS, *TURBOS), turbobench),
    "engines": enginebench,
    "chassis": roadbench,
    **dict.fromkeys(("drivetrain", *DRIVE_STEMS), gearbench),
    **dict.fromkeys(("airflow", *AIR_STEMS), airbench),
    **dict.fromkeys(("crash", *CRASH_STEMS), crashbench),
    **dict.fromkeys(("weather", *WET_STEMS), wetbench),
    **dict.fromkeys(("pits", *PIT_STEMS), pitbench),
    **dict.fromkeys(("crowd", *CROWD_STEMS), crowdbench),
    **dict.fromkeys(("radio", *RADIO_STEMS), radiobench),
    **dict.fromkeys(("acoustics", *CIRCUIT_STEMS), acousticbench),
    **dict.fromkeys(("ignition", *IGNITION_STEMS), ignitionbench),
    **dict.fromkeys(("failures", *FAILURE_STEMS), failurebench),
    **dict.fromkeys(("tyres", *TYRE_STEMS), tyrebench),
}
FIELD_WINGS = (
    Wing(),
    Wing(1, 0, 3),
    Wing(2, 2, 3),
    Wing(2, 3, 1),
    Wing(3, 2, 2),
    Wing(3, 3, 3),
)


class _Strip:
    """An open test straight with one raised strip every 17 metres."""

    @staticmethod
    def surface_at(x, y):
        return 1

    @staticmethod
    def bump_at(x, y):
        return 0.044 if x % 17 < 0.6 else 0.0


def _field(cars, start, stop):
    """Advance the normal four-patch tyre solver outside the mixer timer."""
    for tick in range(start, stop):
        t = tick / STEP_HZ
        pedal = 0.85 if t < 1 or t > 1.75 else 0
        steer = 0.47 if t < 0.7 else -0.47 if t < 1.4 else 0
        for i, car in enumerate(cars):
            # Stagger changes so several engagement tails overlap.
            phase = tick - 4 * i
            if phase in (86, 172):
                target = 3 if phase == 86 else 2
                car.shift(target - car.gear)
                if car.gear != target:
                    raise RuntimeError(f"Car {i} missed a shift in the six-car test")
            car.step(1 / STEP_HZ, pedal, float(not pedal), steer, _Strip)
    return pedal


class Recorder:
    """Drain the normal SDL queue immediately, independent of wall time."""

    def get_queue(self):
        return None

    def queue(self, sound):
        self.block = pg.sndarray.array(sound)


def render(folder, mode):
    motor = Motor()
    motor.output = sink = Recorder()
    rail = mode == "trackside"
    bench = BENCHES.get(mode)
    if mode in (
        *DRIVE_STEMS,
        *TURBO_STEMS,
        *AIR_STEMS,
        *CRASH_STEMS,
        *WET_STEMS,
        *PIT_STEMS,
        *CROWD_STEMS,
        *RADIO_STEMS,
        *CIRCUIT_STEMS,
        *IGNITION_STEMS,
        *FAILURE_STEMS,
        *TYRE_STEMS,
    ):
        stem = "cockpit" if mode == "interior" else CROWD_STEMS.get(mode, mode)
        if stem not in motor.levels:
            raise RuntimeError(f"Missing audio layer {stem}")
        for layer in motor.levels:
            motor.levels[layer] = float(layer == stem)
    field = mode in ("field", "pileup", "storm")
    listener = Listener("cockpit" if bench or field else mode)
    if bench in (
        pitbench, crowdbench, radiobench, enginebench, turbobench, acousticbench,
        ignitionbench, failurebench, tyrebench,
    ) or mode in LAYOUTS:
        listener = Listener("chase")
    if rail:
        listener = Listener(mode, (0, 14, 4), 0)
    cars = [Car(0, 3 * (i % 2), 0) for i in range(6 if rail or field else 1)]
    if field:
        for j, source in enumerate(cars):
            source.x = -5 * j
            source.gear = 2
            source.vx = 29 + 0.3 * j
            source.wing = FIELD_WINGS[j]
    # Listen from a car behind two others so the field includes a wake.
    car = cars[2] if field else cars[0]
    others = [c for c in cars if c is not car]
    engines = race_engines(cars, range(len(cars))) if field or rail else {}
    if bench is turbobench:
        spec = replace(turbobench.DEFAULT, turbo=TURBOS.get(mode, RACE))
        engines = {car: spec}
    if field:
        engines = race_engines(cars, range(len(cars)), turbobench.DEFAULT)
    if mode in LAYOUTS:
        engines = {car: LAYOUTS[mode]}
    blocks, timings, voices = [], [], []
    seconds = 3 if field else 6 if rail else bench.DURATION if bench else DEMO_DURATION
    tick = 0
    for i in range(round(seconds * BLOCK_HZ)):
        t = (i + 1) / BLOCK_HZ
        conditions = None
        pits = ()
        crowd = None
        radio = None
        space = acousticbench.environment(4, t) if field or rail else None
        ignitions = None
        failure_test = None
        if rail:
            for j, source in enumerate(cars):
                source.vx = 58 + 0.7 * j
                source.x = (t - 3) * source.vx + (2.5 - j) * 22
                source.gear = 4
                source.rpm = source.vx * Car.REDLINE_RPM / Car.REDLINE_SPEED[4]
            pedal = 0.92
        elif bench is turbobench:
            pedal = turbobench.demo(car, i / BLOCK_HZ, spec)
        elif bench is enginebench:
            pedal, spec = enginebench.demo(car, i / BLOCK_HZ)
            engines = {car: spec}
        elif mode in LAYOUTS:
            pedal = demo(car, t, LAYOUTS[mode])
        elif bench is roadbench:
            pedal = 0
            conditions = {car: roadbench.demo(car, i / BLOCK_HZ)}
        elif bench is radiobench:
            pedal, radio = radiobench.demo(car, i / BLOCK_HZ)
        elif bench is acousticbench:
            pedal, space = acousticbench.demo(car, i / BLOCK_HZ)
        elif bench is failurebench:
            pedal, failure_test = failurebench.demo(car, i / BLOCK_HZ)
        elif bench is ignitionbench:
            pedal, reading = ignitionbench.demo(car, i / BLOCK_HZ)
            engines = {car: reading.spec}
            ignitions = {car: reading.switch}
        elif bench is crowdbench:
            pedal, crowd = crowdbench.demo(car, i / BLOCK_HZ)
        elif bench is pitbench:
            pedal, state = pitbench.demo(car, i / BLOCK_HZ)
            pits = (state,)
        elif bench:
            pedal, condition = bench.demo(car, i / BLOCK_HZ)
            conditions = {car: condition}
        elif field:
            radio = RadioCall("engineer", 7, "SEVEN, BOX THIS LAP.")
            crowd = CrowdState(
                1,
                -0.4,
                0.76,
                0.55,
                0.86 if mode == "storm" else 0,
                ("crash" if mode == "pileup" else "pass") if i == 15 else "",
            )
            stop = round(t * STEP_HZ)
            pedal = _field(cars, tick, stop)
            tick = stop
            gust = Condition(wind_x=-3, wind_y=8 * sin(t * 2.1))
            conditions = dict.fromkeys(cars, gust)
            if mode == "storm":
                for j, source in enumerate(cars):
                    film = 0.5 + 0.14 * sin(2 * t + j)
                    pool = 0.96 if 22 <= i - j < 26 else film
                    conditions[source] = Condition(
                        water=film,
                        rain=0.86,
                        wet=True,
                        patches=(pool, film, pool, film),
                        wind_x=gust.wind_x,
                        wind_y=gust.wind_y,
                    )
            if mode == "pileup" and i == 15:
                # An audio load test only. Give all six voices a hard strike
                # in one block without throwing the cars off the test strip.
                for j, vehicle in enumerate(cars):
                    vehicle.strikes = (
                        Strike(
                            "wall", 20 + j, 14, "side", "left" if j % 2 else "right"
                        ),
                    )
            if any(
                len(c.wheels) != 4 or not all(w.speed > 0 for w in c.wheels)
                for c in cars
            ):
                raise RuntimeError(
                    "Missing moving contact patches in six-car stress test"
                )
        else:
            pedal = demo(car, t)
        traffic = [(other, pedal) for other in others]
        start = perf_counter()
        motor.update(
            car,
            pedal,
            False,
            traffic=traffic,
            engines=engines,
            listener=listener,
            bench=not (rail or field),
            turbo_only=mode == "isolated" or mode in TURBO_STEMS,
            chassis=bench in (roadbench, tyrebench),
            drivetrain=bench is gearbench,
            airflow=bench is airbench,
            crash=bench is crashbench,
            weather=bench is wetbench,
            pits=pits,
            crowd=crowd,
            radio=radio,
            space=space,
            ignitions=ignitions,
            failure_test=failure_test,
            conditions=conditions,
        )
        duration = perf_counter() - start
        for source, voice in motor.voices.items():
            if engines and voice.engine.spec != engines[source]:
                raise RuntimeError(f"Incorrect engine in {mode}")
        # The crash rig has no engine voices. Count the cars that actually
        # triggered the contact synth, allowing silence between trials.
        contacts = {source for source, _ in motor.crashes.recent}
        if mode == "pileup" and i == 15 and contacts != set(cars):
            raise RuntimeError("Missing strike in the six-car pileup")
        if bench is radiobench:
            active = int(motor.radio.call is not None)
        elif bench is crowdbench:
            active = int(motor.crowd is not None)
        elif bench is pitbench:
            active = len(motor.pit.last)
        elif bench is wetbench:
            active = len(motor.weather.film)
        else:
            active = len(contacts) if bench is crashbench else len(motor.voices)
        if mode == "storm" and set(motor.weather.film) != set(cars):
            raise RuntimeError("Missing car in rain and spray test")
        if active == len(cars):
            timings.append(duration * 1_000)
        voices.append(active)
        blocks.append(sink.block)

    if max(voices) != len(cars) or (field and min(voices) != 6):
        raise RuntimeError(f"Missing voices in {mode}")
    pcm = np.concatenate(blocks).astype(float)
    peak = abs(pcm).max()
    if pcm.shape != (round(seconds * HZ), 2) or not 0 < peak < 32767 or pcm.std() < 1:
        raise RuntimeError(f"Invalid signal in {mode}")
    if mode in (
        "engines",
        "turbo",
        "chassis",
        "drivetrain",
        "airflow",
        "crash",
        "weather",
        "pits",
        "crowd",
        "radio",
        "acoustics",
        "ignition",
        "failures",
        "tyres",
    ):
        segments = np.split(pcm, len(bench.PRESETS))
        for name, segment in zip(bench.PRESETS, segments, strict=True):
            if segment.std() < 1:
                raise RuntimeError(f"Silent {mode} preset {name}")
    if rail:
        # The pack spans 110 metres. In the first and last two seconds
        # all six cars are on the same side of the microphone.
        approach = 2 * HZ
        if (
            not pcm[:approach, 0].std() > 1.25 * pcm[:approach, 1].std()
            or not pcm[-approach:, 1].std() > 1.25 * pcm[-approach:, 0].std()
        ):
            raise RuntimeError("Pass did not travel from left to right")
    rms = np.sqrt(np.mean(pcm**2))
    # Trim only the recording edges. The statistics use raw mixer blocks.
    n = HZ // 50
    pcm[:n] *= np.linspace(0, 1, n)[:, None]
    pcm[-n:] *= np.linspace(1, 0, n)[:, None]
    if not field:
        with wave.open(str(folder / f"{mode}.wav"), "wb") as out:
            out.setparams((2, 2, HZ, len(pcm), "NONE", ""))
            out.writeframes(pcm.astype("<i2").tobytes())
    return (
        f"{mode:<13}  {max(voices)}      {len(pcm) / HZ:>4.1f} s    "
        f"{20 * np.log10(peak / 32768):5.1f} dBFS   {20 * np.log10(rms / 32768):5.1f} dBFS    "
        f"{np.median(timings):5.2f} ms     {np.percentile(timings, 95):5.2f} ms"
        + (f"   initial impact block {timings[15]:.2f} ms" if mode == "pileup" else "")
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output/qa/engine")
    folder = parser.parse_args().output
    folder.mkdir(exist_ok=True, parents=True)
    pg.mixer.init(HZ, -16, 2, 512)
    try:
        rows = [
            "DOWNFORCE   /   Sound lab   /   44.1 kHz stereo",
            "Render time per 40 ms block with all listed cars audible.",
            "Engines compares eight layouts. I4 through H16 run individual 12-second pulls.",
            "Turbo plays the engine and turbo together. Isolated mutes the base engine.",
            "Spool, Boost, Wastegate and Flutter are separate layers. Small, Race and Large compare presets.",
            "The six-car tests mix two V12s, two cross-plane V8s and two inline-sixes.",
            "Drivetrain, Airflow, Crash, Weather, Pits, Crowd and Radio also repeat with isolated layers.",
            "Radio uses the pit wall receiver. Engineer, Driver, Crew and Static isolate its layers.",
            "Acoustics compares eight spaces. Direct, Walls, Structures and Echoes isolate the paths.",
            "Ignition starts and stops each layout. Electrics, Starter, Firing and Rundown isolate the layers.",
            "Failures progresses through seven fault tests and an engine seizure.",
            "Tyres covers punctures, rolling on a flat, rim contact and front and rear blowouts.",
            "Crowd uses the grandstand microphone. Murmur, Cheers, Claps and Ambience isolate its layers.",
            "Pits uses the pit wall microphone. Lane, Wheels, Service and Garage isolate its layers.",
            "Interior isolates cockpit sounds. Cockpit is the V12 sweep at the driving seat.",
            "Field adds race turbos to both V12s, 12 shifts and 24 moving wheels in a crosswind.",
            "Pileup repeats Field with six simultaneous scripted strikes and their debris.",
            "Storm repeats Field with heavy rain, spray and a puddle under the left tyres.",
            "",
            "Test         Cars     Length       Peak          RMS          Median         P95",
        ]
        modes = (
            "chase",
            "cockpit",
            "trackside",
            "engines",
            *LAYOUTS,
            "turbo",
            "isolated",
            *TURBO_STEMS,
            *TURBOS,
            "chassis",
            "drivetrain",
            *DRIVE_STEMS,
            "airflow",
            *AIR_STEMS,
            "crash",
            *CRASH_STEMS,
            "weather",
            *WET_STEMS,
            "pits",
            *PIT_STEMS,
            "crowd",
            *CROWD_STEMS,
            "radio",
            *RADIO_STEMS,
            "acoustics",
            *CIRCUIT_STEMS,
            "ignition",
            *IGNITION_STEMS,
            "failures",
            *FAILURE_STEMS,
            "tyres",
            *TYRE_STEMS,
            "field",
            "pileup",
            "storm",
        )
        for mode in modes:
            rows.append(render(folder, mode))
        for name, bench in (
            ("Engines", enginebench),
            ("Turbo", turbobench),
            ("Chassis", roadbench),
            ("Drivetrain", gearbench),
            ("Airflow", airbench),
            ("Crash", crashbench),
            ("Weather", wetbench),
            ("Pits", pitbench),
            ("Crowd", crowdbench),
            ("Radio", radiobench),
            ("Acoustics", acousticbench),
            ("Ignition", ignitionbench),
            ("Failures", failurebench),
            ("Tyres", tyrebench),
        ):
            rows.extend(("", f"{name} sweep"))
            rows.extend(
                f"{i * bench.SPAN:>4.1f} s    {preset}"
                for i, preset in enumerate(bench.PRESETS)
            )
        rows.append(
            "\nPASS    /    Duration, stereo direction, active cars and wheels, stem and preset levels."
        )
        report = "\n".join(rows)
        print(report)
        (folder / "Audio.txt").write_text(report + "\n", encoding="utf8")
    finally:
        pg.mixer.quit()


if __name__ == "__main__":
    main()
