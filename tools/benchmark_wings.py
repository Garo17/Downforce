"""Repeat the wing comparison in the drawing office without opening a window."""

import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.aerodynamics import Wing
from downforce.championship import CALENDAR
from downforce.engineering import Design
from downforce.grand_prix import FIELD
from downforce.wing_trials import SAMPLES, Trial


def compare(track, wing):
    trial = Trial(ROOT / "circuits", track, Design(), FIELD[0], wing)
    while not trial.run_slice(1):
        pass
    bare, fitted = trial.bare, trial.fitted
    for lap in (bare, fitted):
        assert len(lap.trace) == SAMPLES and abs(sum(lap.sectors) - lap.lap) < 1e-6
    delta = fitted.lap - bare.lap
    print(
        f"{track.replace('_', ' '):16} {bare.lap:8.3f} {fitted.lap:8.3f} {delta:+9.3f}"
        f" {fitted.corner - bare.corner:+11.2f} {fitted.top - bare.top:+11.2f}",
        flush=True,
    )
    return delta


def main():
    print(f"{FIELD[0].name}   /   1968 medium wings   /   Dry   /   Standard V12")
    print("Circuit              Bare     Pair   Delta s  Bend km/h   Peak km/h")
    changes = [compare(track, Wing(2, 2, 2)) for track in CALENDAR]
    print(f"Mean lap difference {mean(changes):+.3f} s")
    print("\nHigh angles with a lower efficiency prototype")
    compare("Mozarelli", Wing(2, 3, 3, 75))


if __name__ == "__main__":
    main()
