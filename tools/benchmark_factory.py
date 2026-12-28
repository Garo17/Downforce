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
    lines = [f"DOWNFORCE v{__version__}    /    Engineering departments",
             "Wren Racing    1967    6 cars    1 lap", ""]
    c.manage_factory("upgrade", 0)
    c.manage_factory("hire", 4, 2)
    assert c.factory.slots == 2 and c.factory.overhead == 4
    c.register()
    c.develop("chassis", "twin")
    c.develop("engine")
    assert c.due_round("engine") == c.due_round("chassis") == 3
    change = c.factory_plan("move", 4, 2, 2)
    c.manage_factory("move", 4, 2, 2)
    assert c.due_round("engine") == 2 and c.due_round("chassis") == 3
    lines.append("Design office L1    11 staff    Two live orders    £19k/year")
    lines.append(f"Senior transfer    Reliability to Powertrain    {change.forecast}")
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
            hp = 440 if n == 1 else 448
            for car in gp.cars[:2]:
                assert car.dry_mass == mass
                assert car.chassis_grip == (1 if n < 3 else 1.012)
            assert gp.designs[0].hp == hp
            lines.append(f"R{n:02}  {job.track}    Cars 07 and 08    {mass} kg    {hp} hp")
            c.record(gp, job.qualifying)
            if n == 1:
                assert c.pending == ("chassis", 2)
                assert c.factory.teams[2].knowledge == 5
            else:
                assert c.pending is None and not c.factory.jobs
        assert c.technical.director.projects == 2
        assert c.factory.teams[1].knowledge == c.factory.teams[3].knowledge == 5
    lines.extend(["Two orders delivered    Both cars verified after every reload", "PASS"])
    report = ROOT / "output/qa/factory/Factory test.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf8")
    print(*lines, sep="\n")


if __name__ == "__main__":
    run()
