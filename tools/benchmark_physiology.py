"""Repeatable workload comparison and a six-driver GP with save and restart."""

import json
import sys
from math import sin
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.engine_pool import EnginePool
from downforce.grand_prix import GrandPrix
from downforce.physiology import STINT_TEST, DriverCondition
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.technology import standard
from downforce.track import Track
from downforce.turbo_era import EraGrid


def exercise(*, pace=2, assisted=False, auto=True, ambient=34, seconds=1200):
    """Repeat the same braking, steering and lateral loads on a simulated rig."""
    f = DriverCondition("Kit Arden", 1994, auto=auto)
    car = SimpleNamespace(rack=SimpleNamespace(), hydraulics=SimpleNamespace(),
                          thermal=SimpleNamespace(coolant=95), turbo=None)
    for tick in range(seconds * 10):
        t = tick % 100
        car.speed = 32 if t < 40 else 55
        car._lat_g = 1.9 * sin(t * 0.0785) if t < 40 else 0.12
        car.hydraulics.pedal = 0.78 if t >= 87 else 0.0
        car._long_g = -2.1 * car.hydraulics.pedal
        car.rack.effort = (1.8 + 6.4 * abs(car._lat_g)) * (0.40 if assisted else 1.0)
        f.advance(car, 0.1, ambient=ambient, sun=0.87, rain=0, pace=pace)
    return f


def comparison():
    rows = ["20-minute test    /    identical braking and lateral loads, 1994 specification",
            "Driver           Core     Sweat   Drink   Reserve   Arms   Legs   Neck   Fatigue   Focus loss"]
    cases = (("Push", {}), ("No drinks", {"auto": False}), ("Save", {"pace": 0}),
             ("Assisted", {"assisted": True}), ("Cool air", {"ambient": 17}))
    results = []
    for name, options in cases:
        f = exercise(**options)
        results.append(f)
        rows.append(f"{name:14}  {f.core:4.1f} C   {f.sweat:.2f} L  {f.swallowed:.2f} L   {f.hydration:4.0%}"
                    f"     {f.arms:4.0%}   {f.legs:4.0%}   {f.neck:4.0%}     {f.fatigue:4.0%}      {f.impairment:4.0%}")
    push, dry, save, assisted, cool = results
    assert dry.deficit > push.deficit and push.bottle < dry.bottle and dry.core > push.core
    assert save.fatigue < push.fatigue and save.impairment < push.impairment
    assert assisted.arms < push.arms and cool.core < push.core
    return rows


def race_test(observe=None):
    p = Practice(Track(ROOT / "circuits/Goldstone.png"))
    p.run()

    def start():
        return GrandPrix(p, 3, 1967, weather="dry", engines=EnginePool(), era=EraGrid(1986, True),
                         wings=(standard(3),) * 6, reliability="off", fitness_setup=STINT_TEST)

    gp = start()
    a, b = [c.physio for c in gp.cars[:2]]
    assert a.fault == "Heavy arms" and not b.fault
    rows = ["Goldstone    /    1986 stint test, 3 dry laps, six cars, mechanical failures off",
            "07 starts hot and tired. 08 starts rested. Both have a standard 0.8 L bottle.",
            "Seconds   Car   Pulse     Core    Reserve    Bottle     Arms    Fatigue   Focus loss"]

    def record():
        for i, driver in enumerate((a, b)):
            rows.append(f"{gp.race.elapsed:6.1f}     0{7+i}   {driver.heart:3.0f} bpm   {driver.core:4.1f} C"
                        f"    {driver.hydration:4.0%}     {driver.bottle:.2f} L    {driver.arms:4.0%}"
                        f"     {driver.fatigue:4.0%}       {driver.impairment:4.0%}")

    record()
    initial = a.impairment
    twin = None
    while not gp.race.done and gp.steps < 48000:
        gp.step()
        if twin is not None:
            twin.step()
        if not gp.steps:
            continue
        if gp.steps == 1200:
            gp.set_pace(0, 0)
            assert a.drink() > 0
        elif gp.steps == 1800:
            twin = start()
            restore(twin, json.loads(json.dumps(snapshot(gp), allow_nan=False)))
        elif gp.steps == 2160:
            assert snapshot(gp) == snapshot(twin)
            twin = None
        elif gp.steps == 4800:
            a.auto = True
        if gp.steps % 3600 == 0:
            record()
        if observe and gp.steps % 60 == 0:
            observe(gp)
    assert gp.race.done and gp.steps >= 4800 and a.impairment < initial and a.swallowed >= 0.1
    assert all(c.physio.tick for c in gp.cars)
    record()
    rows.extend(("", "10 s   07 instructed to save and take a 100 ml drink.",
                 "15 s   Saved during absorption. Restored state matched after 360 more physics ticks.",
                 "40 s   Automatic drinks enabled for 07."))
    for i in gp.race.order:
        result = f"P{gp.race.order.index(i)+1}" if gp.race.finish[i] is not None else gp.reasons[i]
        rows.append(f"{i+7:02}   {gp.field[i].name:18}   {result}")
    return rows


if __name__ == "__main__":
    output = ROOT / "output/qa/fitness"
    output.mkdir(exist_ok=True, parents=True)
    lines = [f"DOWNFORCE v{__version__}    /    Driver physiology", "", *comparison(), "",
             *race_test(), "", "PASS", ""]
    report = "\n".join(lines)
    (output / "Driver test.txt").write_text(report, encoding="utf8")
    print(report)
