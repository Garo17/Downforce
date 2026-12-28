"""Compare graphics presets on the same moving 26-car Adelaide grid in heavy rain."""

import argparse
import csv
import os
import sys
from pathlib import Path
from time import perf_counter

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_gp import AdelaideGP
from downforce.draw import H, W
from downforce.drive import CAMERAS, DT
from downforce.graphics import PRESETS
from downforce.renderer3d import CircuitRenderer
from downforce.storm import Conditions
from downforce.track import Track
from downforce.weather import Forecast, Weather


class WetGridRenderer(CircuitRenderer):
    """Use the GP weather pass without changing the spectator AI's dry handling."""

    def draw(self, surface, cam, poses, focus, mode, wide, paint, conditions=None):
        wet = Conditions.sample(self.race, focus)
        if len(poses) != 26 or wet.rain != 1 or not wet.film or len(wet.wakes) != 26:
            raise RuntimeError("Expected all 26 cars and full rain")
        self.spraying = sum(
            p.speed >= 1.5 and wet.wakes[p.number - 7][0] > 0.015 for p in poses
        )
        return super().draw(surface, cam, poses, focus, mode, wide, paint, wet)


def advance(session, ticks=2):
    for _ in range(ticks):
        session.tick(DT, 0, 0, 0)
        race = session.race
        for car in race.cars:
            race.weather.pass_car(car)
        if race.ticks % 30 == 0:
            race.weather.update(race.elapsed)


def run(track, quality, args, lines):
    surface = pg.Surface((W, H))
    session = AdelaideGP(track)
    renderer = WetGridRenderer(track, grid_size=26, quality=quality)
    session.render3d = renderer
    try:
        w, h = quality.size(surface.get_size())
        device = (
            f"{quality.name}   {renderer.device}   {w}x{h}   "
            f"{renderer.samples}x MSAA   {renderer.anisotropy:g}x AF"
        )
        print(device, flush=True)
        lines.append(device)
        for mode in (1, 3):
            session.reset()
            race = renderer.race = session.race
            session.countdown = 0
            session.follow(race.order[18])
            session.view_mode = mode
            forecast = Forecast("rain", 1989, race.laps, 90)
            forecast.levels = tuple(1.0 if level else 0.0 for level in forecast.levels)
            race.weather = Weather(track, forecast)
            for _ in range(180):
                advance(session)
            rows = []
            name = f"{quality.name}-{CAMERAS[mode].lower()}"
            frame = -30
            while True:
                start = perf_counter()
                ticks = 2
                if frame == 0:
                    epoch, first_tick = start, race.ticks
                if frame >= 0 and args.seconds:
                    if start - epoch >= args.seconds:
                        break
                    ticks = first_tick + 2 + int((start - epoch) / DT) - race.ticks
                elif frame >= args.frames:
                    break
                advance(session, ticks)
                updated = perf_counter()
                session.draw(surface, False)
                end = perf_counter()
                if session.view is None or session.render3d is not renderer:
                    raise RuntimeError(session.view_error or "3D unavailable")
                if frame == -1:
                    pg.image.save(surface, args.output / f"{name}.png")
                if frame >= 0:
                    rows.append((
                        race.ticks, renderer.spraying, (updated - start) * 1000,
                        (end - updated) * 1000, (end - start) * 1000,
                    ))
                frame += 1
            with (args.output / f"{name}.csv").open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(("tick", "spraying_cars", "update_ms", "draw_ms", "total_ms"))
                writer.writerows(rows)
            _, spray, update, draw, total = np.asarray(rows).T
            result = (
                f"  {CAMERAS[mode]:<8} {1000 / total.mean():5.1f} fps ({len(rows)} frames)   "
                f"mean {total.mean():5.2f} ms (update {update.mean():.2f}, draw {draw.mean():.2f})"
                f"   p95 {np.percentile(total, 95):5.2f} ms   p99 {np.percentile(total, 99):5.2f} ms"
                f"   within 16.67 ms {100 * np.mean(total <= 1000/60):.1f}%"
                f"   spraying {int(spray.min())}-{int(spray.max())}"
            )
            print(result, flush=True)
            lines.append(result)
    finally:
        session.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    duration = parser.add_mutually_exclusive_group()
    duration.add_argument("--frames", type=int, default=300, help="Fixed two ticks per frame")
    duration.add_argument("--seconds", type=int, help="Advance the race in real time per view")
    parser.add_argument("--reverse", action="store_true", help="Run Ultra first for a second pass")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.frames < 1 or (args.seconds is not None and args.seconds < 1):
        parser.error("Duration must be positive")
    if args.output is None:
        args.output = ROOT / "output/qa/graphics"
        if args.seconds:
            args.output /= "realtime"
    args.output.mkdir(parents=True, exist_ok=True)
    timing = f"{args.seconds} s at 120 Hz" if args.seconds else f"{args.frames} frames at two ticks/frame"
    lines = [
        "Adelaide 1995 / 26 DF-89s / 100% rain / wet start / follow starter P19",
        f"{timing} per view after 30 warm-up frames, output {W}x{H}.",
        "Uncapped, includes AI/physics, water, GPU readback and HUD.",
        "Dry AI handling. Excludes loading, audio, window presentation and the 60 fps cap.",
        "",
    ]
    pg.init()
    try:
        pg.display.set_mode((W, H))
        track = Track(CIRCUIT)
        for quality in reversed(PRESETS) if args.reverse else PRESETS:
            run(track, quality, args, lines)
        (args.output / "Results.txt").write_text("\n".join(lines) + "\n", "utf8")
    finally:
        pg.quit()


if __name__ == "__main__":
    main()
