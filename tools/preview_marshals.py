"""Photograph Adelaide's marshal posts through the game's offscreen renderer."""

import argparse
import os
import subprocess
import sys
from math import atan2, hypot
from pathlib import Path
from types import SimpleNamespace

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import finish_flag
from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import Car1989
from downforce.adelaide_event import _POSTS, Signals
from downforce.damage import Hazard
from downforce.draw import INK, PAPER, RED, text
from downforce.human_mesh import move
from downforce.marshal_mesh import marshal, signal_arm
from downforce.renderer3d import _GPU
from downforce.scene3d import Pose, rotation
from downforce.storm import Conditions
from downforce.track import Track
from tools.crew_glb import write_glb
from tools.recording import FPS, raw_command

SIZE = (1920, 1440)
OUTPUT = ROOT / "output/Adelaide 1995/Marshals"


def _chequered(tick):
    """Freeze the same two-handed stroke as the trackside renderer for glTF."""

    def posed(mesh, frame):
        return move(mesh, frame[:3, 3], frame[:3, :3])

    legs, _, head = marshal(0, 1, split=True, two_handed=True)
    torso, upper, lower, held = finish_flag.meshes()
    pose = finish_flag.pose(tick)
    body = np.vstack((legs, posed(torso, pose.torso)))
    arms = []
    for shoulder, elbow in (pose.right, pose.left):
        arms.extend((posed(upper, shoulder), posed(lower, elbow)))
    arms.extend((posed(held, pose.pole), posed(finish_flag.sheet(tick), pose.pole)))
    return body, posed(head, pose.torso), np.vstack(arms)


def lineup():
    """Three static poses, with separately selectable heads and signalling arms."""
    groups = {}
    stations = (0, *_POSTS)
    for name, station, phase, x, yaw in (
        ("Chequered flag", 0, 0, -1.12, 1.07),
        ("Standby", 2831, None, 0, -0.3),
        ("Local yellow", 133, 1.36, 1.12, -1.07),
    ):
        if station == 0:
            body, head, arm = _chequered(phase)
        else:
            body, head = marshal(stations.index(station), _POSTS[station])
            arm = signal_arm(phase).copy()
        # The game brightens backlit cloth beyond the glTF vertex colour range.
        arm[:, 6:9] = arm[:, 6:9].clip(0, 1)
        model = rotation(yaw)
        model[0, 3] = x
        groups[name] = model, {"Body": body, "Head": head, "Signal arm": arm}
    return groups


def _camera(post, aim, offset, span):
    """Look at a point in the post's local frame, in metres from the platform."""
    model = np.frombuffer(post, dtype="f4").reshape(4, 4).T
    centre = model[:3, :3] @ aim + model[:3, 3]
    vector = model[:3, :3] @ offset
    distance = np.linalg.norm(vector)
    eye = vector / distance
    right = np.cross(eye, (0, 0, 1))
    right /= np.linalg.norm(right)
    view = np.eye(4)
    view[:3, :3] = (right, np.cross(eye, right), eye)
    view[:3, 3] = -view[:3, :3] @ centre
    w, h = SIZE
    ppm = w / span
    clip = np.diag((2 / span, 2 * ppm / h, 1, 1))
    clip[3, 2] = -1 / distance
    clip[2] = clip[3]
    clip[2, 3] -= 0.2 / distance
    horizon = 0.5 - ppm * distance / h * eye[2] / hypot(*eye[:2])
    return SimpleNamespace(
        size=SIZE,
        mode=4,
        origin=centre[:2],
        altitude=centre[2],
        eye=eye,
        ppm=ppm,
        matrix=clip @ view,
        sky_heading=(-atan2(*eye[:2]), horizon, ppm * distance / w),
    )


def _capture(gpu, station, aim, offset, span, elapsed, *, active=True, poses=()):
    control = gpu.race_control
    view = _camera(control.posts[station], aim, offset, span)
    view.signals = Signals(elapsed, active and station == 0)
    hazards = ()
    if active and station:
        # Trigger the same yellow as a spill just beyond the post in a race.
        hazards = (
            Hazard("oil", *control.road[station + 5], 1, elapsed + 12, 7, elapsed),
        )
    gpu.draw(view, poses, 0, Conditions(elapsed, hazards))
    return pg.image.frombuffer(gpu.pixels, SIZE, "RGBX").copy()


def _portrait(gpu, station):
    # The marshal faces upstream, which alternates with the side of the road.
    offset = (2 * _POSTS.get(station, 1), 6, -0.15)
    return _capture(gpu, station, (0, 0, 1.34), offset, 1.55, 50, active=False)


def _winner(gpu, distance=0):
    """Place the DF-89 on the pit straight at a signed distance from the line."""
    road = gpu.race_control.road
    axis = road[1] - road[-1]
    axis = axis / np.linalg.norm(axis)
    car = Car1989(*(road[0] + distance * axis), atan2(axis[1], axis[0]))
    car.vx, car.vy = 60 * axis
    car.wheel_spin = distance / 0.33
    return Pose.sample(0, car, gpu.terrain)


def _shots(gpu):
    yield "Standby", _portrait(gpu, 2831)
    yield "Local yellow", _capture(gpu, 133, (0, 1, 1.36), (-9, 7, 2.4), 4.3, 50.55)
    yield "Chequered flag", _capture(gpu, 0, (0, 1.2, 1.05), (11, 5, 0.2), 5.1, 91.96)
    yield (
        "Finish line",
        _capture(gpu, 0, (0, 4, 0.3), (9, 14, 1.6), 13, 91.1, poses=(_winner(gpu),)),
    )


def _movie(gpu, output):
    """Record both signals in real time and the crossing at 1/8 speed."""
    frames = 10 * FPS
    command = raw_command(SIZE, output / "Adelaide marshals.mkv", frames)
    with subprocess.Popen(command, stdin=subprocess.PIPE) as video:
        for i in range(frames):
            t = i / FPS
            if t < 2:
                image = _capture(
                    gpu,
                    2831,
                    (0, 0, 1.34),
                    (-1 - t, 6, -0.15),
                    1.75 - 0.12 * t,
                    50,
                    active=False,
                )
            elif t < 5:
                image = _capture(gpu, 133, (0, 1, 1.61), (-9, 7, 2.4), 5.2, 48 + t)
            elif t < 8:
                image = _capture(gpu, 0, (0, 1.2, 1.05), (11, 5, 0.2), 5.1, 83 + t)
            else:
                dt = (t - 9) / 8
                image = _capture(
                    gpu,
                    0,
                    (0, 4, 0.3),
                    (9, 14, 1.6),
                    13,
                    91.125 + dt,
                    poses=(_winner(gpu, 60 * dt),),
                )
            video.stdin.write(pg.image.tobytes(image, "RGB"))
    if video.returncode:
        raise subprocess.CalledProcessError(video.returncode, command)


def _portraits(gpu):
    posts = gpu.race_control.posts
    sheet = pg.Surface((2020, 20 + 410 * ((len(posts) + 3) // 4)))
    sheet.fill(PAPER)
    for i, station in enumerate(posts):
        x, y = 20 + 500 * (i % 4), 20 + 410 * (i // 4)
        shot = pg.transform.smoothscale(_portrait(gpu, station), (480, 360))
        sheet.blit(shot, (x, y))
        label = f"POST {station:04d}" if station else "FINISH LINE"
        text(sheet, label, x, y + 382, 22, "code", INK, spacing=2)
    return sheet


def preview(output, all_posts=False, movie=False):
    pg.font.init()
    output.mkdir(parents=True, exist_ok=True)
    write_glb(output / "Adelaide marshals.glb", lineup(), double_sided=True)
    sheet = pg.Surface((1980, 1640))
    sheet.fill(PAPER)
    text(sheet, "DOWNFORCE", 20, 42, 54, "title", INK)
    text(sheet, "ADELAIDE    /    FLAG MARSHALS", 1960, 42, 32, "code", RED, "right")
    gpu = _GPU(Track(CIRCUIT), bytearray(4 * SIZE[0] * SIZE[1]))
    try:
        for i, (label, image) in enumerate(_shots(gpu)):
            pg.image.save(image, output / f"{label}.png")
            x, y = 20 + 980 * (i % 2), 84 + 778 * (i // 2)
            sheet.blit(pg.transform.smoothscale(image, (960, 720)), (x, y))
            text(sheet, label.upper(), x, y + 746, 25, "code", INK, spacing=2)
        if all_posts:
            pg.image.save(_portraits(gpu), output / "All marshal posts.png")
        pg.image.save(sheet, output / "Adelaide marshals.png")
        if movie:
            _movie(gpu, output)
    finally:
        gpu.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument(
        "--all-posts", action="store_true", help="Include a portrait of each marshal"
    )
    parser.add_argument(
        "--movie", action="store_true", help="Record a 1440p60 Matroska film"
    )
    args = parser.parse_args()
    preview(args.output, args.all_posts, args.movie)
