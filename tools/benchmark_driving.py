"""Replay a full lap in both views using identical throttle, brake and steering inputs."""

import argparse
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import __version__
from downforce.app import ASSETS, App
from downforce.draw import H, W
from downforce.drive import CAMERAS, DT
from tests.test_driving import controls


def lap(app, duel, gfx, root):
    app.want_3d = gfx
    app.key(pg.K_h if duel else pg.K_SPACE)
    if duel:
        app.pace = 0
        app.key(pg.K_RETURN)
        if not app.practice.done.wait(90):
            raise RuntimeError("Rival practice timed out")
        app.update(0, pg.key.get_pressed())
    se = app.session
    if duel:
        # Replay exactly the same AI perception and control errors in both views.
        se.driver.variation_seed = 1967
    driver = controls(se.track, se.car)
    prefix = se.track.path.stem + (" duel" if duel else " solo")
    frames = set()
    data = []
    for tick in range(120 * 180):
        if tick % 240 == 0:
            app.draw()
            if bool(se.view) != gfx:
                raise RuntimeError(se.view_error or "Unexpected renderer")
            if gfx:
                if se.view_mode not in frames:
                    pg.image.save(app.canvas, root / f"{prefix} {CAMERAS[se.view_mode]}.png")
                frames.add(se.view_mode)
                app.key(pg.K_v)
            c = se.car
            other = se.rival
            data.append(
                (
                    tick,
                    c.x,
                    c.y,
                    c.heading,
                    c.speed,
                    c.rpm,
                    se.timer.next_gate,
                    se.timer.elapsed,
                    (other.x, other.y) if other else None,
                )
            )
        se.tick(DT, *((0, 0, 0) if se.countdown else next(driver)))
        if se.timer.laps:
            break
    if not se.timer.laps or se.timer.invalid or (duel and not se.finished):
        raise RuntimeError(f"{prefix} did not record a classified lap.")
    if gfx and frames != set(CAMERAS):
        raise RuntimeError("Missing 3D camera")
    result = (
        se.timer.best,
        se.timer.last,
        se.elapsed,
        tuple(se.race.finish) if duel else (),
        se.contacts if duel else 0,
        data,
    )
    app.action("garage")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output/qa/drivecheck")
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    pg.init()
    try:
        screen = pg.display.set_mode((W, H))
        with TemporaryDirectory() as home:
            app = App(screen, Path(home))
            app.muted = True
            lines = [
                f"DOWNFORCE    /    Manual driving    /    v{__version__}",
                "Digital inputs every 1/120 s. Compared timing, pose, gates and rival on every camera cut.",
                "",
            ]
            for name in ("Goldstone", "High_Tor"):
                app._load(ASSETS / (name + ".png"))
                for duel in (False, True):
                    print(name, "duel" if duel else "solo", flush=True)
                    baseline = lap(app, duel, False, args.output)
                    actual = lap(app, duel, True, args.output)
                    if actual != baseline:
                        raise RuntimeError("Renderers diverged")
                    lines.append(
                        f"{name:<14} {'Duel' if duel else 'Solo'}   {actual[1]:.6f} s  {len(actual[-1])} samples   contacts {actual[4]}"
                    )
            app.action("quit")
            lines.extend(["", f"PASS    /    All {len(CAMERAS)} cameras and software matched."])
            report = "\n".join(lines) + "\n"
            (args.output / "Comparison.txt").write_text(report, encoding="utf-8")
            print(report)
    finally:
        pg.quit()


if __name__ == "__main__":
    main()
