"""Check battery endurance, synthesise a workshop test and run a Goldstone repair."""

import json
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.clutch import Clutch
from downforce.electrical import JOBS, SIZES, Electrical
from downforce.electrical_audio import ElectricalAudio
from downforce.engine_audio import Engine
from downforce.engine_pool import EnginePool
from downforce.fuel_delivery import Delivery
from downforce.grand_prix import GrandPrix
from downforce.ignition import Ignition
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import Stop
from downforce.track import Track
from downforce.vehicle import Car


def endurance():
    car = Car(0, 0, 0)
    car.rpm, car.delivery = 7600, Delivery()
    rows = ["Broken belt    /    20% charge, 7600 rpm, 80% throttle, 22 C",
            "Time to first low voltage warning at constant speed (minutes:seconds)",
            "Battery          Ah     Mass change      Normal      Save"]
    previous = [0, 0]
    for size, name in enumerate(SIZES):
        times = []
        for mode in (0, 1):
            b = car.electrical = Electrical(size=size, mode=mode, belt=1, charge=0.2)
            while b.tick < 30000:
                b.step(car, 0.1, 0.8, 22)
                if b.voltage < 11.5:
                    break
            assert b.output == 0 and b.tick < 30000 and b.tick > previous[mode]
            times.append(b.tick)
        assert times[1] > times[0]
        previous = times
        text = [f"{t // 600:2}:{t // 10 % 60:02}" for t in times]
        rows.append(f"{name.title():12}     {b.capacity:2}        {b.extra_mass:+2} kg          {text[0]}      {text[1]}")
    return rows


def audition(path, observe=None):
    """Controlled changes on one V12. Component swaps are compressed for listening."""
    car = Car(0, 0, 0)
    car.gear, car.ignition = 3, Ignition(12)
    car.clutch, car.delivery = Clutch(), Delivery()
    b = car.electrical = Electrical(charge=0.65)
    motor, effects = Engine(67), ElectricalAudio(67)
    hz = 44100
    frames = hz // 10
    pcm = []
    rows = ["V12 electrical.wav    /    20-second bench demonstration, fixed listening position",
            "Time    Condition                    Minimum V     Peak output     Peak demand"]
    for section, name in enumerate(("Start and charge", "Slipping belt", "Broken belt",
                                    "Weak restart at 6% charge", "New pack and belt")):
        if section == 1:
            b.belt = 0.92
        elif section == 2:
            b.belt = 1
        elif section == 3:
            b.charge = 0.06
        elif section == 4:
            b.service(JOBS)
        volts, amps, demand = [], [], []
        for tick in range(40):
            car.clutch.stalled = section == 3 or (section in (0, 4) and tick < 8)
            u = tick / 40 if section not in (0, 4) else max(0, tick - 8) / 32
            load = 0.0 if car.clutch.stalled else 0.23 + 0.61 * float(np.sin(np.pi * u)) ** 2
            car.rpm = 0 if car.clutch.stalled else 1600 + 6200 * load
            b.step(car, 0.1, load, 22)
            a, c, intake, case = motor.render(car, load, frames, hz)
            sounds = effects.render(b, frames, hz)
            centre = 0.18 * intake + 0.16 * case + 0.86 * sounds
            pcm.append(np.column_stack((a + 0.32 * c + centre, c + 0.32 * a + centre)))
            volts.append(b.voltage)
            amps.append(b.output)
            demand.append(b.load)
            if observe:
                observe(section, tick, b)
        if section in (0, 4):
            assert b.voltage > 14 and max(demand) > 120
        if section in (2, 3):
            assert max(amps) == 0
        rows.append(f"{section*4:02} s    {name:26}      {min(volts):5.2f}         {max(amps):5.1f} A        "
                    f"{max(demand):5.1f} A")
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
    gp.pits.schedule(0, [Stop(1, None, 0, repairs=JOBS)])
    b = gp.cars[0].electrical
    for _ in range(1200):
        gp.step()
    assert b.fault == "Broken belt" and b.output == 0 and b.charge < 0.2
    rows = ["Goldstone    /    3 dry laps, Fault Trial, six cars",
            f"07   Broken belt, {b.voltage:.2f} V at {b.load:.1f} A, {b.charge:.1%} remaining."]
    b.select(1)
    twin = start()
    restore(twin, json.loads(json.dumps(snapshot(gp))))
    for _ in range(360):
        gp.step()
        twin.step()
    assert snapshot(gp) == snapshot(twin) and b.mode == 1 and gp.cars[1].electrical.mode == 0
    rows.append("07   Save selected. Restored state and service plan matched after 360 more ticks.")
    # Same start and Save order, but also address the existing batch defect.
    twin.pits.schedule(0, [Stop(1, None, 0, repairs=(*JOBS, "Valves"))])
    repaired = False
    recovered = False
    while not gp.race.done and gp.steps < 50000:
        gp.step()
        visit = gp.pits.visits[0]
        if visit and visit.fitted and not repaired:
            assert visit.repair_seconds == 15 and b.belt < 0.01 and b.charge > 0.99
            rows.append(f"07   Battery and alternator fitted on lap one (+15 s), {b.charge:.1%} charge.")
            b.select(0)
            repaired = True
        if repaired and not visit and b.output >= b.load > 0 and not recovered:
            assert b.voltage > 14
            rows.append(f"07   Back on track, {b.voltage:.2f} V, {b.output:.1f} A supplying {b.load:.1f} A.")
            recovered = True
    assert gp.race.done and repaired and recovered
    rows += ["", "Car     Voltage     Charge    Alternator wear     Result"]
    for i, car in enumerate(gp.cars):
        system = car.electrical
        result = f"P{gp.race.order.index(i)+1}" if gp.race.finish[i] is not None else gp.reasons[i]
        rows.append(f"{i+7:02}     {system.voltage:5.2f} V     {system.charge:6.1%}          {system.wear:5.2%}           {result}")
    while not twin.race.done and twin.steps < 50000:
        twin.step()
        visit = twin.pits.visits[0]
        if visit and visit.fitted:
            twin.cars[0].electrical.select(0)
    assert twin.race.done and twin.race.finish[0] is not None
    assert twin.cars[0].electrical.voltage > 14 and twin.cars[0].electrical.belt < 0.1
    rows += ["", "Repeat from the same checkpoint with valve service (+6 s) added to the electrical stop.",
             f"07   Finished P{twin.race.order.index(0)+1}, {twin.cars[0].electrical.voltage:.2f} V.",
             "Charging work leaves the separate engine batch fault for the manager to address."]
    return rows


if __name__ == "__main__":
    output = ROOT / "output/qa/electrical"
    output.mkdir(exist_ok=True, parents=True)
    lines = [f"DOWNFORCE v{__version__}    /    Electrical systems", "",
             *endurance(), "", *audition(output / "V12 electrical.wav"), "", *race_test(), "", "PASS", ""]
    report = "\n".join(lines)
    (output / "Electrical test.txt").write_text(report, encoding="utf8")
    print(report)
