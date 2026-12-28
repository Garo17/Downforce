"""Render the game's V12 and run the fault trial with a real service stop."""

import json
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.cooling import Cooling
from downforce.engine_audio import Engine
from downforce.engine_pool import EnginePool
from downforce.grand_prix import GrandPrix
from downforce.ignition import Ignition
from downforce.internals import EngineInternals
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import Stop
from downforce.track import Track
from downforce.vehicle import Car


def demonstration(path):
    """One continuous crank and one gain setting across four five-second runs."""
    car = Car(0, 0, 0)
    car.gear, car.clutch = 3, None
    car.thermal, car.internals = Cooling(), EngineInternals()
    car.ignition = spark = Ignition(12)
    engine = Engine(67)
    hz = 44100
    blocks, rows = [], []
    for k, label in enumerate(("Healthy", "Intermittent", "Cylinder 4 out", "Fresh plugs")):
        if k == 1:
            spark.plugs[3].wear = 0.90
        elif k == 2:
            spark.plugs[3].wear = 1.0
        elif k == 3:
            spark.service(("Plugs",))
        drops = 0
        for tick in range(50):
            # Repeat the same throttle and RPM schedule for each comparison.
            sweep = (1 - np.cos(2 * np.pi * tick / 50)) / 2
            car.rpm = 3100 + 4050 * float(sweep)
            load = 0.58 + 0.36 * float(sweep)
            spark.step(car, 0.1, 1, load, 7)
            drops += bool(spark.miss_mask)
            for _ in range(5):
                left, right, intake, case = engine.render(car, load, hz // 50, hz)
                centre = 0.16 * intake + 0.12 * case
                blocks.append(np.column_stack((left + 0.35 * right + centre, right + 0.35 * left + centre)))
        rows.append(f" {k * 5:02} s    {label:17}    {drops:2} / 50      {(1 - drops / 600):6.2%}")
        assert (0 < drops < 50) if k == 1 else drops == (50 if k == 2 else 0)
    pcm = np.concatenate(blocks)
    assert np.all(np.isfinite(pcm)) and pcm.shape == (hz * 20, 2)
    fade = np.linspace(0, 1, hz // 50)[:, None]
    pcm[:len(fade)] *= fade
    pcm[-len(fade):] *= fade[::-1]
    with wave.open(str(path), "wb") as stream:
        stream.setparams((2, 2, hz, 0, "NONE", "PCM"))
        stream.writeframes(np.round(pcm / np.max(np.abs(pcm)) * 30000).astype("<i2").tobytes())
    return rows


def trial():
    session = Practice(Track(ROOT / "circuits/Goldstone.png"))
    session.run()

    def race():
        return GrandPrix(session, 3, 1967, weather="dry", reliability="trial", engines=EnginePool())

    gp = race()
    gp.pits.schedule(0, [Stop(1, None, 0, repairs=("Plugs",))])
    for _ in range(1560):
        gp.step()
    before = gp.cars[0].ignition.plugs[3]
    assert before.misses
    twin = race()
    restore(twin, json.loads(json.dumps(snapshot(gp))))
    for _ in range(360):
        gp.step()
        twin.step()
    assert snapshot(gp) == snapshot(twin)
    while not gp.race.done and gp.steps < 48000:
        gp.step()
    assert gp.race.done and any("Plugs" in work for _, work in gp.health[0].repairs)
    after = gp.engines.current(0).ignition.plugs[3]
    assert after.wear < before.wear and after.misses == 0
    rows = ["", "Goldstone   /   Fault Trial   /   3 dry laps", "",
            "07 starts with a worn fourth plug. The mechanics change the plugs on lap one.",
            "The trial also includes a separate valve fault. A plug service cannot repair it.",
            f"Removed plug    {before.wear:.2%} wear     {before.misses} estimated missed firings",
            f"New plug        {after.wear:.2%} wear     {after.misses} estimated missed firings",
            "The race and a restored copy matched for 360 further physics ticks.", "",
            "Car   Cylinders   Plug wear   Coil wear   Distributor   Leads     Finish"]
    for i, car in enumerate(gp.cars):
        s = car.ignition
        place = f"P{gp.race.order.index(i) + 1}" if gp.race.finish[i] is not None else gp.reasons[i]
        rows.append(f" {7+i:02}       {s.count:2}       {max(p.wear for p in s.plugs):6.2%}      {s.coil:6.2%}"
                    f"       {s.distributor:6.2%}     {s.wiring:6.2%}    {place}")
    return rows


if __name__ == "__main__":
    output = ROOT / "output/qa/ignition"
    output.mkdir(exist_ok=True, parents=True)
    lines = [f"DOWNFORCE v{__version__}   /   Spark and ignition", "",
             "V12 ignition.wav   /   3,100 to 7,150 rpm   /   one continuous synthesis",
             " Time    Condition             Dropouts     Mean torque retained",
             *demonstration(output / "V12 ignition.wav"),
             "A dropout is one tenth of a second with one cylinder missing.",
             *trial(), "", "PASS", ""]
    report = "\n".join(lines)
    (output / "Ignition test.txt").write_text(report, encoding="utf8")
    print(report)
