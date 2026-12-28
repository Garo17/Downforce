"""Compare coaching on the same pressure trace, then replay a real GP1 race."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__, psychology
from downforce.championship import Season
from downforce.grand_prix import FIELD, GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.technology import standard
from downforce.track import Track
from downforce.turbo_era import EraGrid


def compare():
    lines = ["Controlled comparison    /    20 seconds defending against the same challenge",
             "Debug readings are game values. Driver traits remain hidden on the pit wall.",
             "Driver           Call               Pressure    Frustration   Attention loss   Attitude"]
    for i, calls in enumerate((("quiet", "calm", "press"), ("quiet", "focus", "home"))):
        results = []
        for job in calls:
            d = FIELD[i]
            m = psychology.Mind(d.name, psychology.Temperament.for_driver(d), *psychology.PRESSURE_TEST[i])
            m.tell(job)
            for _ in range(40):
                m.advance(0.63, "Car closing")
            lines.append(f"{d.name:17}{psychology.ORDERS[job]:19}{m.pressure:6.0%}{m.frustration:14.0%}"
                         f"{m.strain:16.0%}        {m.mood}")
            results.append(m)
        normal, advised, other = results
        if i == 0:
            assert advised.pressure < normal.pressure < other.pressure
        else:
            assert advised.strain < normal.strain and other.commitment < normal.commitment
    return lines


def race_test():
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    season = Season(1967, 3, "dry", "off")
    season.set_formula(EraGrid(1988, True))

    def start():
        return GrandPrix(practice, season.laps, season.round_seed(), reliability="off",
                         era=season.formula, wings=(standard(3),) * 6, mind_setup=psychology.PRESSURE_TEST)

    gp = start()
    a, b = (c.mind for c in gp.cars[:2])
    lines = ["Goldstone    /    1988 pressure test, three dry laps, six cars, failures off",
             "From lights out, 07 gets Calm down and 08 gets Stay focused.",
             "Time       Car   Attitude           Track cue                Call"]
    a.tell("calm")
    b.tell("focus")
    twin = None
    while not gp.race.done and gp.steps < 48000:
        gp.step()
        if twin:
            twin.step()
            if gp.steps == 1560:
                assert snapshot(gp) == snapshot(twin)
                twin = None
        if gp.countdown:
            continue
        if gp.steps == 1200:
            twin = start()
            restore(twin, json.loads(json.dumps(snapshot(gp), allow_nan=False)))
        if gp.steps in (0, 600, 1200, 2400, 5400, 7200, 10800) or gp.race.done:
            for i, m in enumerate((a, b)):
                lines.append(f"{gp.race.elapsed:6.1f}     0{i+7}    {m.mood:19}{m.cue:25}{psychology.ORDERS[m.order]}")
    assert gp.race.done and gp.steps > 5400
    assert all(c.mind.remaining == 0 for c in gp.cars)
    assert all(f is not None for f in gp.race.finish)
    result = season.record(gp)
    recovered = Season.from_dict(json.loads(json.dumps(season.to_dict(), allow_nan=False)))
    rows = psychology.for_round(recovered)
    assert rows is not None
    assert tuple(row[:2] for row in rows) == season.driver_form
    lines.extend(["", "Saved at 10 s. The next 360 physics steps matched the original race.",
                  "Signed off and reloaded. The next round kept all six drivers' confidence and morale.", ""])
    for rank, i in enumerate(result.order, 1):
        lines.append(f"P{rank}    {i+7:02}   {gp.field[i].name:18} {result.finish[i]:7.3f} s")
    return lines


if __name__ == "__main__":
    report = "\n".join([f"DOWNFORCE v{__version__}    /    Driver psychology", "", *compare(), "",
                          *race_test(), "", "PASS", ""])
    path = ROOT / "output/qa/psychology/Pressure test.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report, encoding="utf8")
    print(report)
