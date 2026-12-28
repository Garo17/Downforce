"""Compare the same Goldstone GP without frames, in software and in OpenGL."""

import argparse
import math
import os
import platform
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["OPENBLAS_NUM_THREADS"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce.aero_desk import AeroDesk
from downforce.app import ASSETS, App
from downforce.draw import H, W
from downforce.identity import identity
from downforce.neural import DT
from downforce.pit_wall import VIEW, PitWall
from downforce.practice import Practice
from downforce.race_save import snapshot
from downforce.track import Track

OUTPUT = ROOT / "output/qa/goldstone3d/Comparison.txt"
HZ = round(1 / DT)
# Exact seconds after green. The same instructions also pass through the headless pit wall.
ORDERS = {
    1: ("pace-0-2",),
    3: ("order-1-1",),
    12: ("pace-0-1",),
    16: ("box-1", "now", "tyre-2", "commit"),
    20: ("order-1-0",),
}
VIEWS = {
    0: ("watch-0",),
    8: ("in",),
    9: ("map",),
    10: ("map", "out"),
    11: ("rotate",),
    12: ("watch-1",),
    24: ("watch-0", "rotate"),
    34: ("watch-1",),  # Follow 08 into the pits, through service and back out.
    55: ("watch-0",),
}
# Exercise 3D-only controls outside the fixed-size frame timing samples.
CAMERAS = {
    89: "angle",
    91: "expand",
    92: "angle",
    94: "expand",
    95: "angle",
    96: "classic",
    97: "classic",
}
# Continuous portions at a 60 Hz presentation cadence. Elsewhere draw every 30 ticks.
# Each span ends at an exact tick before the next order or planned camera change.
SPANS = ((3, 7, 1), (24, 32, 4), (56, 88, 16))


def _rate(tick):
    for start, end, rate in SPANS:
        if start * HZ <= tick < end * HZ:
            return rate
    return 0


def _check_state(gp, reference, baseline):
    state = snapshot(gp)
    if baseline:
        reference[gp.steps] = state
        return
    if gp.steps not in reference:
        raise RuntimeError(f"Unexpected finish at tick {gp.steps}")
    expected = reference[gp.steps]
    changed = [field for field in state if state[field] != expected[field]]
    if changed:
        raise RuntimeError(f"State mismatch at tick {gp.steps} in {', '.join(changed)}")


def _render(app, mode):
    app.draw()
    drawn = perf_counter()
    app.present()
    end = perf_counter()
    if mode == "3D" and app.desk.render3d is None:
        raise RuntimeError(f"3D unavailable. {app.desk.view_error}")
    return drawn, end


def _replay(app, mode, reference):
    """The reference runs unbatched with no calls to the graphics renderer."""
    desk = app.desk
    gp = desk.gp
    baseline = mode == "Unrendered"
    frames = {rate: [] for _, _, rate in SPANS}
    compared = 0
    while not gp.race.done:
        tick = gp.steps - gp.countdown
        if tick >= 0 and tick % HZ == 0:
            second = tick // HZ
            for command in ORDERS.get(second, ()):
                desk.action(command)
            if not baseline:
                for command in VIEWS.get(second, ()):
                    desk.action(command)
                if mode == "3D" and second in CAMERAS:
                    desk.action(CAMERAS[second])
                if second == 14:
                    desk.action("freeze")
                    app.update(1, {})
                    _render(app, mode)
                    desk.action("freeze")
                    if gp.steps != tick or desk.paused:
                        raise RuntimeError("Pause advanced the race")

        if baseline:
            gp.step()
        else:
            rate = _rate(tick)
            if desk.rate != (rate or 1):
                desk.action(f"rate-{rate or 1}")
            dt = 1 / 60 if rate else 30 * DT
            start = perf_counter()
            app.update(dt, {})
            updated = perf_counter()
            drawn, end = _render(app, mode)
            expected = tick + round(dt * desk.rate / DT)
            if not gp.race.done and gp.steps - gp.countdown != expected:
                raise RuntimeError(f"Unexpected physics step count after tick {tick}")
            if rate:
                times = desk.render3d.timings if mode == "3D" else None
                if mode == "3D" and (not times or desk.classic or desk.expanded):
                    raise RuntimeError("Expected the 3D pit-wall view for all timed frames")
                frames[rate].append(
                    (
                        (end - start) * 1000,
                        (updated - start) * 1000,
                        (drawn - updated) * 1000,
                        (end - drawn) * 1000,
                        times["scene"] if times is not None else 0,
                        times["transfer"] if times is not None else 0,
                    )
                )
        if not gp.countdown and (gp.steps % (4 * HZ) == 0 or gp.race.done):
            _check_state(gp, reference, baseline)
            compared += 1

    if not baseline and (gp.steps != max(reference) or compared != len(reference)):
        raise RuntimeError("Missing checkpoint or finish tick mismatch")
    return frames


def _classification(gp):
    race = gp.race
    if len(gp.cars) != 6 or any(v is None for v in race.finish):
        raise RuntimeError("Six finishers required on this dry reference run")
    if not gp.pits.history[1] or gp.pits.history[1][0].lap != 1:
        raise RuntimeError("Car 08 missed the scheduled stop")
    stamps = sum(map(len, race._stamps))
    if any(len(row) != 1 + len(gp.track.gates) * gp.laps for row in race._stamps):
        raise RuntimeError("Missing gate stamp")
    lines = [
        f"{gp.steps:,} racing ticks   /   {stamps} gate stamps   /   {gp.contacts} car contacts",
        "Pos   No   Driver             Grid    Best lap (s)    Finish (s)   Stops   Points",
    ]
    for pos, i in enumerate(race.order, 1):
        lines.append(
            f" {pos:2}   {7 + i:02}   {gp.field[i].name:<17}  {gp.start.index(i) + 1:2}"
            f"     {race.timers[i].best:11.6f}   {race.finish[i]:11.6f}"
            f"      {len(gp.pits.history[i]):2}       {gp.points(i):2}"
        )
    lines.append(f"Car 08 spent {gp.pits.history[1][0].loss:.3f} s on the lap-one pit stop.")
    return lines


def _performance(mode, frames):
    rows = []
    for start, end, rate in SPANS:
        samples = frames[rate]
        if len(samples) * rate != (end - start) * 60:
            raise RuntimeError(f"Incomplete timing sample at {rate}x")
        total, update, draw, present, scene, transfer = zip(*samples)
        p95 = sorted(total)[math.ceil(0.95 * len(total)) - 1]
        throughput = (end - start) * 1000 / sum(total)
        if mode == "3D":
            other = median(d - s - t for d, s, t in zip(draw, scene, transfer))
            stages = f"{median(scene):6.2f}  {median(transfer):6.2f}  {other:6.2f}"
        else:
            stages = "     -       -       -"
        rows.append(
            f"{mode:<10} {rate:2}x   {len(samples):4}"
            f"  {median(total):6.2f}  {p95:6.2f}  {median(update):6.2f}  {median(draw):6.2f}"
            f"  {stages}  {median(present):6.2f}  {throughput:5.2f}x"
        )
    return rows


def benchmark(app, include_3d):
    practice = Practice(Track(ASSETS / "Goldstone.png"))
    practice.run()
    if practice.error:
        raise RuntimeError(practice.error)
    wings = AeroDesk(ASSETS).grid
    modes = ["Unrendered", "Software"]
    if include_3d:
        modes.append("3D")
    reference, times, results = {}, [], []
    device = "Software control only"
    app.state, app.muted = "gp", True
    with identity(1968, wings=wings):
        for mode in modes:
            app.want_3d = mode == "3D"
            print(f"Running {mode}...", flush=True)
            app.desk = desk = PitWall(practice, 3, 1968, "dry", exhibition=(1968, wings))
            desk.start()
            try:
                if mode == "3D":
                    start = perf_counter()
                    desk.enable_3d()
                    if desk.render3d is None:
                        raise RuntimeError(f"3D unavailable. {desk.view_error}")
                    init = perf_counter() - start
                    version = desk.render3d.version
                    device = (
                        f"{desk.render3d.device}\nOpenGL {version}   /   Renderer setup {init:.3f} s"
                    )
                elif getattr(desk, "render3d", None) is not None:
                    desk.disable_3d()
                frames = _replay(app, mode, reference)
                rows = _classification(desk.gp)
                if mode == "Unrendered":
                    results = rows
                else:
                    if rows != results:
                        raise RuntimeError(f"{mode} classification differs")
                    times.extend(_performance(mode, frames))
            finally:
                if getattr(desk, "render3d", None) is not None:
                    desk.disable_3d()
    return "\n".join(
        [
            "DOWNFORCE    /    GOLDSTONE    /    1968 GRAND PRIX",
            "3 laps, dry, normal damage, seed 1968. Car 07 runs F2 R2. Car 08 runs bare.",
            "Orders after green in seconds",
            "  01   07 Push       03   08 Defend      12   07 Normal",
            "  16   08 Box this lap for supersofts    20   08 Race",
            "",
            f"PASS   {' / '.join(modes)} matched at {len(reference)} checkpoints.",
            "Exact race saves compared every four seconds and at the finish, including car state,",
            "timing gates, driver inputs, incidents, pit history and random generator state.",
            *results,
            "",
            f"{platform.system()} {platform.release()}   /   Python {platform.python_version()}   /   {device}",
            f"{W} x {H} canvas, {VIEW.width} x {VIEW.height} race view, SDL {pg.display.get_driver()} display.",
            "Fixed 60 Hz input intervals. Continuous frames at 3-7 s, 24-32 s and 56-88 s.",
            "Frame times include updates, pit wall drawing and presentation. All timings in ms.",
            "The p95 column is the 95th percentile of frame times. Other time columns are medians.",
            "Draw includes scene submission, readback (including GPU wait) and remaining UI drawing.",
            "Speed is simulated seconds per wall second without frame limiting or vsync.",
            "Setup, checkpoint comparisons and skipped drawings outside timing windows are excluded.",
            "",
            "Mode       Rate  Count   Frame     p95  Update    Draw   Scene    Read      UI    Show   Speed",
            *times,
            "",
        ]
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the text report here")
    parser.add_argument("--software-only", action="store_true", help="Skip the OpenGL run")
    args = parser.parse_args()
    path = args.output or (OUTPUT.with_name("Control.txt") if args.software_only else OUTPUT)
    pg.init()
    try:
        with TemporaryDirectory() as home:
            app = App(pg.display.set_mode((W, H)), Path(home))
            report = benchmark(app, not args.software_only)
    finally:
        pg.quit()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report, encoding="utf8")
    print(report, end="")


if __name__ == "__main__":
    main()
