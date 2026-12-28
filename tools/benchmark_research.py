"""Compare standard and experimental cars in a test and two playable weekends."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.career import Career
from downforce.delegation import Delegation
from downforce.research import propose


def run():
    c = Career(331, "Wren Racing", laps=1, weather="dry", reliability="off")
    c.sign(0, 0, 30, 0, 2)
    c.sign(1, 1, 30, 0, 2)
    c.research.fund(c, propose(c, 2, 1))
    trial = c.research.track_test(c, 2, ROOT / "circuits")
    while not trial.run_slice(0.25):
        pass
    c.research.validate(c, 2, trial)
    test = c.research.studies[2].test
    c.research.fit(c, 0, 2)
    c.register()
    c.research.fund(c, propose(c, 3, 0))
    lines = [
        f"DOWNFORCE v{__version__}    /    Research and innovation",
        "Wren Racing    1967    Dry track    Six cars    One lap    Failures disabled",
        "Short-skirt pistons    Radical design    £40k plus £4k track test",
        (f"Goldstone    Reference {test.reference_ms/1000:.3f}s    Test {test.candidate_ms/1000:.3f}s"
        f"    Difference {test.delta:+.3f}s"),
    ]
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "career.json"
        for n in (1, 2):
            c.save(path)
            c = Career.load(path)
            job = Delegation(c, ROOT / "circuits")
            assert job.practice.done.wait(180)
            while not job.run_slice(0.25):
                pass
            gp = job.gp
            for session in (job.qualifying, gp):
                for seat in (0, 1):
                    car = session.cars[seat]
                    design = c.design_for(seat)
                    assert design.hp == (440 if n == 1 and seat else 460)
                    assert abs(car.rated_power - design.hp * 745.7) < 0.01
                    assert car.wear_factor == design.wear
            lines.append(f"R{n:02}   {job.track}    Qualifying and race verified    "
                         f"07 {c.design_for(0).hp} hp    08 {c.design_for(1).hp} hp")
            c.record(gp, job.qualifying)
            if n == 1:
                assert c.research.studies[2].proven == 1
                assert c.research.studies[3].ready == 2 and not c.pending
                c.research.fit(c, 1, 2)
        c.save(path)
        assert Career.load(path).research == c.research
    lines.extend(["One-car debut, second copy, suspension delivery and reload verified.", "PASS"])
    report = ROOT / "output/qa/research/Research test.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf8")
    print(*lines, sep="\n")


if __name__ == "__main__":
    run()
