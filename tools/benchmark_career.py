"""Race two seasons, replaying the save between every round and through the transfer window."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.career import Career
from downforce.delegation import Delegation


def main():
    output = ROOT / "output/qa/career"
    output.mkdir(parents=True, exist_ok=True)
    path = output / "benchmark.json"
    c = Career(1967, "Meridian", 1, 1, 1, "random")
    c.sign(0, 2, 65, 1, 2)
    c.sign(1, 1, 20, 0, 1)
    c.develop("engine")
    c.develop("reliability")
    lines = []
    for year in (1967, 1968):
        c.register()
        grid = c.market.entries
        lines.append(
            f"{year}   {c.teams[0]}    {grid[0].name} / {grid[1].name}    Available £{c.available}k"
        )
        while not c.season.complete:
            if len(c.season.records) == 3 and not c.blockers("chassis"):
                c.develop("chassis")
            session = Delegation(c, ROOT / "circuits")
            session.practice.done.wait()
            while not session.run_slice(1):
                pass
            gp, qual = session.gp, session.qualifying
            assert tuple(gp.field) == tuple(qual.field) == grid
            assert tuple(gp.designs) == tuple(qual.designs) == tuple(c.designs)
            result = c.record(gp, qual)
            c.save(path)
            c = Career.load(path)
            assert not c.recovered and c.season.records[-1] == result and c.market.entries == grid
            number = len(c.season.records)
            c.save(output / f"{year}-{number:02}.json", fresh=True)
            winner = grid[result.winner].name if result.winner is not None else "No finisher"
            lines.append(
                f"R{number:02}    {session.track:13}  Winner {winner:16}    Cars 07/08   {result.points[0]} + {result.points[1]} pts"
            )
            print(year, lines[-1], flush=True)
        old = c.review()
        lines.append(
            f"Drivers' champion {old.champion}    Constructors' champion {c.teams[old.constructor]}"
        )
        lines.extend(old.journal)
        if year == 1967:
            c.advance()
            c.save(output / "winter.json", fresh=True)
            assert c.market.seats[0].driver == 2 and c.market.seats[0].years == 1
            assert c.market.seats[1] is None
            incoming = c.market.seats[2].driver
            q = c.market.quote(1, incoming, 84, 1, 2)
            c.sign(1, incoming, q.counter, 1, 2)
            c.develop("engine")
            c.save(path)
            c = Career.load(path)
            assert c.history[0].names == tuple(e.name for e in grid)
            assert c.market.seats[1].driver == incoming
    lines.append(
        "PASS    24 qualifying sessions, 24 races, a winter transfer and two annual classifications."
    )
    (output / "Career report.txt").write_text("\n".join(lines) + "\n", encoding="utf8")
    print(lines[-1])


if __name__ == "__main__":
    main()
