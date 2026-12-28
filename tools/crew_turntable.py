"""Render the four posed Wren models with a rotating full view and portrait."""

import argparse
import os
import sys
from math import sin, tau
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import moderngl as gl
import pygame as pg
from imageio_ffmpeg import write_frames

from downforce.draw import rule, text
from downforce.scene3d import rotation
from tools.preview_pit_crew import _studio

NAVY = (19, 35, 66)
GOLD = (248, 186, 48)
CREAM = (251, 248, 237)
SIZE = (1600, 900)
FPS = 30
STEPS = 5 * FPS


def _frame(ctx, label, index, name, parts, t):
    frame = pg.Surface(SIZE)
    frame.fill(NAVY)

    def camera(x, w, width, centre, tilt, angle, focus):
        model = rotation(angle)
        model[:3, 3] = -model[:3, :3] @ focus
        # Each studio pass accumulates shadow samples with additive blending.
        ctx.depth_func = "<"
        ctx.blend_func = gl.DEFAULT_BLENDING
        photo = _studio(
            ctx,
            {name: (model, parts)},
            (w * 2, 1540),
            width=width,
            centre=centre,
            tilt=tilt,
            samples=10,
        )
        frame.blit(pg.transform.smoothscale(photo, (w, 770)), (x, 69))

    # Pan around each tool's centre of mass. Slow down near the front view.
    start = (-0.15, 0.08, -0.14, 0.25)[index]
    turn = tau * t - sin(tau * t) * 0.67
    # Allow for shorter figures, keeping the chief's raised board in shot.
    top = max(float(mesh[:, 2].max()) for mesh in parts.values())
    centre = min(0.952, top / 2 + 0.05)
    camera(0, 720, 2.12, centre, 0.205, start + turn, (0, (0.015, 0.06, 0.174, 0.326)[index], 0))

    swing = sin(tau * t - 1.13)
    if name == "Crew chief":
        # Keep the whole signal board in the portrait alongside the headset.
        camera(723, 877, 1.17, 1.51, 0.184, 0.12 + 0.36 * swing, (-0.055, 0.05, 0))
    else:
        angle = (0.35, 0, -0.30, -0.30)[index] + 0.50 * swing
        centre = min(1.43 if name == "Tyre carrier" else 1.465, top - 0.32)
        camera(723, 877, 0.945, centre, 0.184, angle, (0, (0.052, 0, 0.147, 0.075)[index], 0))
    text(frame, "DOWNFORCE", 36, 34, 39, "title", CREAM)
    text(frame, "WREN   /   DF-89   /   1989", 1564, 34, 24, "code", CREAM, "right", spacing=2)
    text(frame, f"{index + 1:02d}   /   {name.upper()}", 36, 869, 26, "code", GOLD, spacing=1)
    text(
        frame, label.upper() + "    /    PIT CREW", 1564, 869, 21, "code", CREAM, "right", spacing=2
    )
    rule(frame, 0, 838, round((index + t) * 400), 838, GOLD, 4)
    return frame


def record(groups, output, label):
    pg.font.init()
    settings = (
        {"backend": "egl"} if sys.platform.startswith("linux") and not os.getenv("DISPLAY") else {}
    )
    ctx = gl.create_standalone_context(require=330, **settings)
    ctx.gc_mode = "auto"
    stream = write_frames(
        str(output),
        SIZE,
        fps=FPS,
        macro_block_size=1,
        codec="libx264",
        quality=None,
        output_params=["-threads", "4", "-preset", "fast", "-crf", "17", "-movflags", "+faststart"],
    )
    try:
        next(stream)
        for index, (name, (_, parts)) in enumerate(groups.items()):
            print(name, flush=True)
            for j in range(STEPS):
                frame = _frame(ctx, label, index, name, parts, j / (STEPS - 1))
                stream.send(pg.image.tobytes(frame, "RGB"))
    finally:
        stream.close()
        ctx.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    variants = parser.add_mutually_exclusive_group(required=True)
    variants.add_argument("--schoolgirls", action="store_true")
    variants.add_argument("--catgirls", action="store_true")
    variants.add_argument("--maids", action="store_true")
    args = parser.parse_args()
    if args.maids:
        from tools.preview_maid_crew import OUTPUT, lineup

        label = "Maid Service"
    elif args.schoolgirls:
        from tools.preview_schoolgirl_crew import OUTPUT, lineup

        label = "School Motor Club"
    else:
        from tools.preview_catgirl_crew import OUTPUT, lineup

        label = "Catgirls"
    OUTPUT.mkdir(exist_ok=True, parents=True)
    title = "Catgirl" if args.catgirls else label
    path = OUTPUT / f"Wren DF-89 - {title} turntable.mp4"
    record(lineup(), path, label)
    print(path)
