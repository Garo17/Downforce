"""Check order prices, delivery dates and both 1967 cars over three real weekends."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.career import Career
from downforce.delegation import Delegation


def run():
    c = Career(331, "Wren Racing", laps=1, weather="dry", reliability="off")
    c.sign(0, 0, 30, 0, 2)
    c.sign(1, 1, 30, 0, 2)
    lines = [f"DOWNFORCE v{__version__}    /    Technical Office", "Wren Racing    1967    6 cars    1 lap", ""]
    for role, row in (("director", 0), ("designer", 1)):
        offer = c.technical_market(role)[row]
        c.hire_technical(role, offer.person.name)
        lines.append(f"{role.title()}    {offer.person.name}    £{offer.fee}k")
    crew = c.technical
    c.register()
    cost = c.price("chassis", "twin")
    assert cost < 94
    c.develop("chassis", "twin")
    lines.append(f"Chassis    Twin step    £{cost}k    Saved £{94-cost}k    Due R03")
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "career.json"
        for n in range(1, 4):
            c.save(path)
            c = Career.load(path)
            job = Delegation(c, ROOT / "circuits")
            assert job.practice.done.wait(180)
            while not job.run_slice(0.25):
                pass
            gp = job.gp
            mass = 600 if n < 3 else 592
            for car in gp.cars[:2]:
                assert car.dry_mass == mass
                assert car.chassis_grip == (1 if n < 3 else 1.012)
            assert gp.designs[0].hp == 440
            lines.append(f"R{n:02}  {job.track}    Cars 07 and 08    {mass} kg    440 hp")
            c.record(gp, job.qualifying)
            if n == 1:
                assert c.technical == crew and c.pending == ("chassis", 2)
            if n == 2:
                assert c.technical == crew.complete() and c.pending is None
                cost = c.price("engine", "fast")
                c.develop("engine", "fast")
                lines.append(f"Engine    Fast track    £{cost}k    Due R04")
        c.save(path)
        c = Career.load(path)
        assert c.pending is None and c.build_quote is None
        assert c.technical == crew.complete().complete()
        design = c.season.grid_options["designs"][0]
        assert design.hp == 448 and design.kg == 592
    lines.extend(["R04  Entry confirmed    592 kg    448 hp",
                  f"Two builds delivered    Cohesion {crew.cohesion}% to {c.technical.cohesion}%", "PASS"])
    report = ROOT / "output/qa/technical/Technical test.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf8")
    print(*lines, sep="\n")


if __name__ == "__main__":
    run()
