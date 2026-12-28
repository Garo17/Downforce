"""Recreate the F1 delivery test, original V12 audio and Goldstone pit stop."""

import json
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.engine_audio import Engine
from downforce.engine_pool import EnginePool
from downforce.fuel_audio import FuelPumpAudio
from downforce.fuel_delivery import JOB, TANKS, Delivery
from downforce.grand_prix import GrandPrix
from downforce.ignition import Ignition
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import Stop
from downforce.track import Track
from downforce.vehicle import Car


def bend():
    car = Car(0, 0, 0)
    car.ignition = Ignition(12)
    car._lat_g, car.rpm = 1.5, car.REDLINE_RPM * 0.95
    rows = ["Controlled bend   /   3% fuel, 1.5 g for 1.8 s, 96% throttle",
            "Tank         Added kg    End pressure    Peak starvation    Recovery"]
    peaks = []
    for tank, name in enumerate(TANKS):
        d = Delivery(tank=tank)
        car._lat_g = 1.5
        for _ in range(216):
            d.advance(car, 0.03, 0.96, 1, 21, True)
        peaks.append(d.peak)
        end = d.pressure
        car._lat_g = 0.0
        ticks = 0
        while d.starvation > 0.01 and ticks < 360:
            d.advance(car, 0.03, 0.96, 1, 21, True)
            ticks += 1
        assert d.starvation <= 0.01
        rows.append(f"{name.title():11}     {2*tank:2}          {end:.2f} bar           {peaks[-1]:5.1%}       "
                    f"{ticks / 120:5.2f} s")
    assert peaks[0] > peaks[1] > peaks[2] == 0
    return [*rows, "Recovery ends when the supply shortfall is below 1% on the straight."]


def audition(path):
    """A single crank timeline with a fixed listening position and no samples."""
    car = Car(0, 0, 0)
    car.gear, car.ignition = 3, Ignition(12)
    car.delivery = d = Delivery()
    motor, pump = Engine(67), FuelPumpAudio(67)
    hz = 44100
    frames = hz // 20
    pcm = []
    rows = ["V12 fuel delivery.wav   /   20 seconds, fixed 3% tank, plain cell",
            "Time    Phase                 Minimum bar    Mean torque available"]
    for section, name in enumerate(("Healthy main", "Worn main", "Reserve selected", "Sustained turn", "Straight again")):
        if section == 1:
            d.wear = 0.89
        if section == 2:
            d.select(2)
        pressures, power = [], []
        for tick in range(80):
            load = 0.85 - 0.13 * float(np.cos(2 * np.pi * tick / 80))
            car.rpm = 2100 + 5100 * load
            car._lat_g = 1.5 if section == 3 and tick < 46 else 0.9 if section == 3 else 0
            for _ in range(6):
                d.advance(car, 0.03, load, 1, 22, True)
            a, b, intake, case = motor.render(car, load, frames, hz)
            feed = pump.render(d, load, frames, hz)
            centre = 0.18 * intake + 0.16 * case + 0.52 * feed
            pcm.append(np.column_stack((a + 0.32 * b + centre, b + 0.32 * a + centre)))
            pressures.append(d.pressure)
            power.append(d.power)
        rows.append(f"{section * 4:02} s    {name:19}   {min(pressures):7.2f}          {np.mean(power):7.2%}")
        if section in (0, 2, 4):
            assert power[-1] == 1
        else:
            assert min(power) < 0.7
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
        return GrandPrix(practice, 3, 1967, weather="dry", reliability="trial", engines=EnginePool())

    gp = start()
    gp.pits.schedule(1, [Stop(1, None, 0, repairs=(JOB,))])
    feed = gp.cars[1].delivery
    for _ in range(1800):
        gp.step()
        if feed.starvation >= 0.20:
            break
    assert feed.starvation >= 0.20 and not feed.backup and gp.stints[1].fuel > 0
    rows = ["Goldstone   /   3 dry laps, Fault Trial, six cars",
            (f"08   Main pump {feed.wear:.1%} worn, {feed.pressure:.2f} of {feed.target:.2f} bar, "
             f"torque loss {1-feed.power:.1%}.")]
    feed.select(2)
    twin = start()
    restore(twin, json.loads(json.dumps(snapshot(gp))))
    for _ in range(360):
        gp.step()
        twin.step()
    assert snapshot(gp) == snapshot(twin) and feed.power == 1 and feed.backup
    rows.append(f"08   Reserve pump engaged, {feed.pressure:.2f} of {feed.target:.2f} bar, full delivery.")
    rows.append("A restored copy matched the next 360 physics ticks, including the pit plan.")
    fuel = repaired = None
    while not gp.race.done and gp.steps < 50000:
        gp.step()
        visit = gp.pits.visits[1]
        if visit and JOB in visit.stop.repairs:
            if fuel is None:
                fuel = gp.stints[1].fuel
            if visit.fitted and repaired is None:
                repaired = gp.stints[1].fuel
                assert visit.repair_seconds == 8 and feed.wear == feed.reserve_wear == 0
                feed.select(0)
    assert gp.race.done and fuel is not None and fuel == repaired
    rows.append(f"08   Pump service +8 s on lap one. Before and after service {fuel:.3f} tank units.")
    rows += ["", "Car   Tank          Peak starvation    Pump wear   Result"]
    for i, car in enumerate(gp.cars):
        d = car.delivery
        place = f"P{gp.race.order.index(i)+1}" if gp.race.finish[i] is not None else gp.reasons[i]
        rows.append(f"{i+7:02}    {TANKS[d.tank]:12}       {d.peak:6.2%}        {d.wear:6.2%}    {place}")
    return rows


if __name__ == "__main__":
    output = ROOT / "output/qa/fuel"
    output.mkdir(exist_ok=True, parents=True)
    lines = [f"DOWNFORCE v{__version__}   /   Fuel delivery", "",
             *bend(), "", *audition(output / "V12 fuel delivery.wav"), "", *race_test(), "", "PASS", ""]
    report = "\n".join(lines)
    (output / "Fuel test.txt").write_text(report, encoding="utf8")
    print(report)
