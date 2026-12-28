"""Pose and export the actual Wren catgirl rigs alongside their pit equipment."""

import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from downforce import catgirl_rig, crew_mesh, crew_rig, crew_tools
from downforce.car_mesh import _Mesh, wheel_mesh
from downforce.constructors_1989 import NAVY
from downforce.crew_motion import _at, _pivot, _point, _shoe
from downforce.scene3d import rotation
from tools.crew_glb import write_glb
from tools.preview_pit_crew import _studio

OUTPUT = ROOT / "output/Adelaide 1995/1989/Catgirls"


def _place(mesh, model):
    """Bake a rigid bone or equipment pose into a worker's local frame."""
    data = mesh.copy()
    data[:, :3] = mesh[:, :3] @ model[:3, :3].T + model[:3, 3]
    data[:, 3:6] = mesh[:, 3:6] @ np.linalg.inv(model[:3, :3])
    data[:, 3:6] /= np.linalg.norm(data[:, 3:6], axis=1, keepdims=True)
    return data


def _study(build, size, role, tools, hands, *, height, lean, yaw, pitch, bank=0, wrists=None):
    feet = {
        "chief": (_shoe(-0.187, 0.1, 0.32), _shoe(0.11, -0.022, -0.11)),
        "gun": (_shoe(-0.118, -0.11, 0.05), _shoe(0.18, 0.16, -0.33)),
        "carrier": (_shoe(-0.211, 0.13, 0.34), _shoe(0.143, -0.22, -0.26)),
        "jack": (_shoe(-0.12, 0.08, 0.15), _shoe(0.24, -0.2, -0.40)),
    }[role]
    for foot in feet:
        foot[:2, 3] *= size.leg
    joints = crew_rig.pose(
        role,
        (0, 0, height),
        lean,
        yaw,
        pitch,
        feet,
        hands,
        head_bank=bank,
        wrists=wrists,
        size=size,
    )
    if role == "chief":
        # The headset is a reverse reach. Bend the elbow out in front of
        # the chest instead of behind the shoulder as for the stop signal.
        shoulder = joints["right_upper_arm"][:3, 3]
        joints["right_upper_arm"], joints["right_forearm"] = crew_rig._arm(
            shoulder, hands[1], (0.47, 1, -0.9), size
        )
    rig = build(role, NAVY)
    if "skirt" in rig:
        from downforce.maid_dress import skirt_pose

        joints["skirt"] = skirt_pose(joints)
    return {name: _place(rig[name], model) for name, model in joints.items()} | tools


def _gunner(build, size):
    wrench = _Mesh()
    crew_tools.wheel_gun(wrench)
    mount = _at(0.189, 0.382, 1.065 * size.leg, -1.26, -0.27)
    a = _point(mount, (0, -0.285, -0.165))
    hose = _Mesh()
    for b in (
        (-0.12, 0.31, 0.69),
        (-0.23, 0.33, 0.22),
        (-0.27, 0.34, 0.068),
        (-0.316, 0.346, 0.019),
        (-0.407, 0.327, 0.012),
        (-0.46, 0.25, 0.012),
        (-0.48, 0.006, 0.012),
        (-0.428, -0.25, 0.012),
        (-0.35, -0.48, 0.012),
    ):
        hose.rod(a, b, 0.011, 0x1E1F2E, n=8, shine=0.12, caps=True)
        a = b
    hands = [_point(mount, p) for p in ((-0.019, -0.275, -0.084), (0.02, -0.136, -0.054))]
    return _study(
        build,
        size,
        "gun",
        {"Wheel gun": _place(wrench.finish(), mount), "Air hose": hose.finish()},
        hands,
        height=0.915,
        lean=0.035,
        yaw=-0.18,
        pitch=-0.065,
        bank=0.06,
    )


def _chief(build, size):
    # Listen for the release call with the free glove against the right earcup.
    height = 0.929
    ear = (0.171, 0.067, height * size.leg + size.neck[2] + 0.046)
    return _study(
        build,
        size,
        "chief",
        {"Brake board": crew_mesh.equipment("chief")},
        (crew_mesh.PADDLE_GRIP, ear),
        height=height,
        lean=0.025,
        yaw=-0.28,
        pitch=0.027,
        bank=-0.035,
        wrists=(None, rotation(0.16, y=-0.25, x=2.29)[:3, :3]),
    )


def _carrier(build, size, slick):
    mount = _at(0.018, 0.43, 0.824 * size.leg, -0.41)
    hands = [_point(mount, (s * 0.354, 0.038, 0.114)) for s in (-1, 1)]
    wrists = [(mount @ rotation(y=-s * 0.32, x=-0.1))[:3, :3] for s in (-1, 1)]
    return _study(
        build,
        size,
        "carrier",
        {"Rear slick": _place(slick, mount)},
        hands,
        height=0.889,
        lean=0.182,
        yaw=0.28,
        pitch=0.033,
        bank=0.105,
        wrists=wrists,
    )


def _jack(build, size):
    trolley = _Mesh()
    crew_tools.front_jack(trolley, handle=False)
    crew_tools.jack_saddle(trolley)
    lever = _Mesh()
    crew_tools.jack_handle(lever)
    base = _at(-0.035, 0.963)
    bar = base @ _pivot(crew_tools.JACK_PIVOT, -0.6)
    tools = {"Trolley": _place(trolley.finish(), base), "Lever": _place(lever.finish(), bar)}
    return _study(
        build,
        size,
        "jack",
        tools,
        (_point(bar, (-0.115, -1.11, 0.86)), _point(bar, (0.115, -1.11, 0.86))),
        height=0.914,
        lean=0.063,
        yaw=0.181,
        pitch=-0.045,
        bank=0.065,
    )


def lineup(build=catgirl_rig.rig, *, slick=None, size=catgirl_rig.SIZE):
    if slick is None:
        slick = wheel_mesh(False, vintage=True)
    return {
        "Wheel gunner": (_at(-1.223, 0, 0, -0.22), _gunner(build, size)),
        "Crew chief": (_at(-0.371, -0.085), _chief(build, size)),
        "Tyre carrier": (_at(0.414, 0.027, 0, 0.005), _carrier(build, size, slick)),
        "Front jack": (_at(1.257, 0.0, 0, 0.251), _jack(build, size)),
    }


def photograph(groups, *, samples=96):
    import moderngl as gl
    import pygame as pg

    settings = (
        {"backend": "egl"} if sys.platform.startswith("linux") and not os.getenv("DISPLAY") else {}
    )
    ctx = gl.create_standalone_context(require=330, **settings)
    try:
        image = _studio(
            ctx, groups, (4800, 3000), width=3.68, centre=0.901, tilt=0.205, samples=samples
        )
        return pg.transform.smoothscale(image, (2400, 1500))
    finally:
        ctx.release()


if __name__ == "__main__":
    import pygame as pg

    OUTPUT.mkdir(exist_ok=True, parents=True)
    groups = lineup()
    write_glb(OUTPUT / "Wren DF-89 - Catgirl crew.glb", groups)
    pg.image.save(photograph(groups), OUTPUT / "Wren DF-89 - Catgirl crew.png")
    print(OUTPUT)
