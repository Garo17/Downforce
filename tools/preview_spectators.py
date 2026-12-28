"""Photograph the spectator meshes at a chosen second on the race clock."""

import argparse
import os
import random
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import graphics
from downforce.adelaide_event import _rail_fans
from downforce.adelaide_grandstands import Bank
from downforce.adelaide_stand_mesh import draw_bank
from downforce.goldstone import RED, _Mesh, _Site, _stand
from downforce.renderer3d import _GPU, _uniform
from downforce.storm import Conditions
from tools.preview_marshals import _camera

OUTPUT = ROOT / "output/qa/spectators"
SIZE = (1920, 1080)


class _Preview(_GPU):
    """Isolate the three sections on a flat field, using normal scenery draws."""

    def _scenery(self, track, terrain, slots, scenery_mesh):
        mesh = _Mesh(spectators=self.spectators)
        _rail_fans(_Site(mesh, (20, 30), (0, -1)), random.Random(17))
        bank = Bank("Jones", 75, 30, 0, -1, 48, 10, "silver")
        draw_bank(mesh, bank)
        _stand(_Site(mesh, (130, 30), (0, -1)), random.Random(1967), RED)
        return mesh.vertices(), np.array([[[116, 146, 83]]], dtype="u1")


def _view(x, aim, offset, span):
    local = np.diag([-1.0, -1.0, 1.0, 1.0])
    local[:2, 3] = x, 30
    view = _camera(_uniform(local), aim, offset, span)
    view.matrix[1] *= view.size[1] / view.size[0] * SIZE[0] / SIZE[1]
    view.size = SIZE
    # Keep the followed-car cutaway clear of the crowd in the front rows.
    view.origin = (x, 20)
    view.altitude = 0
    return view


def _movie(gpu, views, elapsed, output):
    """Hold the camera still for three seconds per section to check the waves."""
    import imageio_ffmpeg

    fps = 30
    video = imageio_ffmpeg.write_frames(
        str(output / "Spectators.mp4"),
        SIZE,
        pix_fmt_in="rgba",
        fps=fps,
        quality=8,
        macro_block_size=8,
        output_params=["-movflags", "+faststart"],
    )
    video.send(None)
    try:
        for view in views:
            for frame in range(3 * fps):
                gpu.draw(view, (), 0, Conditions(elapsed + frame / fps))
                video.send(gpu.pixels)
    finally:
        video.close()


def preview(output, elapsed, movie=False):
    output.mkdir(parents=True, exist_ok=True)
    field = SimpleNamespace(
        adelaide=False,
        width=150,
        height=60,
        layers={},
        cells=np.zeros((120, 300), "u1"),
    )
    views = {
        "Rail": _view(20, (0, 0, 1.65), (-1.2, 10, -0.65), 7.45),
        "Adelaide": _view(75, (0, 0, 4.85), (8, 34, -1.5), 24),
        "Seats": _view(75, (-3.4, 0.4, 5.95), (-3, 12, 0.15), 8),
        "Goldstone": _view(130, (0, 0, 3.65), (-8, 26, -1.2), 18),
    }
    gpu = _Preview(
        field, bytearray(4 * SIZE[0] * SIZE[1]), grid_size=1, quality=graphics.HIGH
    )
    try:
        image = pg.image.frombuffer(gpu.pixels, SIZE, "RGBX")
        for name, view in views.items():
            gpu.draw(view, (), 0, Conditions(elapsed))
            pg.image.save(image, output / f"{name}.png")
        if movie:
            _movie(gpu, views.values(), elapsed, output)
    finally:
        gpu.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--time", type=float, default=5.0, help="Race clock in seconds")
    parser.add_argument(
        "--movie",
        action="store_true",
        help="Film all four sections using imageio-ffmpeg",
    )
    args = parser.parse_args()
    preview(args.output, args.time, args.movie)
