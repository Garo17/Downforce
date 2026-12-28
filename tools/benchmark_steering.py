"""Measure rack response, render a V12 steering test and run a six-car race."""

import json
import sys
import wave
from math import pi, sin
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.engine_audio import Engine
from downforce.engine_pool import EnginePool
from downforce.grand_prix import GrandPrix
from downforce.hydraulics import Hydraulics
from downforce.ignition import Ignition
from downforce.neural import DT
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.steering import JOBS, Steering, stock
from downforce.steering_audio import SteeringAudio, SteeringReading
from downforce.strategy import Stop
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car
from tools.benchmark_brakes import Straight


def response():
    rows = ["Steering response    /    72 km/h entry, 0.10 s right input, manual steering",
            "Ratio    Rim angle     Travel   Left front   Right front    Effort"]
    readings = []
    for index in range(3):
        car = Car(0, 0, 0)
        car.gear, car.vx = 0, 20.0
        car.rack = rack = Steering(index=index)
        road = Straight()
        for _ in range(12):
            car.step(DT, 0, 0, 1, road)
        assert rack.right > rack.left > 0
        readings.append(rack)
        rows.append(f"{rack.ratio:2}:1     {rack.wheel:5.1f} deg   {rack.travel:5.2f} mm"
                    f"   {rack.left:5.2f} deg    {rack.right:5.2f} deg   {rack.effort:5.2f} Nm")
    quick, standard, slow = readings
    assert quick.travel > standard.travel > slow.travel
    assert quick.effort > standard.effort > slow.effort
    return rows


def audition(path, observe=None):
    """Repeat one steering sweep under five controlled conditions at constant road speed."""
    rows = ["1994 V12 steering bench    /    14:1, 72 km/h, 1.6 g peak lateral load",
            "Time    Condition              Mean effort   Peak flow   Wheel play   Peak assist"]
    car = Car(0, 0, 0)
    car.ignition, car.gear = Ignition(12), 3
    car.rack = rack = Steering(1994)
    car.hydraulics = supply = Hydraulics.build(1994)
    motor, sound = Engine(39), SteeringAudio(39)
    hz, frames = 44100, 4410
    pcm, means = [], []
    for phase, name in enumerate(("Manual", "Full assistance", "Worn rack, bent rod",
                                  "Failed servo", "Rack and servo repair")):
        if phase == 1:
            rack.select(2)
        if phase == 2:
            rack.wear, rack.bent = 0.82, 0.24
        if phase == 3:
            rack.servo = 1.0
        if phase == 4:
            rack.service(JOBS)
        readings = []
        for tick in range(40):
            for step in range(12):
                t = (12 * tick + step + 1) * DT
                turn = sin(t * pi)
                car._lat_g = turn * 1.6
                rack.advance(car, DT, 20, turn * 0.72, 0.15, 3.1, 6)
            car.rpm = 5250 + 740 * sin(pi * tick / 10)
            supply.step(car, 0.1, 22)
            left, right, intake, case = motor.render(car, 0.36, frames, hz)
            stem = sound.render(SteeringReading.capture(car), frames, hz)
            # Raise the steering stem for the workshop listening test.
            centre = 0.08 * (intake + case) + 2.4 * stem
            pcm.append(np.column_stack((0.42 * left + 0.18 * right + centre,
                                        0.42 * right + 0.18 * left + centre)))
            readings.append((rack.effort, rack.flow, rack.assist))
            if observe:
                observe(phase, tick, rack)
        effort, flow, assist = zip(*readings, strict=True)
        means.append(sum(effort) / len(effort))
        assert bool(max(flow)) == (phase in (1, 2, 4))
        assert bool(rack.play) == (phase in (2, 3))
        rows.append(f"{phase*4:02} s    {name:22}    {means[-1]:5.2f} Nm    {max(flow):4.2f} L/min"
                    f"     {rack.play:4.1f} deg       {max(assist):4.0%}")
    assert means[1] < means[0] and means[4] < means[3]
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
        return GrandPrix(practice, 3, 1967, weather="dry", engines=EnginePool(), era=EraGrid(1994, False),
                         steering_setup=((1, 2, 0.78, 0.75, 0.24), stock(1994)))

    gp = start()
    gp.pits.schedule(0, [Stop(1, None, 0, repairs=JOBS)])
    for _ in range(1260):
        gp.step()
    rack = gp.cars[0].rack
    assert rack.play and rack.assist and rack.bent
    rows = ["Goldstone    /    1994, dry, 3 laps, six cars",
            f"07   Rack {rack.wear:.1%} worn, {rack.play:.1f} deg play, servo {rack.servo:.1%} worn."]
    twin = start()
    restore(twin, json.loads(json.dumps(snapshot(gp), allow_nan=False)))
    for _ in range(360):
        gp.step()
        twin.step()
    assert snapshot(gp) == snapshot(twin)
    rows.append("Restored checkpoint matched after 360 more physics ticks, including service orders.")
    serviced = False
    while not gp.race.done and gp.steps < 50000:
        gp.step()
        visit = gp.pits.visits[0]
        if visit and visit.fitted and not serviced:
            assert visit.repair_seconds == 20 and rack.play == rack.bent == rack.servo == 0
            rows.append("07   New rack and servo on lap one (+20 s). Free play and tie-rod offset cleared.")
            serviced = True
    assert gp.race.done and serviced and rack.assist > 0
    rows += ["", "Car   Ratio   Rack wear   Servo wear   Fatigue    Result"]
    for i, car in enumerate(gp.cars):
        r = car.rack
        result = f"P{gp.race.order.index(i)+1}" if gp.race.finish[i] is not None else gp.reasons[i]
        rows.append(f"{i+7:02}    {r.ratio}:1     {r.wear:6.3%}       {r.servo:6.3%}     {r.fatigue:6.3%}     {result}")
    return rows


if __name__ == "__main__":
    output = ROOT / "output/qa/steering"
    output.mkdir(exist_ok=True, parents=True)
    lines = [f"DOWNFORCE v{__version__}    /    Steering", "", *response(), "",
             *audition(output / "V12 steering.wav"), "", *race_test(), "", "PASS", ""]
    report = "\n".join(lines)
    (output / "Steering test.txt").write_text(report, encoding="utf8")
    print(report)
