"""Goldstone, same 1996 grid with and without a pit-wall recommendation."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__, intelligence, mechanics, strategists
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import Stop
from downforce.technology import standard
from downforce.track import Track
from downforce.turbo_era import EraGrid


def grid(practice):
    return GrandPrix(
        practice, 6, 1996, [[Stop(0, 1, 6), Stop(2, 2, 6)] for _ in range(2)],
        [1, 1], "dry", "off", wings=(standard(3),) * 6, era=EraGrid(1996, False),
        mechanics_setup=mechanics.build(1967).record(), strategist_setup=strategists.build(1996).record(),
    )


def run():
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    gp = grid(practice)
    lines = [f"DOWNFORCE v{__version__}    /    Live race strategy",
             "Goldstone   1996   6 laps   Dry   6 cars   Both team cars booked for lap 2", ""]
    for _ in range(1320):
        gp.step()
    saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
    options = [intelligence.analyse(gp, i) for i in range(2)]
    assert snapshot(gp) == saved
    car = next(i for i, a in enumerate(options) if a.call == "EXTEND")
    choice = options[car]
    lines.append(f"{gp.intel.team[0].name}   Car {7+car:02}   {choice.reason}")
    lines.append(f"Proposed lap {choice.lap}. Estimated saving {choice.gain:.2f}s.")
    lines.append("")
    times = []
    for accept in (False, True):
        race = grid(practice)
        restore(race, saved)
        assert intelligence.analyse(race, car) == choice
        if accept:
            wall = SimpleNamespace(phase="live", gp=race)
            assert intelligence.accept(wall, car)
            assert race.pits.target(car) == 3 and race.pits.target(1 - car) == 2
            other = grid(practice)
            restore(other, json.loads(json.dumps(snapshot(race), allow_nan=False)))
            for _ in range(600):
                other.step()
                race.step()
            assert snapshot(race) == snapshot(other)
        for _ in range(120 * 440):
            race.step()
            if race.race.done:
                break
        assert race.race.done and all(race.intel.acted[i] for i in range(2, 6))
        label = "ACCEPT" if accept else "ORIGINAL PLAN"
        lines.append(label)
        total = 0.0
        for i in (0, 1):
            assert race.pits.history[i]
            for stop in race.pits.history[i]:
                total += stop.loss
                lines.append(f"  {7+i:02}  lap {stop.lap:02}   queue {stop.wait:.2f}s   pit loss {stop.loss:.2f}s")
        times.append(total)
        lines.append(f"  Combined pit loss {total:.2f}s")
        print(label, total, flush=True)
    lines += ["", f"Measured saving {times[0]-times[1]:.2f}s across both cars.",
              "Same live checkpoint. Accepted plan verified for 600 steps after resuming.", "PASS"]
    assert times[0] > times[1]
    path = ROOT / "output/qa/strategy/Strategy test.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    run()
