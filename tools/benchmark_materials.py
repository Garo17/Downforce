"""Run two different shells at Goldstone and verify delivery and repair."""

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
    for i in range(2):
        c.sign(i, i, 30, 0, 2)
        c.materials.test(c, 1, 2 * i)
        c.materials.build(c, i, 1, 2 * i)
    c.register()
    # The two-round replacement must not change the current grid.
    c.materials.test(c, 0, 2)
    c.materials.build(c, 1, 0, 2)
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "career.json"
        c.save(path)
        c = Career.load(path)
        lab = c.materials
        job = Delegation(c, ROOT / "circuits")
        assert job.practice.done.wait(180)
        while not job.run_slice(0.25):
            pass
        gp = job.gp
        assert gp.designs == job.qualifying.designs == c.season.race_options()["designs"]
        a, b = gp.cars[:2]
        assert a.dry_mass < b.dry_mass and a.chassis_grip < b.chassis_grip
        assert a.impact_transfer > b.impact_transfer
        c.record(gp, job.qualifying)
        lines = [
            f"DOWNFORCE v{__version__}    /    Materials and monocoque construction",
            "Wren Racing    Goldstone    1967    1 lap    Six cars    Random failures off",
        ]
        for i, tub in enumerate(lab.fitted):
            sample, car = lab.samples[tub.recipe], gp.cars[i]
            assert 300 <= tub.condition < 1000 and tub.km > 0
            lines.append(f"Car 0{7 + i}    {sample.name}    {car.dry_mass} kg dry    "
                         f"{car.chassis_grip:.1%} grip    {car.impact_transfer:.0%} impact load")
            lines.append(f"Bench peak {sample.peak_load:.2f} kN    Weekend {tub.km} km    "
                         f"Remaining life {tub.condition / 10:.1f}%")
        assert lab.order and lab.order.seat == 1 and lab.fitted[1].recipe == 5
        lab.repair(c, 0)
        assert lab.fitted[0].condition == 1000
        c.save(path)
        assert Career.load(path).materials == lab
        lines.extend(("Car 07 repaired. Car 08 replacement in production. Reload verified.", "PASS"))
    report = ROOT / "output/qa/materials/Materials test.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf8")
    print(*lines, sep="\n")


if __name__ == "__main__":
    run()
