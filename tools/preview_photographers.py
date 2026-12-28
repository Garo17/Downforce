"""Film the Adelaide photographers and develop their shots of a solo DF-89."""

import argparse
import os
import sys
from math import atan2
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import graphics
from downforce.adelaide import CIRCUIT
from downforce.adelaide_press import Photo
from downforce.adelaide_tv import _stations
from downforce.draw import INK, PAPER, RED, text
from downforce.renderer3d import _GPU
from downforce.scene3d import rotation
from downforce.track import Track
from tools.preview_tv import SIZE, _passages, _render

OUTPUT = ROOT / "output/Adelaide 1995/Photographers"
FPS = 30


def _follow(base, car, fraction):
    x, y = base[:2, :2].T @ ((car.x, car.y) - base[:2, 3])
    return base @ rotation(-fraction * atan2(x, y))


def _pair(base, car, tick):
    return _follow(base, car, 0.50), (0.77, 0.76, 1.48), (0.16, -3.7, 1.25), 4.40


def _detail(base, car, tick):
    return (
        base,
        (0, 0.32, 1.40),
        (-1.90, 0.70 + 0.011 * tick, 0.04),
        1.59 - 0.004 * tick,
    )


def _shoulder(base, car, tick):
    return _follow(base, car, 0.76), (-0.14, 0.54, 1.56), (0.09, -2.12, 0.86), 2.55


def _print(dst, picture, info, x, y, width):
    """Present a whole 3:2 negative with a caption below the image area."""
    height = width * 2 // 3
    dst.blit(pg.transform.smoothscale(picture, (width, height)), (x, y))
    minutes, seconds = divmod(info.elapsed, 60)
    caption = f"CAR {info.number:02}    /    {int(minutes):02}:{seconds:06.3f}"
    text(dst, caption, x, y + height + 30, 27, "code", INK, spacing=1)
    lens = "TELEPHOTO" if info.long_lens else "SHORT ZOOM"
    text(dst, lens, x + width, y + height + 30, 27, "code", RED, "right", spacing=1)


def _insert(video, picture, info):
    frame = pg.Surface(SIZE)
    frame.fill(INK)
    pg.draw.rect(frame, PAPER, (183, 28, 1554, 1096))
    _print(frame, picture, info, 201, 46, 1518)
    pixels = pg.image.tobytes(frame, "RGB")
    for _ in range(2 * FPS):
        video.send(pixels)


def _shots(gpu, track, video):
    # Tick offsets are relative to the shutter line. One physics tick per
    # movie frame gives a quarter-speed pan with a real seven-frame flash.
    scenes = {
        650: ("Trackside pair", _pair, -71, 24),
        1214: ("Telephoto", _detail, -62, 23),
        3130: ("Short zoom", _shoulder, -54, 18),
    }
    tv = gpu.race_control.tv
    for station, poses in _passages(track, gpu.terrain, scenes):
        label, shot, start, end = scenes[station]
        long, short = tv.press.pairs[station]
        person = long if shot is _detail else short
        indices = _stations(tv.road, tuple(poses.values()))
        trigger = next(
            t
            for t, i in zip(poses, indices, strict=True)
            if i >= station + person.trigger
        )
        # The baseline between the two photographers is parallel to the road.
        base = person.base.copy()
        x, y = long.base[:2, 3] - short.base[:2, 3]
        base[:2, :2] = rotation(atan2(y, x))[:2, :2]
        if shot is _detail:
            base = _follow(base, poses[trigger], 1)
        before = len(gpu.photos())
        for tick in range(start, end + 1) if video else (start, 0):
            car = poses[trigger + tick]
            frame = _render(gpu, car, *shot(base, car, tick))
            if tick == 0:
                info = Photo(station, car.number, car.elapsed, person.long_lens)
                match = gpu.photos().index(info, before)
                size = gpu.photo(match)
                pixels = memoryview(gpu.pixels)[: 4 * size[0] * size[1]]
                picture = pg.image.frombuffer(pixels, size, "RGBX").copy()
                yield label, frame, picture, info
            if video:
                video.send(pg.image.tobytes(frame, "RGB"))
        if video and shot is not _pair:
            _insert(video, picture, info)


def preview(output, movie=False):
    pg.font.init()
    output.mkdir(parents=True, exist_ok=True)
    sheet = pg.Surface((1960, 1404))
    sheet.fill(PAPER)
    text(sheet, "DOWNFORCE", 20, 42, 54, "title", INK)
    text(sheet, "ADELAIDE    /    PHOTOGRAPHERS", 1940, 42, 32, "code", RED, "right")
    track = Track(CIRCUIT)
    gpu = _GPU(
        track, bytearray(4 * SIZE[0] * SIZE[1]), grid_size=1, quality=graphics.HIGH
    )
    video = None
    try:
        if movie:
            import imageio_ffmpeg

            video = imageio_ffmpeg.write_frames(
                str(output / "Adelaide photographers.mp4"),
                SIZE,
                fps=FPS,
                quality=8,
                output_params=["-movflags", "+faststart"],
            )
            video.send(None)
        y = 84
        for label, frame, picture, info in _shots(gpu, track, video):
            pg.image.save(frame, output / f"{label}.png")
            if label == "Trackside pair":
                continue
            pg.image.save(picture, output / f"{label} exposure.png")
            sheet.blit(pg.transform.smoothscale(frame, (1000, 600)), (20, y))
            caption = "ON APPROACH" if info.long_lens else "PASSING THE POST"
            text(sheet, caption, 20, y + 630, 27, "code", INK, spacing=2)
            _print(sheet, picture, info, 1040, y, 900)
            y += 660
        pg.image.save(sheet, output / "Adelaide photographers.png")
    finally:
        gpu.close()
        if video:
            video.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--movie", action="store_true", help="Film a slow-motion pass")
    args = parser.parse_args()
    preview(args.output, args.movie)
