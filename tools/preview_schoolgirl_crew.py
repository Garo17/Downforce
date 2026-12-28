"""Wren School Motor Club portrait and posed glTF model."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from downforce import schoolgirl_rig, wheel_1989_mesh
from downforce.car_mesh import _wheel_mesh
from tools.crew_glb import write_glb
from tools.preview_catgirl_crew import lineup as pose_crew
from tools.preview_catgirl_crew import photograph

OUTPUT = ROOT / "output/Adelaide 1995/1989/Schoolgirls"
STEM = "Wren DF-89 - School Motor Club crew"


def lineup():
    # The reference's gold demonstration wheel is exclusive to the portrait.
    rim = wheel_1989_mesh.rim_for(7)._replace(lip=0xE3AD54, face=0xAE702B)
    slick = _wheel_mesh(False, False, False, False, rim, False)
    return pose_crew(schoolgirl_rig.rig, slick=slick, size=schoolgirl_rig.SIZE)


if __name__ == "__main__":
    import pygame as pg

    OUTPUT.mkdir(exist_ok=True, parents=True)
    groups = lineup()
    write_glb(OUTPUT / f"{STEM}.glb", groups)
    pg.image.save(photograph(groups), OUTPUT / f"{STEM}.png")
    print(OUTPUT)
