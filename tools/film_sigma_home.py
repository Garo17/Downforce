"""Render SIGMA returning from the race. Run sigma_home_audio.py before --movie."""

import argparse
import subprocess
import sys
from math import sin
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from downforce.car_mesh import _Mesh
from downforce.scene3d import rotation
from tools import sigma_helmet, sigma_props, sigma_roll
from tools import sigma_home as act
from tools import sigma_home_crew as crew
from tools import sigma_home_path as path
from tools import sigma_home_set as setting
from tools.film_sigma import BUILD, OUTPUT, Studio, encode, get_ffmpeg_exe, pg, read_rig
from tools.sigma_car import steering_mesh
from tools.sigma_departure import matrix

STEM = "SIGMA - After the flag"
FPS = 60
OFF = matrix((0, 0, -20))
WIDTH = 0.078
PANELS = 16


def flags():
    # A joint chain keeps the gingham intact as air rolls along the fabric.
    result = {}
    anchor = _Mesh()
    anchor.rod(
        (-26.5, 7.72, 0.84), (-26.5, 7.72, 2.44), 0.030, 0x434B58, n=12, caps=True
    )
    anchor.ball((-26.5, 7.72, 2.46), (0.049, 0.049, 0.049), 0xC9C2AE)
    result["Flagstaff"] = anchor.finish()
    for i in range(PANELS):
        m = _Mesh()
        for j in range(5):
            z = -2 * WIDTH * j
            tint = 0xEDEBD9 if (i // 2 + j) % 2 else 0x171C28
            m.face(
                tint,
                [
                    (x, 0, h)
                    for x, h in (
                        (0, z),
                        (WIDTH, z),
                        (WIDTH, z - 2 * WIDTH),
                        (0, z - 2 * WIDTH),
                    )
                ],
                0.11,
            )
        result[f"Flag {i:02d}"] = m.finish()
    return result


def wave(t):
    p = np.array((-26.5, 7.72, 2.395))
    matrices = {"Flagstaff": np.eye(4)}
    for i in range(PANELS):
        f = (i + 0.5) / PANELS
        theta = (
            -1.14
            + 0.65 * sin(9 * f - 9.4 * t) * (0.57 + 0.54 * f)
            + 0.24 * sin(14 * f - 5 * t)
        )
        m = rotation(z=theta)
        m[:3, 3] = p
        matrices[f"Flag {i:02d}"] = m
        p += m[:3, 0] * WIDTH
    return matrices


class Home:
    camera = staticmethod(act.camera)
    afternoon = True
    sun = (-1.68, 1.91, 1.31)

    def __init__(self, data):
        self.data = data
        self.props = {
            **sigma_roll.parts(),
            "Steering wheel": steering_mesh(),
            "SIGMA helmet": sigma_helmet.shell(),
            "Visor": sigma_helmet.visor(),
            "Visor rim": sigma_helmet.visor_rim(),
            "Switch panel": sigma_props.panel(),
            "Starter": sigma_props.starter(),
            "Ignition": sigma_props.lamps(),
            "Rain light": sigma_props.tail_light(),
            **crew.parts(),
            **flags(),
        }
        v = data["vertices"].copy()
        begin = np.flatnonzero(v[:, 8] != 1)[0]
        end = np.flatnonzero(v[:, 8] == 2)[-1] + 1
        self.centre = data["pivots"][list(data["names"]).index("head")] + (0, 0, 0.105)
        v[begin:end, :3] += (self.centre - v[begin:end, :3]) * 0.75
        self.geometry = [setting.garage(), v, *self.props.values()]

    @staticmethod
    def aperture(t):
        if t < 2.85:
            return 0.00135 + 0.0041 * act.ease(t, 1.44, 2.42)
        if t < 4.65:
            return 0.009
        if t < 7.75:
            return 0.004
        if t < 11.22:
            return 0.0037
        if t < 14.10:
            return 0.010
        return 0.0035

    def transforms(self, t):
        pose, shell, visor = act.performance(self.data, t)
        a = path.matrices(t)
        car = a["body"]
        a.update(
            {
                "Steering wheel": car @ path.steering(t),
                "SIGMA helmet": car @ shell,
                "Visor": car @ visor,
                "Visor rim": car @ visor,
                "Switch panel": car,
                "Starter": car,
                "Ignition": car if t < path.OFF else None,
                "Rain light": car if t < path.OFF else None,
                **crew.matrices(t),
                **wave(t),
            }
        )
        return (car @ pose).astype("f4"), a

    def sample(self, t, actor):
        pose, models = self.transforms(t)
        return (
            pose,
            [np.eye(4), np.eye(4), *[models[n] for n in self.props]],
            act.face(t),
        )

    def export(self):
        clock = np.arange(round(FPS * act.DURATION)) / FPS
        rows = []
        rigid = {k: [] for k in self.props}
        for t in clock:
            pose, models = self.transforms(t)
            rows.append(pose)
            for n in self.props:
                m = models[n]
                rigid[n].append(OFF if m is None else m)
        assets = {}
        for i, (name, geo) in enumerate(self.props.items()):
            assets["mesh_" + str(i)] = geo
            assets["xform_" + str(i)] = np.stack(rigid[name])
        tmp = BUILD / "home.stage.npz"
        np.savez_compressed(
            tmp,
            pose=np.stack(rows),
            camera=np.stack([act.camera(t) for t in clock]),
            face=np.stack([act.face(t) for t in clock]),
            names=self.data["names"],
            keys=self.data["keys"],
            tuck=np.ones(len(rows)),
            packed_center=self.centre,
            paddock=self.geometry[0],
            labels=list(self.props),
            fps=FPS,
            home=True,
            **assets,
        )
        tmp.replace(BUILD / "home.npz")
        print("Saved motion", len(clock), flush=True)


def mux():
    subprocess.run(
        [
            get_ffmpeg_exe(),
            "-v",
            "error",
            "-y",
            "-i",
            str(BUILD / "home_picture.mp4"),
            "-i",
            str(BUILD / "home.wav"),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-movflags",
            "+faststart",
            "-metadata",
            "title=SIGMA | After the flag",
            str(OUTPUT / (STEM + ".mp4")),
        ],
        check=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--take", action="store_true")
    p.add_argument("--movie", action="store_true")
    p.add_argument("--stills", nargs="+", type=float)
    p.add_argument("--width", type=int, default=1920)
    args = p.parse_args()
    data = read_rig()
    clip = Home(data)
    if args.take:
        clip.export()
    if args.movie or args.stills:
        studio = Studio(data, args.width, 4, clip)
        for t in args.stills or ():
            f = pg.image.frombytes(studio.frame(t), studio.size, "RGB", True)
            pg.image.save(f, BUILD / f"home{t:05.2f}.png")
        if args.movie:
            assert args.width == 1920
            encode(studio, FPS, BUILD / "home_picture.mp4", 0, act.DURATION, act.CUTS)
            mux()
