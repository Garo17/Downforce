"""Validate tunnel readings and run matched neural flying laps at Goldstone."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce import __version__
from downforce.aerodynamics import Wing
from downforce.engineering import Design
from downforce.grand_prix import FIELD
from downforce.tunnel import SPEEDS, Run
from downforce.wing_trials import Trial


def run():
    lines = [f"DOWNFORCE v{__version__}    /    Wind tunnel    /    Goldstone",
             "Matched driver, car, tyres and fuel. Loads and drag in N. Speed in km/h."]
    for year, stage, ride in ((1968, 2, None), (1979, 3, 1)):
        a, b = Wing(stage, 2, 2), Wing(stage, 2, 1)
        test = Run(year, 1, "Goldstone", 0, a, b, 4, ride)
        test.check()
        lines.extend(["", f"{year}    A F2 R2    B F2 R1    Floor {'sliding' if ride else 'plain'}",
                      "Speed    Load A   Load B    Drag A   Drag B"])
        for speed in SPEEDS:
            ref, alt = test.station(speed)
            v = speed / 3.6
            floor = test.floor.sample(v) if test.floor else None
            for wing, reading in ((a, ref), (b, alt)):
                exact = wing.front_force(v) + wing.rear_force(v) + (floor.load if floor else 0)
                assert abs(exact - reading.load) <= 1
                assert abs(wing.drag(v) + (floor.drag if floor else 0) - reading.drag) <= 0.5
            assert alt.load < ref.load and alt.drag < ref.drag
            lines.append(f"{speed:5d} {ref.load:9d} {alt.load:8d} {ref.drag:9d} {alt.drag:8d}")
        trial = Trial(ROOT / "circuits", test.track, Design(), FIELD[0], b, reference=a, floor=test.floor)
        assert trial.run_slice(120)
        first, second = trial.bare, trial.fitted
        assert first.trace != second.trace and first.lap != second.lap
        for run in (first, second):
            assert abs(sum(run.sectors) - run.lap) < 0.001
        lines.append(f"Lap A {first.lap:.3f} s    Lap B {second.lap:.3f} s    B - A {second.lap-first.lap:+.3f} s")
    lines.append("PASS")
    report = ROOT / "output/qa/tunnel/Wind tunnel test.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf8")
    print(*lines, sep="\n")


if __name__ == "__main__":
    run()
