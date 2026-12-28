"""Paint High Tor, an optional hilly circuit for the PNG importer."""

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pygame as pg

from tools.make_circuits import spline

SIZE = (1050, 680)
KNOTS = (
    (246, 96),
    (428, 96),
    (683, 96),
    (841, 104),
    (929, 160),
    (956, 266),
    (905, 342),
    (766, 361),
    (693, 415),
    (641, 525),
    (549, 587),
    (428, 567),
    (368, 475),
    (294, 422),
    (174, 431),
    (101, 359),
    (96, 209),
    (150, 124),
)


def heights():
    """A crest near the end of the straight, a saddle and a banked return."""
    x, y = np.ogrid[: SIZE[0], : SIZE[1]]
    ridge = 10.5 * (1 - np.cos((x - 155) * np.pi / 510))
    bank = 2.75 * np.cos((y + 52) * np.pi / 305)
    saddle = 6 * np.exp(-(((x - 300) / 155) ** 2 + ((y - 411) / 138) ** 2))
    altitude = 4 + ridge + bank + saddle
    # The importer reads mean RGB, so distribute the remainder across channels
    # for 13 cm increments while keeping the image visually greyscale.
    total = np.rint(altitude * 765 / 100).astype(np.uint16)
    return ((total[..., None] + np.arange(3)) // 3).astype(np.uint8)


def build(folder):
    """Return the base PNG path. Import only this file, leaving both layers beside it."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "High_Tor.png"
    course, grip = pg.Surface(SIZE), pg.Surface(SIZE)
    course.fill("#599446")
    grip.fill("#808080")
    points = spline(KNOTS)
    for colour, radius in (("black", 48), ("#599446", 45), ("white", 18)):
        for p in points:
            pg.draw.circle(course, colour, p, radius)
    for p in points:
        pg.draw.circle(grip, "#949494", p, 18)
    pg.image.save(course, path)
    pg.image.save(pg.surfarray.make_surface(heights()), path.with_suffix(".height.png"))
    pg.image.save(grip, path.with_suffix(".surface.png"))
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "High Tor")
    print(build(parser.parse_args().output))
