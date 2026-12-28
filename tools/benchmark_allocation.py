"""Goldstone weekend with a scrubbed grid set and one reserved sprint set."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    sys.path.insert(0, str(ROOT))

from downforce.allocation import Allocation
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.strategy import Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track


def complete(run):
    for _ in range(round(420 / DT)):
        if run.done:
            return
        run.step()
    raise RuntimeError("Timed session exceeded seven simulated minutes.")


def benchmark():
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    if practice.error:
        raise RuntimeError(practice.error)
    seed = 1967
    stock = Allocation()
    stock.sets[0]["SS01"].reserve = "race"
    lines = [
        "DOWNFORCE    /    Goldstone    /    Tyre store",
        "Dry weekend, six drivers. 07 holds SS01 for race day and reuses S01 on the grid.",
        "08 keeps the grid set through a fuel stop. Life refers to the most worn tread section.",
        "",
        "Stage            Car    Set      Laps       km   Life   Cycles   Run history",
    ]

    def reading(stage, i, tyre):
        lines.append(
            f"{stage:16}  {7 + i:02}   {tyre.code:>4}   {tyre.age:7.2f}  {tyre.km:7.2f}  "
            f"{tyre.life:5.1%}     {tyre.cycles:3}   " + " > ".join(tyre.history)
        )

    fp = TimedRun(practice, seed, laps=1, allocation=stock, picks=["S01", "S02"])
    complete(fp)
    for i in (0, 1):
        reading("Practice", i, fp.allocation.sets[i][fp.stints[i].set_id])
    used = fp.allocation.sets[0]["S01"]
    assert used.cycles and used.life < 1 and used.km > 0
    q = TimedRun(practice, seed, qualifying=True, allocation=fp.allocation)
    complete(q)
    assert q.stints[0].set_id == "SS02"
    for i in (0, 1):
        reading("Qualifying", i, q.allocation.sets[i][q.stints[i].set_id])
    plans = [
        [Stop(0, 1, 6, set_id="S01"), Stop(1, 2, 5, set_id="SS01")],
        [Stop(0, 1, 4, set_id="S01"), Stop(1, None, 6)],
    ]
    gp = GrandPrix(practice, 3, seed, plans, order=q.order, allocation=q.allocation)
    bank = gp.allocation
    for i in (0, 1):
        reading("Starting grid", i, bank.current(i, gp.stints[i]))
    assert gp.stints[0].tread.wear == used.tread.wear
    assert gp.stints[0].cycles == used.cycles
    for _ in range(round(300 / DT)):
        gp.step()
        if gp.race.done:
            break
    assert gp.race.done and all(gp.race.finish)
    assert all(gp.pits.history[:2]) and bank.fitted[:2] == ["SS01", "S01"]
    assert bank.sets[0]["S01"].history == ["practice", "race"]
    assert bank.sets[1]["S01"].history == ["race"]
    assert all(len(sets) == 13 for sets in bank.sets)
    assert used.history == ["practice"] and stock.sets[0]["S01"].age == 0
    reading("Removed", 0, bank.sets[0]["S01"])
    for i, stint in enumerate(gp.stints):
        reading("Finish", i, bank.current(i, stint))
    lines.extend(("", "PASS    6 finishers, 78 original sets, both pit orders honoured."))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    text = benchmark()
    folder = ROOT / "output/qa/allocation"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Allocation.txt").write_text(text, encoding="utf8")
    print(text)
