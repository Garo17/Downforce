"""Run two delegated career weekends with a saved driver-engineer partnership."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.career import Career
from downforce.delegation import Delegation


def run():
    c = Career(142, laps=1, weather="dry", reliability="off")
    for i in range(2):
        c.sign(i, i, 30, 0, 2)
    specialist = max(c.staff.candidates, key=lambda e: e.technical)
    fee = c.staff_quote(0, specialist.uid, 2).cost
    budget = c.funds
    c.hire_engineer(0, specialist.uid, 2)
    assert c.funds == budget - fee
    c.register()
    lines = [f"DOWNFORCE v{__version__}    /    Race engineers",
             f"1967   Hire {specialist.name} for two years, first salary £{fee}k.",
             "Two dry delegated rounds with qualifying. One racing lap per round.", ""]
    first = c.staff.seats.copy()
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "career.json"
        for number in (1, 2):
            if number == 2:
                c.swap_engineers()
            roster = c.staff.crew()
            job = Delegation(c, ROOT / "circuits")
            assert job.practice.done.wait(60)
            while not job.run_slice(0.25):
                pass
            assert job.qualifying.personnel == job.gp.personnel == roster
            c.record(job.gp, job.qualifying)
            c.save(path)
            saved = Career.load(path)
            assert saved.staff.record() == c.staff.record()
            c = saved
            lines.append(f"R{number:02}   {job.track}")
            for i, e in enumerate(c.staff.engineers):
                assert e.experience == roster.engineers[i].experience + 1
                assert c.staff.drivers[i] in e.bonds
                lines.append(f"  0{7 + i}   {job.gp.field[i].name} with {e.name}    "
                             f"chemistry {roster.chemistry[i]:.0%} to {c.staff.chemistry[i]:.0%}    "
                             f"experience {e.experience}")
        c.swap_engineers()
        assert c.staff.seats == first and all(len(e.bonds) == 2 for e in c.staff.engineers)
        lines.append("Original pairings restored. Four separate working relationships remembered.")
    return "\n".join([*lines, "", "PASS", ""])


if __name__ == "__main__":
    report = run()
    target = ROOT / "output/qa/personnel/Engineer test.txt"
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_text(report, encoding="utf8")
    print(report)
