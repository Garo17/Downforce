"""Film the pit wall in a live three-lap Adelaide exhibition with stereo game audio."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_event import Signals
from downforce.adelaide_gp import AdelaideGP
from downforce.draw import DARK, GOLD, INK, PAPER, RED, WHITE, H, W, text
from downforce.sound import Motor
from downforce.track import Track
from tools.benchmark_audio import Recorder
from tools.preview_grid_crew import FPS, _record, record_preview

OUTPUT = ROOT / "output/Adelaide 1995/Pit wall"
TITLE = "Adelaide pit wall"


def _shots(run):
    """Seek by race event so changes in the drivers don't invalidate the film."""
    race = run.race

    def select(driver, age=0):
        if run.cam.wall_number is not None:
            run.key(pg.K_F1)
        run.follow(driver)
        run.key(pg.K_F1)
        run.cam.wall_since -= age

    def until(condition, limit):
        while not condition():
            if run.finished or run.elapsed >= limit:
                raise RuntimeError(f"Expected race event missing at {run.elapsed:.1f}s")
            run.tick(0.1, 0, 0, 0)

    run.key(pg.K_F7)
    run.key(pg.K_SPACE)
    run.tick(3, 0, 0, 0)
    select(0)
    yield "Lights out", 3.2, 1.0, 0
    run.key(pg.K_F2)
    yield "Pit call drill", 2, 1.16, None
    yield "Mechanics on standby", 5.1, 2.67, 1
    run.tick(19.4 - run.elapsed, 0, 0, 0)
    select(2, 13.1)
    yield "Race engineer", 3.0, 1.45, 2
    select(1)
    until(lambda: 1 in race.retired, 65)
    yield "Engine failure  /  Drill", 3.1, 1.27, 3
    count = len(race.passes)
    until(lambda: len(race.passes) > count, 180)
    select(race.passes[-1].driver)
    yield "Overtake", 2.9, 1.32, 4
    until(lambda: run.elapsed >= 117, 190)
    rows = Signals.sample(race, 0).wall
    driver = next(
        i
        for i in range(4, 26, 2)
        if all(r.lap_ms and r.status == "RACE" for r in rows[i : i + 2])
    )
    select(driver, 5.9)
    yield "Live timing", 3.2, 0.5, 5
    yield "Timekeeper", 3.0, 1.2, 6
    run.key(pg.K_t)
    yield "Last lap", 2.1, 1, None
    until(lambda: race.winner is not None, 440)
    select(race.winner)
    yield "Victory", 4, 1.7, 7


def _take(output, video=None, audio=None):
    run = AdelaideGP(Track(CIRCUIT))
    try:
        screen = pg.Surface((W, H))
        sheet = pg.Surface((1504, 2096))
        sheet.fill(PAPER)
        text(sheet, "DOWNFORCE", 24, 50, 52, "title", INK)
        text(sheet, "ADELAIDE   /   PIT WALL", 1480, 50, 26, "code", RED, "right")
        if video:
            motor = Motor()
            motor.output = Recorder()
            audio.setparams((2, 2, motor.hz, 0, "NONE", ""))
        for name, duration, still, panel in _shots(run):
            mark = round(still * FPS)
            frames = round(duration * FPS)
            previous = 0
            for frame in range(frames) if video else (mark,):
                run.tick((frame - previous) / FPS, 0, 0, 0)
                previous = frame
                run.view = run._circuit(screen, 0)
                if run.view is None:
                    raise RuntimeError(
                        run.view_error or "The 3D pit wall camera is required"
                    )
                car = run.view.number
                caption = f"#{car:02}   /   {name.upper()}"
                if frame == mark:
                    print(caption, round(run.elapsed, 2), run.view.stage, flush=True)
                    pg.image.save(
                        screen, output / (name.replace("  /  ", " ") + ".png")
                    )
                    if panel is not None:
                        x, y = 24 + 736 * (panel % 2), 100 + 498 * (panel // 2)
                        sheet.blit(pg.transform.smoothscale(screen, (720, 432)), (x, y))
                        text(sheet, f"#{car:02}", x, y + 460, 23, "code", RED)
                        text(
                            sheet,
                            name.upper(),
                            x + 75,
                            y + 460,
                            23,
                            "code",
                            INK,
                            spacing=2,
                        )
                if video:
                    audio.writeframesraw(_record(run, motor))
                    pg.draw.rect(screen, DARK, (26, 26, 390, 42))
                    pg.draw.rect(screen, GOLD, (26, 26, 5, 42))
                    text(
                        screen, caption, 48, 47, 17, "code", WHITE, spacing=1, max_w=354
                    )
                    video.send(pg.image.tobytes(screen, "RGB"))
            run.tick((frames - previous) / FPS, 0, 0, 0)
        pg.image.save(sheet, output / (TITLE + ".png"))
    finally:
        run.close()


def preview(output, movie):
    record_preview(output, movie, _take, TITLE + ".mp4")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--movie", action="store_true")
    options = parser.parse_args()
    preview(options.output, options.movie)
