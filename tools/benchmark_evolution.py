"""A reproducible Goldstone weekend. Observe tyre paths, release choices and a shower."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    sys.path.insert(0, str(ROOT))

from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.timed_runs import TimedRun
from downforce.track import Track


def benchmark():
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    if practice.error:
        raise RuntimeError(practice.error)
    rows = [
        "DOWNFORCE    /    Goldstone    /    Track evolution",
        "Six cars, dry practice and qualifying, three-lap Grand Prix with showers.",
        "Car 07 runs early. Car 08 waits for the four rival cars.",
        "",
        "Session               Time    Rubber   Marbles    Water   Most pickup",
    ]
    peak = 0

    def measure(run, stage):
        line, debris = run.surface.profile()
        elapsed = run.race.elapsed if hasattr(run, "race") else run.elapsed
        pickup = max(max(c.pickup) for c in run.cars)
        rows.append(
            f"{stage:<20} {elapsed:5.1f}s   {line.mean():6.1%}    {debris.mean():6.1%}"
            f"   {run.weather.water:6.1%}      {pickup:6.1%}"
        )
        return float(line.mean())

    def tick(run):
        nonlocal peak
        run.step()
        if run.pack.ticks % 12 == 0:
            peak = max(peak, *(max(c.pickup) for c in run.cars))
        if run.pack.ticks > 450 / DT:
            raise RuntimeError("Session took too long")

    seed = 1967
    fp = TimedRun(practice, seed, laps=1)
    assert measure(fp, "Practice opens") == 0.0
    while not fp.done:
        tick(fp)
    practice_level = measure(fp, "Practice ends")
    q = TimedRun(
        practice,
        seed,
        qualifying=True,
        release=(0, 2),
        surface=fp.surface,
        learned=[len(t) for t in fp.times],
        allocation=fp.allocation,
    )
    assert measure(q, "07 released") == practice_level
    while q.status[1] == "WAIT":
        tick(q)
    late = measure(q, "08 released")
    while not q.done:
        tick(q)
    level = measure(q, "Qualifying ends")
    assert 0 < practice_level < late < level and all(q.best)
    assert q.surface.grid[:, :, 2].max() > 0
    gp = GrandPrix(
        practice,
        3,
        seed,
        weather="showers",
        reliability="off",
        order=q.order,
        surface=q.surface,
        allocation=q.allocation,
        learned=q.learned,
    )
    assert measure(gp, "Starting grid") == level
    lowest = level
    while not gp.race.done:
        tick(gp)
        if gp.steps and gp.steps % 2400 == 0:
            lowest = min(lowest, measure(gp, "Grand Prix"))
    measure(gp, "Chequered flag")
    assert all(gp.race.finish) and lowest < level and peak > 0
    rows.extend(
        (
            "",
            "Rubber and marbles are mean local concentrations along the lap, on a 0 to 100% scale.",
            "Water is the mean film on the route. Pickup is the highest reading on any wheel.",
            f"Peak pickup sampled over the weekend was {peak:.1%}.",
            "PASS    6 classified finishers. Rubber carried through both sessions and washed away in rain.",
        )
    )
    return "\n".join(rows) + "\n"


if __name__ == "__main__":
    report = benchmark()
    folder = ROOT / "output/qa/evolution"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Evolution.txt").write_text(report, encoding="utf8")
    print(report)
