"""Run the 1967 calendar with six neural drivers and a customer engine contract."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.career import Career
from downforce.championship import CALENDAR
from downforce.delegation import Delegation


def run_round(c):
    job = Delegation(c, ROOT / "circuits")
    assert job.practice.done.wait(120) and not job.practice.error
    for _ in range(4000):
        if job.run_slice(0.3):
            break
    assert job.gp and job.gp.race.done
    c.record(job.gp, job.qualifying)
    return job.gp


def benchmark(folder):
    c = Career(1967, "Wren Racing", laps=1, weather="dry")
    c.sign(0, 0, 30, 2, 3)
    c.sign(1, 1, 20, 1, 1)
    c.sign_supplier("bellini")
    c.register()
    save = folder / "season-test.json"
    lines = [
        f"DOWNFORCE v{__version__}   /   1967 engine supply   /   Wren Racing",
        "Six neural drivers. Dry qualifying and a one-lap Grand Prix at each round.",
        "A fresh load from disk precedes every round. Wear is the highest part reading.",
        "",
    ]
    for team, deal in zip(c.teams, c.era.contracts):
        tier = "Works" if deal.works else "Customer"
        lines.append(f"{team:<16} {deal.name} {deal.layout}   /   {tier}   /   £{deal.fee}k")
    lines += [
        "",
        "R01   Order a replacement for 07-1. Bellini quotes £21k and 16 days.",
        "R02   Rebuild the used 07-2. The seven-day gap is too short for its return.",
        "R03   Exchange 07-4 with car 08's practice engine.",
        "",
        "Day   Track              Race 07   Wear   Race 08   Wear    Finishers    Team funds",
    ]
    c.order_engine(0, 0, "Replace")
    for n, track in enumerate(CALENDAR, 1):
        if n == 2:
            assert c.stock.day == 14 and c.stock.pool.units[0][0].serial == "07-1"
            c.order_engine(0, 1, "Rebuild")
            prior = c.stock.pool.units[0][1].km
            assert prior > 0
        if n == 3:
            assert c.stock.day == 21 and c.stock.pool.units[0][0].serial == "07-4"
            assert c.stock.retired[0].serial == "07-1"
            assert "07-2" in c.stock.pool.away
            c.exchange_engines(0, 0, 0)
        if n == 4:
            unit = c.stock.pool.units[0][1]
            assert unit.serial == "07-2" and unit.km == prior and unit.severity == 0
            assert c.stock.pool.units[1][0].serial == "07-4"
        c.save(save)
        restored = Career.load(save)
        assert not restored.recovered and restored.to_dict() == c.to_dict()
        c = restored
        day = c.stock.day
        gp = run_round(c)
        finished = sum(t is not None for t in gp.race.finish)
        a, b = (gp.engines.current(i) for i in range(2))
        line = (
            f"{day:3}   {track.replace('_', ' '):18} {a.serial:<6}  {a.severity:6.1%}"
            f"    {b.serial:<6}  {b.severity:6.1%}       {finished} / 6      £{c.funds}k"
        )
        lines.append(line)
        print(line, flush=True)
    assert c.season.complete and not c.stock.jobs
    paid = (345 - c.funds) * 1000 - c.workshop_credit
    assert c.available >= 0
    lines += [
        "",
        f"Season spend including service and contract   £{paid:,}",
        f"Unused workshop credit   £{c.workshop_credit}",
        f"Retired serials across the grid   {len(c.stock.retired)}",
        "Season-end register",
    ]
    for i in (0, 1):
        for u in c.stock.pool.units[i]:
            lines.append(f"  Car 0{7 + i}    {u.serial}    {u.km:7.2f} km    {u.severity:6.2%} wear")
    c.advance()
    c.save(save)
    c = Career.load(save)
    assert c.supplier is None and c.history[0].supplier_keys[0] == "bellini"
    assert c.stock.day == 0 and c.stock.pool.current(0).km == 0
    lines += ["", "1967 register archived. 1968 offers open with fresh engine stock.", "", "PASS", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        report = benchmark(Path(temp))
    output = ROOT / "output/qa/suppliers/Engine supply.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf8")
    print(report)
