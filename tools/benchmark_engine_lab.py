"""A workshop comparison and a split specification, six-car Goldstone race."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.career import Career
from downforce.engine_tuning import Tune
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.timed_runs import TimedRun
from downforce.track import Track


def benchmark():
    c = Career(1967, "Wren Racing", laps=3, weather="dry")
    c.sign(0, 0, 30, 2, 3)
    c.sign(1, 1, 20, 1, 1)
    start = c.funds
    before = c.stock.to_dict()
    test = c.test_engine(Tune(1, 1, 0))
    failed = c.test_engine(Tune(2, 2, 2))
    assert test.report.safe and not failed.report.safe and c.stock.to_dict() == before
    c.commission_engine(test)
    c.fit_spec(0, 0, 1)
    c.register()
    c = Career._decode(json.dumps(c.to_dict()))
    assert c.lab.proofs[0] == test and c.stock.pool.current(0).revision == 1
    lines = [
        f"DOWNFORCE v{__version__}   /   Wren Racing   /   1967 Goldstone",
        "",
        "3.0 L V12   /   Standard mode   /   20 °C ambient   /   25 full-load holds",
        "Spec A is stock. Spec B uses cam +1, compression +1, moving parts 0.",
        "",
        "Spec     Peak hp     Peak Nm    Peak fuel*    Coolant     Oil    Test wear",
    ]
    for name, report in (("A", test.baseline), ("B", test.report)):
        p = report.peak
        lines.append(f"{name}      {p.hp:9.2f}   {report.torque.nm:9.2f}   {p.fuel:8.2f}    "
                     f"{p.coolant:7.2f}    {p.oil:6.2f}     {report.wear:6.2%}")
    lines.extend([
        "* Fuel flow in kg/h and temperatures in °C at peak power.",
        f"Extreme build (+2 / +2 / +2) rejected. {failed.report.warning}",
        f"Two tests, production and one installation cost £{(start - c.funds) * 1000:,}.",
        "",
        " RPM     A hp     B hp     A Nm     B Nm    B kg/h    B water    B oil",
    ])
    for a, b in zip(test.baseline.points, test.report.points, strict=True):
        lines.append(f"{a.rpm:5}  {a.hp:7.2f}  {b.hp:7.2f}  {a.nm:7.2f}  {b.nm:7.2f}"
                     f"    {b.fuel:6.2f}     {b.coolant:6.2f}   {b.oil:6.2f}")
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    s = c.season
    q = TimedRun(practice, s.round_seed(), True, engines=s.engine_allocation(), **s.race_options())
    while not q.done and q.elapsed < 600:
        q.step()
    assert q.done and all(t is not None for t in q.best)
    q.finish_sets()

    def start_race():
        return GrandPrix(practice, s.laps, s.round_seed(), order=q.order, allocation=q.allocation,
                         engines=q.engines, surface=q.surface, **s.race_options())

    gp = start_race()
    for _ in range(1800):
        gp.step()
    twin = start_race()
    restore(twin, json.loads(json.dumps(snapshot(gp))))
    for _ in range(360):
        gp.step()
        twin.step()
    assert snapshot(gp) == snapshot(twin)
    while not gp.race.done and gp.steps < 48000:
        gp.step()
    assert gp.race.done
    c.record(gp, q)
    c = Career._decode(json.dumps(c.to_dict()))
    lines += ["", "Dry qualifying and three race laps. Drivers and traffic differ between cars.",
              "Car   Engine    Spec    Qualifying    Finish     Total km    Wear"]
    for i in range(6):
        unit = gp.engines.current(i)
        placing = f"P{gp.race.order.index(i) + 1}" if gp.race.finish[i] is not None else "DNF"
        lines.append(f" {7+i:02}    {unit.serial}        {unit.spec}      {q.best[i]:7.3f} s     {placing:3}"
                     f"       {unit.km:6.2f}    {unit.severity:6.2%}")
    assert c.stock.pool.current(0).tune == test.tune
    assert c.stock.pool.current(1).tune == Tune()
    lines.extend(["", "Mid-race reload matched for 360 further ticks.",
                  "Both engine specifications carried into round two.", "", "PASS", ""])
    return "\n".join(lines)


if __name__ == "__main__":
    report = benchmark()
    output = ROOT / "output/qa/engine_lab/Dyno test.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf8")
    print(report)
