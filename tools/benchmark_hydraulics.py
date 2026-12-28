"""Controlled brake tests, V12 hydraulic audition and a six-car GP with pit work."""

import json
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.brakes import Brakes
from downforce.engine_audio import Engine
from downforce.engine_pool import EnginePool
from downforce.gear_setup import GearSetup
from downforce.grand_prix import GrandPrix
from downforce.hydraulic_audio import HydraulicAudio
from downforce.hydraulics import JOBS, Hydraulics
from downforce.ignition import Ignition
from downforce.neural import DT
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import Stop
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car
from tools.benchmark_brakes import Straight


def stopping():
    rows = ["144 km/h to rest    /    600 kg, warm iron brakes, 65% pedal, dry level road",
            "Condition                  Front bar    Rear bar    Stopping distance"]
    distances = []
    for label, leaks in (("Intact", (0, 0)), ("Rear leak", (0, 0.75)), ("Front leak", (0.75, 0))):
        car = Car(0, 0, 0)
        car.gear, car.MASS, car.vx = 0, 600, 40.0
        car.brakes = Brakes()
        car.brakes.temperature[:] = [160] * 4
        car.brakes.refresh()
        car.hydraulics = h = Hydraulics.build(1967)
        h.brake_leak = leaks
        h.refresh()
        track = Straight()
        for tick in range(3000):
            car.step(DT, 0, 0.65, 0, track)
            if tick % 12 == 0:
                h.step(car, 0.1, 20)
            if not car.speed:
                break
        assert car.speed == 0 and h.clutch_factor == 1
        distances.append(car.x)
        front, rear = h.brake_pressure
        rows.append(f"{label:26}   {front:5.2f}        {rear:5.2f}          {car.x:6.2f} m")
    assert distances[0] < distances[1] < distances[2]
    return rows


def audition(path, observe=None):
    """Five bench conditions on a common clock. Fault progression is compressed."""
    rows = ["1989 V12 audio    /    controlled fault injection at four-second intervals",
            "Time    Phase                       Min bar   Max flow    Peak loss   End charge"]
    car = Car(0, 0, 0)
    car.ignition, car.gear, car.brakes = Ignition(12), 3, Brakes()
    car.fit_gears(GearSetup(paddles=True))
    car.hydraulics = h = Hydraulics.build(1989, car.gear_setup)
    motor, pump = Engine(38), HydraulicAudio(38)
    hz = 44100
    frames = hz // 10
    pcm = []
    for phase, name in enumerate(("Normal shifts", "Supply line leak", "8% fluid, cavitation",
                                  "Pump failure", "New pump and lines")):
        if phase == 1:
            h.leak = 0.65
        if phase == 2:
            h.fluid = 0.08
        if phase == 3:
            h.wear = 1
        if phase == 4:
            h.service(JOBS[1:])
        readings = []
        for tick in range(40):
            u = tick % 10 / 10
            gas = 0.27 + 0.48 * u
            car.rpm = 3600 + 4200 * u
            h.pedal = 0.52 if 5 <= tick % 20 < 8 else 0
            h.step(car, 0.1, 22)
            if tick % 10 == 9:
                h.shift(True)
            left, right, intake, case = motor.render(car, gas, frames, hz)
            effects = pump.render(h, frames, hz)
            # Bring the hydraulic stem forward for diagnosis.
            centre = 0.10 * intake + 0.10 * case + 1.35 * effects
            pcm.append(np.column_stack((0.58 * left + 0.20 * right + centre,
                                        0.58 * right + 0.20 * left + centre)))
            readings.append((h.pressure, h.flow, h.rate))
            if observe:
                observe(phase, tick, h)
        pressure, flow, loss = zip(*readings, strict=True)
        assert h.brake_factor == (1, 1)
        if phase == 3:
            assert max(flow) == 0 and min(pressure) < 40
        if phase == 4:
            assert min(pressure) > 120 and max(loss) == 0
        rows.append(f"{4*phase:02} s    {name:24}    {min(pressure):6.1f}    {max(flow):4.1f} L/m"
                    f"    {max(loss):4.2f} ml/s     {h.reserve:4.0%}")
    samples = np.concatenate(pcm)
    assert samples.shape == (20 * hz, 2) and np.isfinite(samples).all()
    fade = np.linspace(0, 1, hz // 50)[:, None]
    samples[:len(fade)] *= fade
    samples[-len(fade):] *= fade[::-1]
    with wave.open(str(path), "wb") as stream:
        stream.setparams((2, 2, hz, 0, "NONE", "PCM"))
        stream.writeframes(np.round(samples / np.abs(samples).max() * 30000).astype("<i2").tobytes())
    return rows


def race_test():
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()

    def start():
        return GrandPrix(practice, 3, 1967, weather="dry", reliability="trial", engines=EnginePool(),
                         era=EraGrid(1989, False), gear_setup=(GearSetup(), GearSetup(paddles=True)))

    gp = start()
    gp.cars[1].delivery.select(2)
    gp.pits.schedule(1, [Stop(1, None, 0, repairs=(JOBS[1],))])
    for _ in range(1260):
        gp.step()
    h = gp.cars[1].hydraulics
    assert h.leak > 0 and h.fluid < 0.64 and h.minutes and gp.cars[0].hydraulics.fluid == 1
    normal = h.rate
    rows = ["Goldstone    /    1989, dry Fault Trial, 3 laps, six cars",
            f"08   Normal, {h.fluid:.1%} full, loss {h.rate:.2f} ml/s, {h.minutes:.2f} min to empty."]
    h.select(1)
    twin = start()
    restore(twin, json.loads(json.dumps(snapshot(gp))))
    for _ in range(360):
        gp.step()
        twin.step()
    assert snapshot(gp) == snapshot(twin) and h.rate < normal
    rows.append(f"08   Conserve, loss {h.rate:.2f} ml/s, {h.minutes:.2f} min to empty.")
    rows.append("Restored checkpoint matched after 360 more physics ticks, including service orders.")
    repaired = False
    while not gp.race.done and gp.steps < 50000:
        gp.step()
        visit = gp.pits.visits[1]
        if visit and visit.fitted and not repaired:
            assert visit.repair_seconds == 9 and h.fluid == 1 and h.leak == 0
            rows.append("08   Line repair on lap one (+9 s). All three reservoirs refilled.")
            h.select(0)
            repaired = True
    assert gp.race.done and repaired and h.rate == 0 and h.pressure > 100
    rows += ["", "Car   Supply     Fluid     Front brake   Rear brake    Result"]
    for i, car in enumerate(gp.cars):
        system = car.hydraulics
        result = f"P{gp.race.order.index(i)+1}" if gp.race.finish[i] is not None else gp.reasons[i]
        front, rear = system.brake_factor
        rows.append(f"{i+7:02}   {system.pressure:5.1f} bar    {system.fluid:4.0%}       {front:4.0%}"
                    f"          {rear:4.0%}        {result}")
    return rows


if __name__ == "__main__":
    output = ROOT / "output/qa/hydraulics"
    output.mkdir(exist_ok=True, parents=True)
    lines = [f"DOWNFORCE v{__version__}    /    Hydraulics", "", *stopping(), "",
             *audition(output / "V12 hydraulics.wav"), "", *race_test(), "", "PASS", ""]
    report = "\n".join(lines)
    (output / "Hydraulic test.txt").write_text(report, encoding="utf8")
    print(report)
