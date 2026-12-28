"""Record the GP1 TV crews and the actual finishers of one Adelaide DF-89 race."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_gp import AdelaideGP
from downforce.draw import INK, PAPER, RED, H, W, text
from downforce.media_feed import PRESS
from downforce.media_panel import draw
from downforce.sound import Motor
from downforce.track import Track
from tools.benchmark_audio import Recorder
from tools.preview_grid_crew import FPS, _record, record_preview

OUTPUT = ROOT / "output/Adelaide 1995/Broadcasting"
NAME = "Adelaide GP1 TV"


def _segments(s):
    s.key(pg.K_SPACE)
    s.tick(5, 0, 0, 0)
    s.key(pg.K_F10)
    yield (
        8.4,
        (
            (1.35, "Pit lane", 0),
            (4.22, "Engineer interview", 1),
            (7.53, "Camera crew", None),
        ),
    )
    s.key(pg.K_2)
    yield (
        12,
        (
            (1.57, "Commentary booth", 2),
            (5.06, "Eva Kent", 3),
            (9.36, "Max Rowe", None),
        ),
    )
    s.key(pg.K_3)
    yield (
        12,
        ((1.21, "TV control", 4), (5.57, "Producer", 5), (9.62, "Vision mixer", None)),
    )
    s.key(pg.K_F10)
    while not s.finished and s.elapsed < 480:
        s.tick(0.5, 0, 0, 0)
    if not s.can_interview:
        raise RuntimeError("No classified winner available for interview")
    s.key(pg.K_F10)
    numbers = s.cam.media.feed.leaders
    print("Finishers on stage", numbers, flush=True)
    stills = [(0.88, "Press conference", 6), (3.29, "Winner", 7)]
    if len(numbers) > 1:
        stills.extend(((7, "Moderator", None), (9.51, "Second place", None)))
    if len(numbers) > 2:
        stills.append((15.74, "Third place", None))
    yield 6 * len(numbers), stills


def _take(output, video=None, audio=None):
    s = AdelaideGP(Track(CIRCUIT))
    try:
        screen = pg.Surface((W, H))
        sheet = pg.Surface((1504, 2096))
        sheet.fill(PAPER)
        text(sheet, "DOWNFORCE", 24, 50, 52, "title", INK)
        text(sheet, "ADELAIDE   /   GP1 TELEVISION", 1480, 50, 26, "code", RED, "right")
        if video:
            motor = Motor()
            motor.output = Recorder()
            audio.setparams((2, 2, motor.hz, 0, "NONE", ""))
        for duration, stills in _segments(s):
            feed = s.cam.media
            if not feed:
                raise RuntimeError("The 3D DF-89 broadcast is required")
            post = feed.channel == PRESS
            if post and video:
                silent_block = bytes(4 * round(motor.hz / FPS))
            marks = {round(t * FPS): (name, i) for t, name, i in stills}
            previous = 0
            frames = round(duration * FPS)
            for k in range(frames) if video else marks:
                dt = (k - previous) / FPS
                if post:
                    feed.advance(dt, s.race, s.focus)
                else:
                    s.tick(dt, 0, 0, 0)
                previous = k
                s.view = s._circuit(screen, 0)
                if s.view is None:
                    raise RuntimeError(s.view_error or "No 3D camera")
                if k in marks:
                    name, i = marks[k]
                    print(name, round(s.elapsed, 2), s.view.media.shot, flush=True)
                    pg.image.save(screen, output / (name + ".png"))
                    if i is not None:
                        x, y = 24 + 736 * (i % 2), 100 + 498 * (i // 2)
                        sheet.blit(pg.transform.smoothscale(screen, (720, 432)), (x, y))
                        text(sheet, f"{i + 1:02}", x, y + 460, 23, "code", RED)
                        text(
                            sheet,
                            name.upper(),
                            x + 54,
                            y + 460,
                            23,
                            "code",
                            INK,
                            spacing=2,
                        )
                if video:
                    data = silent_block if post else _record(s, motor)
                    audio.writeframesraw(data)
                    draw(screen, feed, False, controls=False)
                    video.send(pg.image.tobytes(screen, "RGB"))
            if not post:
                s.tick((frames - previous) / FPS, 0, 0, 0)
        pg.image.save(sheet, output / (NAME + ".png"))
    finally:
        s.close()


def preview(output, movie):
    record_preview(output, movie, _take, NAME + ".mp4")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--movie", action="store_true")
    options = parser.parse_args()
    preview(options.output, options.movie)
