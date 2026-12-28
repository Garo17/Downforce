"""Capture the DF-89 grid crews, the F4 retry and the live start with game audio."""

import argparse
import os
import subprocess
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce.acoustics import Listener
from downforce.adelaide import CIRCUIT
from downforce.adelaide_gp import AdelaideGP
from downforce.circuit_data import circuit_inputs
from downforce.crowd_data import driving_crowd
from downforce.draw import DARK, GOLD, INK, PAPER, RED, WHITE, H, W, text
from downforce.grid_walk import DELAY, DURATION, PARADE_END
from downforce.sound import Motor
from downforce.track import Track
from downforce.wheel_data import driving_conditions
from tools.benchmark_audio import Recorder

OUTPUT = ROOT / "output/Adelaide 1995/Starting grid"
FPS = 30
RETRY = DURATION + 2
LAUNCH = RETRY + DELAY + 3
STILLS = (
    (10.7, "Starting grid"),
    (12.6, "Thirty seconds"),
    (14.8, "Final instructions"),
    (16.1, "Tyre blankets"),
    (17.25, "Rolling up"),
    (18.6, "Fifteen seconds"),
    (20.1, "External starter"),
    (21.9, "Unplugging"),
    (23.7, "Clear the grid"),
    (26.4, "Pit straight"),
    (28.3, "Car 07"),
    (30.4, "Start lights"),
    (RETRY + 1, "Start delayed"),
    (RETRY + 3, "Starter returns"),
    (RETRY + 5.9, "Restarting 07"),
    (RETRY + 8.8, "Crew leaving"),
    (LAUNCH + 1.9, "Race start"),
)
PANELS = (
    "Starting grid",
    "Thirty seconds",
    "Final instructions",
    "Tyre blankets",
    "External starter",
    "Clear the grid",
    "Start delayed",
    "Starter returns",
)


def _record(run, motor):
    listener = Listener.from_view(run)
    traffic = run.nearby(listener)
    engines = {car: car.engine_spec for car, _ in traffic}
    engines[run.car] = run.car.engine_spec
    motor.update(
        run.car,
        run.gas,
        False,
        angle=run.cam.angle,
        traffic=traffic,
        engines=engines,
        listener=listener,
        ignitions=run.engine_switches(),
        crowd=driving_crowd(run, listener),
        conditions=driving_conditions(engines),
        block_ms=1000 / FPS,
        **circuit_inputs(run, listener, run.car, engines),
    )
    return motor.last_block.tobytes()


def _take(output, video=None, audio=None):
    run = AdelaideGP(Track(CIRCUIT))
    try:
        run.key(pg.K_F4)
        if run.cam.grid_time is None or not run.stall_drill:
            raise RuntimeError("The 3D grid and F4 stall drill are required")
        screen = pg.Surface((W, H))
        sheet = pg.Surface((1504, 2096))
        sheet.fill(PAPER)
        text(sheet, "DOWNFORCE", 24, 50, 52, "title", INK)
        text(sheet, "ADELAIDE   /   STARTING GRID", 1480, 50, 26, "code", RED, "right")
        if video:
            motor = Motor()
            motor.output = Recorder()
            audio.setparams((2, 2, motor.hz, 0, "NONE", ""))
        marks = {round((t - PARADE_END) * FPS): name for t, name in STILLS}
        previous = 0
        frames = range(round((LAUNCH + 2.5 - PARADE_END) * FPS)) if video else marks
        for frame in frames:
            now = PARADE_END + frame / FPS
            run.tick(now - previous, 0, 0, 0)
            previous = now
            run.view = run._circuit(screen, 0)
            if run.view is None:
                raise RuntimeError(run.view_error or "No 3D camera")
            if frame in marks:
                name = marks[frame]
                print(name, round(now, 2), flush=True)
                pg.image.save(screen, output / f"{name}.png")
                if name in PANELS:
                    i = PANELS.index(name)
                    x, y = 24 + 736 * (i % 2), 100 + 498 * (i // 2)
                    sheet.blit(pg.transform.smoothscale(screen, (720, 432)), (x, y))
                    text(sheet, f"{i + 1:02}", x, y + 460, 23, "code", RED)
                    text(
                        sheet, name.upper(), x + 54, y + 460, 23, "code", INK, spacing=2
                    )
            if video:
                audio.writeframesraw(_record(run, motor))
                if run.cam.start_delay:
                    label = "START DELAYED    /    CAR 07"
                elif run.cam.grid_time is not None:
                    label = "ADELAIDE    /    STARTING GRID"
                else:
                    label = None
                    for i in range(3):
                        colour = (
                            (50, 228, 141)
                            if not run.countdown
                            else RED
                            if run.countdown <= 360 - 120 * i
                            else DARK
                        )
                        pg.draw.circle(screen, DARK, (W // 2 + 44 * (i - 1), 42), 20)
                        pg.draw.circle(screen, colour, (W // 2 + 44 * (i - 1), 42), 15)
                if label:
                    pg.draw.rect(screen, DARK, (26, H - 67, 370, 42))
                    pg.draw.rect(screen, GOLD, (26, H - 67, 5, 42))
                    text(screen, label, 48, H - 46, 17, "code", WHITE, spacing=1)
                video.send(pg.image.tobytes(screen, "RGB"))
        if not run.race.ticks or run.race.retired:
            raise RuntimeError("The full field did not get away")
        pg.image.save(sheet, output / "Adelaide starting grid.png")
    finally:
        run.close()


def record_preview(output, movie, take, filename):
    """Capture one continuous sequence of game frames and stereo audio blocks."""
    pg.init()
    pg.display.set_mode((W, H))
    output.mkdir(exist_ok=True, parents=True)
    if not movie:
        take(output)
        return
    import imageio_ffmpeg

    with TemporaryDirectory() as tmp:
        clip, sound = Path(tmp) / "grid.mp4", Path(tmp) / "grid.wav"
        video = imageio_ffmpeg.write_frames(str(clip), (W, H), fps=FPS, quality=8)
        video.send(None)
        try:
            with wave.open(str(sound), "wb") as audio:
                take(output, video, audio)
        finally:
            video.close()
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-loglevel",
                "error",
                "-y",
                "-i",
                clip,
                "-i",
                sound,
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                output / filename,
            ],
            check=True,
        )


def preview(output, movie):
    record_preview(output, movie, _take, "Adelaide starting grid.mp4")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--movie", action="store_true")
    options = parser.parse_args()
    preview(options.output, options.movie)
