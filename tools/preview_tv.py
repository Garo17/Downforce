"""Film the Adelaide TV crews tracking a solo DF-89 through an actual AI lap."""

import argparse
import os
import sys
from math import atan2
from pathlib import Path

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import graphics
from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import AttackDriver, Car1989
from downforce.draw import INK, PAPER, RED, text
from downforce.neural import DT, Road
from downforce.renderer3d import _GPU
from downforce.scene3d import Pose, rotation
from downforce.track import Track
from tools.preview_marshals import _camera

OUTPUT = ROOT / "output/Adelaide 1995/TV cameras"
SIZE = (1920, 1152)
INSET = (800, 480)


def _passages(track, terrain, stations):
    """Collect 120 Hz snapshots either side of each selected camera position."""
    car = Car1989(*track.spawn)
    driver = AttackDriver(Road(track))
    for station in stations:
        poses = []
        while driver.ticks * DT < 100:
            car.step(DT, *driver.controls(car), track)
            if abs(driver.index - station) < 130:
                poses.append(Pose.sample(0, car, terrain, elapsed=driver.ticks * DT))
            elif poses:
                break
        if not poses:
            raise RuntimeError(f"DF-89 missed station {station}")
        x, y = track.route[station]
        tick = min(
            range(len(poses)),
            key=lambda i: (poses[i].x - x) ** 2 + (poses[i].y - y) ** 2,
        )
        yield station, {i - tick: p for i, p in enumerate(poses)}


def _render(gpu, car, base, aim, offset, span, size=SIZE):
    view = _camera(base.T.astype("f4").tobytes(), aim, offset, span)
    view.matrix[1] *= (view.size[1] / view.size[0]) * (size[0] / size[1])
    view.size = size
    gpu.draw(view, (car,), 0)
    pixels = memoryview(gpu.pixels)[: 4 * size[0] * size[1]]
    return pg.image.frombuffer(pixels, size, "RGBX").copy()


def _tower(base, car, t):
    return base, (0, -0.15, 1.38), (-4, 1 + 1.15 * t, -0.06), 2.76 - 0.28 * t


def _shoulder(base, car, t):
    """Arc behind the operator, keeping both the car and the pan bars in view."""
    x, y = base[:2, :2].T @ ((car.x, car.y) - base[:2, 3])
    base = base @ rotation(-0.60 * atan2(x, y))
    return base, (0, 1.05, 1.52), (0, -5.36, 3.2), 6.45


def _console(base, car, t):
    return (
        base,
        (1.04, -0.26, 1.4),
        (2.4, -1.35 + 3.3 * t, 0.89 - 0.34 * t),
        2.2 - 0.36 * t,
    )


def _crane(base, car, t):
    return base, (0, 2.7, 3.9), (13, -1 + 3 * t, 1), 14.7 - 1.1 * t


def _head(base, car, t):
    return base, (0.31, 6.07, 6.69), (2.04, 3.25, -0.76), 3.55 - 0.1 * t


def _inset(image, gpu, car, post):
    """Render along the physical optical axis, just beyond the lens hood."""
    distance = np.linalg.norm(post.eye - (car.x, car.y, car.z + 0.54))
    feed = _render(
        gpu, car, post.lens, (0, distance, 0), (0, 0.8 - distance, 0), 8.4, INSET
    )
    rect = feed.get_rect(bottomright=(SIZE[0] - 42, SIZE[1] - 42))
    pg.draw.rect(image, INK, rect.inflate(12, 12))
    pg.draw.rect(image, PAPER, rect.inflate(6, 6))
    image.blit(feed, rect)
    pg.draw.rect(image, RED, (rect.x - 6, rect.y - 50, 235, 46))
    text(image, "JIB CAMERA", rect.x + 11, rect.y - 27, 31, "code", PAPER, spacing=2)


def _shots(gpu, track, video):
    # One physics tick per frame at 30 fps plays the pan at quarter speed.
    scenes = {
        982: (("Camera operator", _tower, -52, 58, -16),),
        2072: (("Brabham Straight", _shoulder, -41, 41, -18),),
        2955: (
            ("Jib controls", _console, -151, -107, -119),
            ("Camera crane", _crane, -107, -60, -84),
            ("Remote head", _head, -60, 55, -32),
        ),
    }
    for station, poses in _passages(track, gpu.terrain, scenes):
        post = gpu.race_control.tv.posts[station]
        base = post.base.copy()
        if not post.remote:
            # Frame the operator relative to the road, irrespective of scaffold yaw.
            front = track.route[station] - base[:2, 3]
            x, y = front / np.linalg.norm(front)
            base[:2, :2] = ((y, x), (-x, y))
        for label, shot, start, end, still in scenes[station]:
            for tick in range(start, end) if video else (still,):
                car = poses[tick]
                image = _render(
                    gpu, car, *shot(base, car, (tick - start) / (end - start))
                )
                if post.number != car.number:
                    raise RuntimeError(f"Camera {station} lost car {car.number:02}")
                if shot is _head:
                    _inset(image, gpu, car, post)
                if tick == still:
                    yield label, image
                if video:
                    video.send(pg.image.tobytes(image, "RGB"))


def preview(output, movie=False):
    pg.font.init()
    output.mkdir(parents=True, exist_ok=True)
    sheet = pg.Surface((1980, 1352))
    sheet.fill(PAPER)
    text(sheet, "DOWNFORCE", 20, 42, 54, "title", INK)
    text(sheet, "ADELAIDE    /    TV CAMERAS", 1960, 42, 32, "code", RED, "right")
    track = Track(CIRCUIT)
    gpu = _GPU(
        track, bytearray(4 * SIZE[0] * SIZE[1]), grid_size=1, quality=graphics.HIGH
    )
    video = None
    try:
        if movie:
            import imageio_ffmpeg

            video = imageio_ffmpeg.write_frames(
                str(output / "Adelaide TV cameras.mp4"),
                SIZE,
                fps=30,
                quality=8,
                output_params=["-movflags", "+faststart"],
            )
            video.send(None)
        i = 0
        for label, image in _shots(gpu, track, video):
            pg.image.save(image, output / f"{label}.png")
            if label == "Camera crane":
                continue
            x, y = 20 + 980 * (i % 2), 84 + 634 * (i // 2)
            sheet.blit(pg.transform.smoothscale(image, (960, 576)), (x, y))
            text(sheet, label.upper(), x, y + 602, 25, "code", INK, spacing=2)
            i += 1
        pg.image.save(sheet, output / "Adelaide TV cameras.png")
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
