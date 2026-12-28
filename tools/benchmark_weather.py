"""Swap the Wren wet-tyre strategy on a fixed grid and compare equal distances.

    python tools/benchmark_weather.py
    python tools/benchmark_weather.py --mode rain --track Mizuki
    python tools/benchmark_weather.py --mode showers --track path/to/custom.png

The two scripted Wren managers issue ordinary pit calls. The four opponents
make their own choices. No rendering, modified physics or player saves.
"""

import argparse
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["OPENBLAS_NUM_THREADS"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.grand_prix import FIELD, GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.stint import TYRES, WET
from downforce.strategy import Stop, load_for
from downforce.track import Track
from downforce.weather import DRY_POINT, WET_POINT

OUTPUT = ROOT / "output" / "qa" / "weather"
SLICK = TYRES.index("Supersoft")
LAPS = {"rain": 3, "showers": 10}


class Trial(GrandPrix):
    """Collect service and equal-distance data from an unmodified race."""

    def __init__(self, practice, seed, mode, managed):
        self.managed = managed
        laps = LAPS[mode]
        plans = [[Stop(0, SLICK, load_for(laps))] for _ in range(2)]
        if mode == "rain":
            plans[managed][0].compound = WET
        super().__init__(practice, laps, seed, plans=plans, weather=mode, reliability="off")
        self.grid_tyres = [s.compound for s in self.stints]
        self.walls = 0
        self.aqua = [0.0] * len(self.cars)
        self.crossings = [[], []]
        self.samples = []
        self.peak = self.spread = 0.0
        self.errors = []
        self.sample(0)

    def _incident(self, key, message, team):
        previous = self.board[0]
        super()._incident(key, message, team)
        if isinstance(key, int) and self.board[0] is not previous:
            self.walls += 1

    def sample(self, lap):
        w = self.weather
        sectors = " ".join(f"{value:>5.0%}" for value in w.sectors)
        self.samples.append(
            f"{lap:>3} {self.race.elapsed:>8.2f} {w.rain:>5.0%} {w.water:>6.0%}  {sectors}"
        )

    def manage(self):
        """Use only current conditions. Keep the original fuel load through both stops."""
        i = self.managed
        lap = self.pits.next_lap(i)
        if (
            i not in self.race.active
            or self.pits.visits[i]
            or self.pits.plans[i]
            or self.race.winner is not None
            or lap >= self.laps
        ):
            return
        if self.stints[i].compound == WET:
            if self.weather.water < DRY_POINT and self.weather.rain < 0.1:
                self.pits.schedule(i, [Stop(lap, SLICK, 0)])
        elif self.weather.water >= WET_POINT:
            self.pits.schedule(i, [Stop(lap, WET, 0)])

    def run(self, mode):
        race = self.race
        while not race.done:
            self.step()
            if self.countdown:
                continue
            if self.steps % 12 == 0:
                w = self.weather
                if not all(0 <= n <= 1 for n in (w.rain, w.water, *w.sectors)):
                    raise ValueError("Weather outside 0..1")
                self.peak = max(self.peak, w.water)
                self.spread = max(self.spread, max(w.sectors) - min(w.sectors))
                for i in race.active:
                    if not self.pits.visits[i] and self.stints[i].aquaplaning:
                        self.aqua[i] += DT * 12
                if mode == "showers":
                    self.manage()
            if max(t.laps for t in race.timers) == len(self.samples):
                self.sample(len(self.samples))
            for i in (0, 1):
                timer = race.timers[i]
                if len(self.crossings[i]) < timer.laps:
                    self.crossings[i].append(race.finish[i] or race.elapsed - timer.elapsed)

        if race.winner is None or len(self.samples) != self.laps + 1:
            self.errors.append("Incomplete race distance")
        if not all(s and math.isfinite(s) for s in race.finish):
            self.errors.append("Some cars failed to finish")
        if self.pits.history[1 - self.managed] or self.stints[1 - self.managed].compound != SLICK:
            self.errors.append("Control car did not stay on slicks")
        tyres = [s.compound for s in self.pits.history[self.managed]]
        if mode == "rain":
            if self.stints[self.managed].compound != WET or tyres or self.peak < WET_POINT:
                self.errors.append("Expected continuous wet running")
        else:
            if self.spread < 0.01 or self.peak <= self.weather.water + 0.1:
                self.errors.append("Expected a localised shower and a drying track")
            if tyres != [WET, SLICK]:
                self.errors.append("Expected two weather changes for the managed car")
            if not any(s.compound == WET for history in self.pits.history[2:] for s in history):
                self.errors.append("No opponent fitted wets")

    def details(self):
        race = self.race
        yield f"Wet strategy #{self.managed + 7:02} | Held slicks #{8 - self.managed:02}"
        yield "Grid   " + " ".join(f"#{i + 7:02}" for i in self.start)
        yield "Lap   Time s  Rain  Water     S1    S2    S3"
        yield from self.samples
        yield f"Peak water {self.peak:.1%} | Maximum sector spread {100 * self.spread:.1f} points"
        yield "Pos No  Driver           Laps   Finish s  Aqua s  Pit s   Grid tyre and changes"
        for pos, i in enumerate(race.order, 1):
            history = self.pits.history[i]
            tyres = [TYRES[self.grid_tyres[i]]]
            for s in history:
                tyre = TYRES[s.compound] if s.compound is not None else "Refuel only"
                tyres.append(f"L{s.lap} {tyre}")
            stamp = f"{race.finish[i]:.3f}" if race.finish[i] else f"OUT {self.reasons[i]}"
            yield (
                f"{pos:>3} {i + 7:02}  {FIELD[i].name:<17} {race.timers[i].laps:>3}"
                f" {stamp:>10} {self.aqua[i]:>7.1f} {sum(s.loss for s in history):>6.2f}   "
                + " / ".join(tyres)
            )
        yield f"Car contacts {self.contacts} | Wall contacts {self.walls} | DNFs {len(race.retired)}"
        if self.errors:
            for error in self.errors:
                yield "FAIL | " + error
        else:
            yield "PASS | Six classified finishers and expected tyre choices"


def comparison(trials):
    yield "Same driver and grid | Seconds gained using wets at equal distance, including pit time"
    for i in (0, 1):
        wet, slick = trials[i], trials[1 - i]
        same = min(len(wet.crossings[i]), len(slick.crossings[i]))
        if same:
            seconds = slick.crossings[i][same - 1] - wet.crossings[i][same - 1]
            yield f"#{i + 7:02}  L{same}  {seconds:+.3f}s"
        else:
            yield f"#{i + 7:02}  No completed laps in common"
    yield "Includes traffic and rival responses. Positive values favour the wet strategy."


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--track", type=Path, default=Path("Goldstone"))
    parser.add_argument("--mode", choices=["both", *LAPS], default="both")
    parser.add_argument("--seed", type=int, default=1967)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    source = args.track
    if not source.is_file():
        source = ROOT / "circuits" / source.with_suffix(".png")
    if not source.is_file():
        parser.error(f"Unknown circuit {args.track}")
    output = args.output or OUTPUT / f"{source.stem}-{args.mode}.txt"
    track = Track(source)
    practice = Practice(track)
    practice.run()
    if practice.error:
        raise RuntimeError(practice.error)
    lines = [
        f"DOWNFORCE v0.5 | {source.stem} | {track.length:.1f} m | Seed {args.seed} | Six neural drivers",
        "Both Wren cars run Normal pace with identical starting fuel.",
        "Steady rain starts one Wren car on wets. Both cars start on slicks for showers.",
        f"Switch to wets at {WET_POINT:.0%} water, then slicks below {DRY_POINT:.0%} as rain clears.",
        "Weather sampled at each leader crossing. Aqua is time aquaplaning sampled at 10 Hz.",
    ]
    failed = False
    for mode in LAPS if args.mode == "both" else [args.mode]:
        lines.extend(["", f"{mode.upper()} | {LAPS[mode]} laps"])
        trials = []
        for i in (0, 1):
            print(f"{source.stem}, {mode}, wet strategy #{i + 7:02}", flush=True)
            trial = Trial(practice, args.seed, mode, i)
            trial.run(mode)
            trials.append(trial)
            lines.extend(["", *trial.details()])
            failed |= bool(trial.errors)
        lines.extend(["", *comparison(trials)])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"Report saved to {output}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
