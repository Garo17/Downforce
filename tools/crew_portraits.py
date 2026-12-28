"""Render the garage's pit crew buttons from the in-game uniforms."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import moderngl as gl
import pygame as pg

from downforce import catgirl_rig, crew_rig, graphics, maid_rig, schoolgirl_rig
from downforce.car_mesh import _PAINT
from downforce.constructors_1989 import NAVY
from downforce.human_mesh import move
from downforce.identity import PAINTS
from downforce.scene3d import rotation
from tools.preview_pit_crew import _studio

SIZE = (78, 92)
OUTPUT = ROOT / "downforce/data/pit_crews.png"


def portrait(ctx, crew, paint=0):
    size = crew_rig.STANDARD
    if crew == "standard":
        rig = crew_rig.rig("chief", NAVY, pit=True)
        width, height = 0.34, 0.68
    elif crew == "catgirls":
        rig = catgirl_rig.rig("chief", _PAINT[paint])
        size = catgirl_rig.SIZE
        width, height = 0.38, size.neck[2] + 0.086
    elif crew == "schoolgirls":
        rig = schoolgirl_rig.rig("carrier", _PAINT[paint])
        size = schoolgirl_rig.SIZE
        width, height = 0.355, size.neck[2] + 0.065
    elif crew == "maids":
        rig = maid_rig.rig("chief", _PAINT[paint])
        size = maid_rig.SIZE
        width, height = 0.38, size.neck[2] + 0.085
    else:
        raise ValueError(f"Unknown pit crew: {crew}")
    # Keep the collars and headset in view without the raised hands or tools.
    parts = {"torso": rig["torso"], "head": move(rig["head"], size.neck)}
    for sign, side in ((-1, "left"), (1, "right")):
        parts[side] = move(rig[side + "_upper_arm"], size.shoulder(sign), rotation(x=-1.57)[:3, :3])
    ctx.depth_func = "<"
    image = _studio(
        ctx,
        {crew: (rotation(-0.25), parts)},
        (624, 736),
        width=width,
        centre=height,
        tilt=0.09,
        samples=48,
    )
    return pg.transform.smoothscale(image, SIZE)


if __name__ == "__main__":
    settings = (
        {"backend": "egl"} if sys.platform.startswith("linux") and not os.getenv("DISPLAY") else {}
    )
    ctx = gl.create_standalone_context(require=330, **settings)
    # Release each portrait's large shadow map and render targets before the next.
    ctx.gc_mode = "auto"
    try:
        atlas = pg.Surface((SIZE[0] * len(graphics.PIT_CREWS), SIZE[1] * len(PAINTS)))
        standard = portrait(ctx, "standard")
        for paint in range(len(PAINTS)):
            for i, crew in enumerate(graphics.PIT_CREWS):
                image = standard if crew == "standard" else portrait(ctx, crew, paint)
                atlas.blit(image, (i * SIZE[0], paint * SIZE[1]))
        pg.image.save(atlas, OUTPUT)
    finally:
        ctx.release()
