"""Reproducible GP1 engine calibration and six-car Goldstone acceptance run."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.career import Career
from downforce.engine_specs import V12
from downforce.engine_tuning import Tune, dyno
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.turbo_era import EraGrid


def benchmark():
    lines = [
        f"DOWNFORCE v{__version__}   /   Combustion test   /   Goldstone",
        "",
        "Standard map, full load, identical hardware within each group.",
        "Figures at peak power except for cumulative wear and maximum knock index.",
        "Fuel flow in kg/h. Spark in degrees BTDC. Coolant in degrees C.",
    ]
    designs = [("Stock", Tune()), ("Economy", Tune(mixture=-1)), ("Late", Tune(ignition=-1)),
               ("Advance", Tune(ignition=1)), ("Sprint", Tune(mixture=1, ignition=1)),
               ("Limit", Tune(mixture=-2, ignition=2))]
    turbo = EraGrid(1986, True)
    for title, engine, hp in (("1967 V12", V12, 440),
                              ("1986 turbo", turbo.engines[0], 440 * turbo.power_factor(0))):
        lines.extend(["", title, "Design   Trim  Spark    hp   kg/h    AFR   BTDC   Eff.   Water    Wear   Knock   Result"])
        for name, tune in designs:
            report = dyno(engine, hp, tune)
            p = report.peak
            r = p.combustion
            knock = max(q.combustion.knock for q in report.points)
            lines.append(f"{name:8} {tune.mixture * 3:+3}%  {tune.ignition * 2:+3}  {p.hp:6.1f} "
                         f"{p.fuel:6.1f}  {r.afr:5.2f}  {r.advance:5.1f}  {r.efficiency:5.1%}  "
                         f"{p.coolant:5.1f}  {report.wear:6.2%}  {knock:6.1%}   {report.warning or 'OK'}")
            if name == "Stock":
                base = p
            elif name == "Economy":
                assert p.fuel < base.fuel and p.hp < base.hp
            elif name == "Sprint":
                assert p.hp > base.hp and p.fuel > base.fuel and report.safe
            elif name == "Limit":
                assert "Knock" in report.warning

    career = Career(1967, "Wren Racing", laps=3, weather="dry")
    career.sign(0, 0, 30, 2, 3)
    career.sign(1, 1, 20, 1, 1)
    sprint = Tune(mixture=1, ignition=1)
    career.commission_engine(career.test_engine(sprint))
    career.fit_spec(0, 0, 1)
    career.register()
    season = career.season
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    pool = season.engine_allocation()
    pool.trims[1] = (-1, 0)
    q = TimedRun(practice, season.round_seed(), True, engines=pool, **season.race_options())
    while not q.done and q.elapsed < 600:
        q.step()
    assert q.done and all(t is not None for t in q.best)
    q.finish_sets()

    def start():
        return GrandPrix(practice, season.laps, season.round_seed(), order=q.order, allocation=q.allocation,
                         engines=q.engines, surface=q.surface, **season.race_options())

    gp = start()
    assert gp.stints[0].spec_fuel == 1.03 and gp.stints[1].spec_fuel == 0.97
    for _ in range(1800):
        gp.step()
    other = start()
    restore(other, json.loads(json.dumps(snapshot(gp))))
    for _ in range(360):
        gp.step()
        other.step()
    assert snapshot(gp) == snapshot(other)
    while not gp.race.done and gp.steps < 48000:
        gp.step()
    assert gp.race.done
    career.record(gp, q)
    saved = Career._decode(json.dumps(career.to_dict()))
    assert saved.stock.pool.current(0).tune == sprint and saved.stock.pool.current(1).tune == Tune()
    assert saved.stock.pool.trims == [(0, 0)] * 6
    lines += ["", "1967 dry qualifying and three race laps. Traffic and drivers differ.",
              "07 uses the Sprint specification. 08 runs stock with a -3% weekend trim.",
              "Car   Spec   Qualifying    Finish   Fuel left (units)   Engine km"]
    for i in range(6):
        unit = gp.engines.current(i)
        result = f"P{gp.race.order.index(i) + 1}" if gp.race.finish[i] is not None else "DNF"
        lines.append(f" {7+i:02}      {unit.spec}     {q.best[i]:7.3f} s      {result:3}         "
                     f"{gp.stints[i].fuel:6.3f}           {unit.km:6.2f}")
    lines.extend(["", "Mid-race reload matched for another 360 physics ticks.",
                  "Round two retained the drawings and cleared the weekend trims.", "", "PASS", ""])
    return "\n".join(lines)


if __name__ == "__main__":
    report = benchmark()
    output = ROOT / "output/qa/combustion/Combustion test.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf8")
    print(report)
