"""Play both sides of the 1991 Goldstone title dispute from one checkpoint."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__, politics
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.technology import standard
from downforce.track import Track
from downforce.turbo_era import EraGrid


def compare():
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    desk = SimpleNamespace(phase="entry", politics=politics.exhibition())
    politics.order(desk, 0, "equal")
    politics.order(desk, 0, "title")
    politics.order(desk, 1, "reassure")

    def start():
        return GrandPrix(practice, 3, 1994, weather="dry", reliability="off",
                         era=EraGrid(1991, False), wings=(standard(3),) * 6,
                         politics_setup=desk.politics.to_dict())

    a = start()
    b = start()
    saved = json.loads(json.dumps(snapshot(a), allow_nan=False))
    restore(b, saved)
    assert a.politics.priority == b.politics.priority == 0
    for _ in range(480):
        a.step()
        b.step()
    assert snapshot(a) == snapshot(b)
    b.order(0, "hold")
    assert b.tactics[0] == "hold" and b.politics.verdict[0] == "broken"
    assert b.politics.priority == -1 and not a.politics.verdict[0]
    lines = ["Goldstone 1991    /    Three dry laps, six cars, failures off",
             "Arden leads Bellini 36 points to 27. Bellini has the number one contract.",
             "Choose equal status, back Arden for the title and reassure Bellini.",
             "Save on the grid. Reload and confirm identical state after 480 physics steps.",
             "A lets Arden race. B orders Arden to hold position.",
             "", "Race    Pledge    Satisfaction    Trust     Arden     Bellini"]
    for label, gp in (("A", a), ("B", b)):
        while not gp.race.done and gp.steps < 48000:
            gp.step()
        assert gp.race.done
        p = gp.politics
        assert all(gp.race.finish[i] is not None for i in (0, 1))
        lines.append(f"{label:8}{p.verdict[0]:10}{p.satisfaction[0]:>8.0%}  "
                     f"{gp.relationships.trust[0]:>12.0%}     P{gp.race.order.index(0)+1}        "
                     f"P{gp.race.order.index(1)+1}")
    assert a.politics.verdict[0] == "kept" and b.politics.verdict[0] == "broken"
    assert a.politics.satisfaction[0] > b.politics.satisfaction[0]
    assert a.relationships.trust[0] > b.relationships.trust[0]
    return lines


if __name__ == "__main__":
    report = "\n".join([f"DOWNFORCE v{__version__}    /    Team politics", "", *compare(), "", "PASS", ""])
    path = ROOT / "output/qa/politics/Politics test.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report, encoding="utf8")
    print(report)
