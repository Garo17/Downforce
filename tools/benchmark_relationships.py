"""Replay a real Goldstone team order and compare the two outcomes from one save."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__, relationships
from downforce.championship import Season
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.technology import standard
from downforce.track import Track
from downforce.turbo_era import EraGrid


def issue(gp, i, job):
    relationships.order(SimpleNamespace(phase="live", gp=gp), i, job)


def comparison():
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    season = Season(1994, 3, "dry", "off")
    season.set_formula(EraGrid(1989, False))
    season.relationship_setup = relationships.exhibition()

    def start():
        return GrandPrix(practice, season.laps, season.round_seed(), reliability="off",
                         era=season.formula, wings=(standard(3),) * 6,
                         relationship_setup=season.relationship_setup)

    first = start()
    rel = first.relationships
    issue(first, 0, "yield")
    assert rel.signal[0] == "refuse_yield" and first.tactics[0] == "race"
    issue(first, 0, "talk")
    issue(first, 0, "loan")
    assert rel.loan == 0 and rel.owed < 0
    while first.steps < 7200 and rel.owed < 0 and not first.race.done:
        first.step()
    assert rel.owed == 1
    lines = ["Goldstone, 1989    /    Three dry laps, six cars, failures off",
             "07 refuses a direct swap, then accepts a loan after a conversation.",
             f"{first.race.elapsed:.2f} s    08 takes the place. Save and reload with the promise outstanding."]
    other = start()
    restore(other, json.loads(json.dumps(snapshot(first), allow_nan=False)))
    for _ in range(480):
        first.step()
        other.step()
    assert snapshot(first) == snapshot(other)
    lines.append(f"{first.race.elapsed:.2f} s    Same state after 480 steps. A requests the return. B tells 08 to push and 07 to ease off.")
    issue(first, 1, "return")
    assert first.tactics[1] == "yield"
    other.set_pace(1, 2)
    other.set_pace(0, 0)
    for gp, label in ((first, "A"), (other, "B")):
        r = gp.relationships
        while not gp.race.done and gp.steps < 48000:
            before = r.owed
            gp.step()
            if before >= 0 and r.signal[0] == "kept":
                lines.append(f"{gp.race.elapsed:.2f} s    Place returned on track.")
        assert gp.race.done and r.settled
        book = Season.from_dict(season.to_dict())
        result = book.record(gp)
        assert all(x is not None for x in result.finish[:2])
        saved = Season.from_dict(json.loads(json.dumps(book.to_dict(), allow_nan=False)))
        assert saved.relationship_setup == r.after_race(result)
        pair = relationships.History(saved.relationship_setup).pair(0, 1)
        lines.extend(["", f"Race {label}    /    07 P{result.order.index(0)+1}, 08 P{result.order.index(1)+1}",
                      (f"Next round    07 trust {r.trust[0]:.0%}    Respect {pair.respect:.0%}    "
                       f"Rivalry {pair.rivalry:.0%}")])
    assert rel.trust[0] > other.relationships.trust[0]
    assert other.relationships.signal[0] == "broken"
    return lines


if __name__ == "__main__":
    report = "\n".join([f"DOWNFORCE v{__version__}    /    Team relations", "", *comparison(), "", "PASS", ""])
    path = ROOT / "output/qa/relationships/Team test.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report, encoding="utf8")
    print(report)
