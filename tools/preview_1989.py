"""Render the DF-89 field in the inspection studio, one car per constructor."""

import argparse
import os
import sys
from math import cos, radians, sin
from pathlib import Path
from types import SimpleNamespace

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce.adelaide_1989 import Car1989
from downforce.car_1989_mesh import livery
from downforce.constructors_1989 import team_for
from downforce.damage3d import parts
from downforce.draw import DARK, GOLD, WHITE, text
from downforce.graphics import HIGH
from downforce.renderer3d import _GPU
from downforce.scene3d import Pose, rotation

OUTPUT = ROOT / "output/Adelaide 1995/DF-89 models/Constructors"
SIZE = (1920, 1008)
CELL = (1600, 490)
CENTRE = 0.225  # Between the wing tips, forward of the simulation origin.


class Studio:
    """Keep the inspection lighting, dynamic shadows and complete race assemblies."""

    def __init__(self, gpu):
        self.gpu = gpu
        # A soft contact shadow around the floor and tyres. Extend the outer
        # edges to fill the frame even at a grazing angle in the profile view.
        edge = np.r_[-36, np.linspace(-6, 6, 181), 36]
        x, y = np.meshgrid(edge, edge)
        tone = 0.77 + 0.21 * np.exp(-0.06 * (x**2 + y**2))
        tone -= 0.51 * np.exp(-((x / 1.75) ** 4 + (y / 0.65) ** 4))
        for axle in (-Car1989.REAR, Car1989.FRONT):
            for side in (-1, 1):
                dx = (x + CENTRE - axle) / 0.28
                dy = (y - side * Car1989.HALF_TRACK) / 0.23
                tone -= 0.48 * np.exp(-(dx**2 + dy**2))
        floor = np.zeros((*x.shape, 10), "f4")
        floor[:, :, 0], floor[:, :, 1] = x, y
        floor[:, :, 2], floor[:, :, 5] = -0.001, 1
        floor[:, :, 6:9] = tone[:, :, None] * (0.936, 0.949, 0.97)
        i = np.arange(x.size, dtype="i4").reshape(x.shape)[:-1, :-1]
        j = i + len(edge)
        self.floor = gpu._mesh(floor, np.stack((i, i + 1, j + 1, j, i, j + 1), axis=-1))

    def parts(self, view, paint):
        (pose,) = view.poses
        yield self.floor, rotation(pose.heading)
        yield from parts(self.gpu, pose, paint)


def _shot(gpu, number, profile):
    # Portrait and elevation use a common scale. Only the portrait has
    # perspective so the profiles can be compared directly across teams.
    azimuth, tilt = (180, 4) if profile else (144, 18)
    light = radians(-194 if profile else -160)
    heading = radians(azimuth) + light
    car = Car1989(-CENTRE * cos(heading), -CENTRE * sin(heading), heading)
    ct, st = cos(radians(tilt)), sin(radians(tilt))
    axes = np.array(((1, 0, 0), (0, st, -ct), (0, ct, st))) @ rotation(-light)[:3, :3]
    w, h = SIZE
    ppm = w / 4.96
    height = 0.53 if profile else 0.43
    camera = np.eye(4)
    camera[:3, :3] = np.diag((2 * ppm / w, 2 * ppm / h, -0.025)) @ axes
    camera[1, 3] = 2 * ppm * ct * height / h
    if not profile:
        camera[3, :3] = -0.036 * axes[2]
        camera[3, 3] += 0.036 * st * height
    view = SimpleNamespace(
        inspection=True,
        mode=0,
        origin=(0, 0),
        altitude=0,
        size=SIZE,
        matrix=camera,
        eye=axes[2],
        poses=(Pose.sample(number - 7, car),),
    )
    gpu.draw(view, None, 0)
    return pg.image.frombuffer(gpu.pixels, SIZE, "RGBX").copy()


def _label(page, x, y, width, number, name):
    text(page, f"#{number:02d}", x + 32, y, 52, "code", GOLD)
    base, trim = livery(number)
    pg.draw.rect(page, base, (x + 146, y - 16, 66, 32))
    pg.draw.rect(page, trim, (x + 212, y - 16, 34, 32))
    text(page, "DF-89", x + 286, y, 47, "title", WHITE, spacing=2)
    text(page, "1989 REFERENCE", x + width - 852, y, 29, "code", GOLD, spacing=2)
    text(page, name, x + width - 32, y, 46, "strong", WHITE, "right", max_w=512)


def preview(output):
    pg.font.init()
    output.mkdir(parents=True, exist_ok=True)
    w, h = CELL
    sheet = pg.Surface((2 * w, 7 * h))
    sheet.fill(DARK)
    pg.draw.rect(sheet, GOLD, (64, 78, 155, 11))
    text(sheet, "DOWNFORCE", 66, 150, 54, "code", GOLD, spacing=7)
    text(sheet, "ADELAIDE   /   DF-89", 60, 270, 142, "title", WHITE, max_w=w - 120)
    text(sheet, "1989     13 TEAMS     26 CARS", 66, 406, 44, "code", WHITE, spacing=3)
    gpu = _GPU(None, bytearray(4 * SIZE[0] * SIZE[1]), quality=HIGH)
    try:
        gpu.pit_box = Studio(gpu)
        for i, number in enumerate(range(7, 33, 2), start=1):
            name = team_for(number).name
            front = _shot(gpu, number, False)
            side = _shot(gpu, number, True)
            x, y = (i % 2) * w, (i // 2) * h
            _label(sheet, x, y + 36, w, number, name)
            for j, image in enumerate((front, side)):
                shot = pg.transform.smoothscale(image, (w // 2 - 4, h - 72))
                sheet.blit(shot, (x + j * w // 2, y + 72))

            page = pg.Surface((SIZE[0], 120 + SIZE[1] + 720))
            page.fill(DARK)
            _label(page, 0, 58, SIZE[0], number, name)
            page.blit(front, (0, 116))
            page.blit(side, (0, 120 + SIZE[1]), (0, 144, SIZE[0], 720))
            pg.image.save(
                page, output / f"DF-89 #{number:02d} - {name.replace('/', '-')}.png"
            )
        pg.image.save(sheet, output / "DF-89 - Constructors.png")
    finally:
        gpu.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    preview(parser.parse_args().output)
