"""Compare a rotating set of engines to a single unit over a Goldstone weekend."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.engine_pool import MODES, EnginePool
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.timed_runs import TimedRun
from downforce.track import Track


def readings(lines, label, stock):
    for i in range(2):
        unit = stock.current(i)
        lines.append(
            f"{label:<13} {unit.serial}   {MODES[stock.modes[i]]:<14} {unit.km:7.2f}"
            f"   {unit.seconds:6.1f}   {unit.severity:6.2%}   {unit.worst:<12} {unit.life_km:6.1f}"
        )


def timed(practice, stock, qualifying=False, **options):
    run = TimedRun(practice, 1967, qualifying, engines=stock, laps=1, **options)
    while not run.done and run.elapsed < 600:
        run.step()
    assert run.done and all(t is not None for t in run.best), run.reasons
    run.finish_sets()
    return run


def benchmark():
    lines = [
        f"DOWNFORCE v{__version__}   /   Weekend engine life   /   Goldstone",
        "",
        "Dry, seed 1967. One practice flyer, three qualifying attempts, three race laps.",
        "Car 07 rotates the three units. Car 08 stays on its practice engine.",
        "Life is the estimated km remaining at Standard. Wear is the highest measured wear.",
        "",
        "Session       Unit   Mode                km        s     Wear    Limiting part  Life",
    ]
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    free = timed(practice, EnginePool())
    readings(lines, "Practice", free.engines)
    stock = free.engines.copy()
    stock.work(0, 1, "Fit")
    stock.modes[0] = 3
    q = timed(practice, stock, True, allocation=free.allocation, surface=free.surface)
    readings(lines, "Qualifying", q.engines)
    assert q.engines.current(1).km > free.engines.current(1).km > 0
    # Removing 07-1 adds its own log entry. Its readings must then stop changing.
    assert q.engines.units[0][0].to_dict() == stock.units[0][0].to_dict()
    assert stock.units[0][0].km == free.engines.current(0).km
    stock = q.engines.copy()
    stock.work(0, 2, "Fit")
    stock.modes[0] = 1

    def grid():
        return GrandPrix(practice, 3, 1967, order=q.order, engines=stock, allocation=q.allocation,
                         surface=q.surface)

    gp = grid()
    readings(lines, "On grid", gp.engines)
    assert gp.engines.current(0).severity == 0 < gp.engines.current(1).severity
    assert gp.engines.funds[0] == 21600 and gp.engines.minutes[0] == 300
    for _ in range(1650):
        gp.step()
    state = json.loads(json.dumps(snapshot(gp), allow_nan=False))
    twin = grid()
    restore(twin, state)
    for _ in range(360):
        gp.step()
        twin.step()
    assert snapshot(twin) == snapshot(gp)
    while not gp.race.done and gp.steps < 48000:
        gp.step()
    assert gp.race.done and all(t is not None for t in gp.race.finish), gp.reasons
    readings(lines, "Finish", gp.engines)
    lines += [
        "",
        "Two swaps cost £2,400 and 60 minutes in total.",
        "All six finished. A mid-race reload reproduced the next 360 ticks exactly.",
        "Final stock, including unused spares",
    ]
    for i in range(2):
        for unit in gp.engines.units[i]:
            lines.append(
                f"  {unit.serial}  {unit.km:6.2f} km  {unit.seconds:6.1f} s   "
                f"{unit.overrevs} over-revs   {unit.severity:6.2%} wear"
            )
    return "\n".join([*lines, "", "PASS", ""])


if __name__ == "__main__":
    report = benchmark()
    output = ROOT / "output/qa/engine_life/Engine life.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf8")
    print(report)
