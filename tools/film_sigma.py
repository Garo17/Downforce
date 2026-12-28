"""Render SIGMA's pit-lane walk and cockpit entry to MP4, or sample it in stills.

First run sigma_bind.py on the racing suit with bpy 4.2. The film uses
the project's ModernGL environment and imageio-ffmpeg. --take also
exports camera and performance data for tools/sigma_take.py.
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import moderngl as gl
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import pygame as pg
from imageio_ffmpeg import get_ffmpeg_exe

from tools.sigma_car import car_mesh, steering_mesh
from tools.sigma_entry import DURATION, camera, expression, pose, unit, wheel_pose
from tools.sigma_paddock import paddock
from tools import recording

BUILD = ROOT / "build/sigma_entry"
OUTPUT = ROOT / "output/Adelaide 1989/SIGMA"
STEM = "SIGMA - Taking the wheel"


def mat(m):
    return np.ascontiguousarray(m.T, dtype="f4").tobytes()


def lens(cam):
    eye = cam[:3]
    d = cam[3:6] - eye
    length = np.linalg.norm(d)
    direction = d / length
    right = unit(np.cross((0, 0, 1), direction))
    up = np.cross(direction, right)
    w = cam[-1] / length
    vp = np.eye(4)
    vp[:, :3] = (right * 2 / w, up * 2 / w * 16 / 9, direction * 1.001, direction)
    vp[:, 3] = -vp[:, :3] @ eye
    vp[2, 3] -= 0.162
    return vp, direction, right * w, up * w * 9 / 16, length


def read_rig():
    return dict(np.load(BUILD / "bind.npz"))


def export(data, fps):
    clock = np.arange(round(DURATION * fps)) / fps
    # Publish the complete archive together so opening it from Blender
    # during a new render never exposes a partial animation.
    stage = BUILD / "take.staging.npz"
    np.savez(
        stage,
        names=data["names"],
        keys=data["keys"],
        fps=fps,
        pose=np.stack([pose(data, t) for t in clock]),
        camera=np.stack([camera(t) for t in clock]),
        face=np.stack([expression(t) for t in clock]),
        car=car_mesh(steering=False),
        paddock=paddock(),
        wheel=steering_mesh(),
        wheel_pose=np.stack([wheel_pose(t) for t in clock]),
    )
    stage.replace(BUILD / "take.npz")


class Studio:
    def __init__(self, data, width, samples, clip=None):
        self.clip = clip
        self.rig = data
        self.size = (width, width * 9 // 16)
        ctx = self.ctx = gl.create_standalone_context(require=430)
        print(ctx.info["GL_RENDERER"], self.size, flush=True)
        code = (
            Path(__file__).with_name("sigma_film.glsl").read_text().split("//// ")[1:]
        )
        shader = dict(s.split("\n", 1) for s in code)
        self.paint = ctx.program(
            vertex_shader=shader["MESH"], fragment_shader=shader["SHADE"]
        )
        self.z = ctx.program(
            vertex_shader=shader["MESH"], fragment_shader="#version 430\nvoid main(){}"
        )
        self.fx = []
        for key in ("OCCLUSION", "FINISH"):
            p = ctx.program(vertex_shader=shader["QUAD"], fragment_shader=shader[key])
            self.fx.append((p, ctx.vertex_array(p, [])))
        self.paint["atlas"] = 0
        self.paint["grain"] = 1
        self.paint["shadow"] = 2
        self.afternoon = getattr(clip, "afternoon", False)
        self.paint["afternoon"] = self.afternoon
        self.paint["workLights"] = 7
        self.fx[0][0]["afternoon"] = self.afternoon
        self.fx[0][0]["colour"] = 3
        self.fx[0][0]["normals"] = 4
        self.fx[1][0]["plate"] = 5
        self.atlas = ctx.texture((4096, 4096), 3, data["rgb"].tobytes())
        self.atlas.build_mipmaps()
        self.atlas.anisotropy = 8
        self.noise = ctx.texture(
            (1024, 1024),
            1,
            np.random.default_rng(7)
            .integers(0, 256, (1024, 1024), dtype="u1")
            .tobytes(),
        )
        self.noise.build_mipmaps()
        self.maps = []
        self.shadow = ctx.depth_texture((4096, 4096))
        self.shadow.repeat_x = self.shadow.repeat_y = False
        self.shadow.filter = (gl.LINEAR, gl.LINEAR)
        self.light_buffer = ctx.framebuffer(depth_attachment=self.shadow)
        if self.afternoon:
            self.work_depth = ctx.depth_texture((2048, 2048))
            self.work_depth.repeat_x = self.work_depth.repeat_y = False
            self.work_depth.filter = (gl.LINEAR, gl.LINEAR)
            self.work_buffer = ctx.framebuffer(depth_attachment=self.work_depth)
            self.shop = np.array(
                [
                    [0.23, 0, -0.028, 0.23 * 2.46],
                    [0, 0.197, 0.035, 0.197 * 9.84],
                    [0, 0, -0.79, 0.91],
                    [0, 0, 0, 1],
                ]
            )
            self.paint["shop"].write(mat(self.shop))
            self.work_depth.use(7)
        else:
            self.shadow.use(7)
        self.sky = self.surface(4, "f2")
        self.normal = self.surface(4, "f1")
        self.scene = ctx.framebuffer(
            [self.sky, self.normal], depth_attachment=ctx.depth_renderbuffer(self.size)
        )
        self.multisample = (
            ctx.framebuffer(
                [
                    ctx.renderbuffer(self.size, 4, samples=samples, dtype="f2"),
                    ctx.renderbuffer(self.size, 4, samples=samples, dtype="f1"),
                ],
                ctx.depth_renderbuffer(self.size, samples=samples),
            )
            if samples
            else self.scene
        )
        self.plate = self.surface(4, "f2")
        self.mid = ctx.framebuffer([self.plate])
        self.out = ctx.framebuffer([self.surface(4, "f1")])
        self.shutter = ctx.framebuffer([self.surface(4, "f1")])
        self.pose = ctx.buffer(reserve=64 * len(data["names"]))
        self.pose.bind_to_storage_buffer(0)
        self.draws = []
        self.visor = None
        ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE
        objects = (
            clip.geometry
            if clip
            else (
                paddock(),
                data["vertices"],
                car_mesh(steering=False),
                steering_mesh(),
            )
        )
        for i, values in enumerate(objects):
            buf = ctx.buffer(np.ascontiguousarray(values, "f4"))
            ibo = None
            if i == 1:
                self.actor = buf
                ibo = ctx.buffer(data["indices"])
                fmt = "3f 3f 3f 4f 4f"
                names = ["pos", "normal", "dye", "joint", "weight"]
                zfmt = "3f 24x 4f 4f"
                znames = ["pos", "joint", "weight"]
            else:
                fmt = "3f 3f 3f 1f"
                names = ["pos", "normal", "dye", "shine"]
                zfmt = "3f 28x"
                znames = ["pos"]
            colour = ctx.vertex_array(self.paint, [(buf, fmt, *names)], ibo)
            if clip and values is clip.props.get("Visor"):
                self.visor = i, colour
            else:
                depth = ctx.vertex_array(self.z, [(buf, zfmt, *znames)], ibo)
                self.draws.append((i, (depth, colour)))
        self.atlas.use(0)
        self.noise.use(1)
        self.sun = unit(np.array(getattr(clip, "sun", (1.64, 0.92, 2.18))))
        self.paint["sun"] = self.sun
        right = unit(np.cross((0, 0, 1), self.sun))
        self.light = np.eye(4)
        self.light[:3, :3] = [
            right / 5.9,
            np.cross(self.sun, right) / 5.9,
            -self.sun / 18,
        ]
        self.light[:3, 3] = -self.light[:3, :3] @ (-0.98, 0.43, 0.31)
        self.z["vp"].write(mat(self.light))
        self.paint["light"].write(mat(self.light))
        self.paint["local"].write(mat(np.eye(4)))
        self.fx[0][0]["noiseMap"] = 1

    def surface(self, n, dtype):
        img = self.ctx.texture(self.size, n, dtype=dtype)
        img.repeat_x = img.repeat_y = False
        img.filter = (gl.LINEAR, gl.LINEAR)
        self.maps.append(img)
        return img

    def frame(self, t, cam=None, first_sample=False, second_sample=False):
        ctx = self.ctx
        rig = self.rig
        if self.clip:
            skin, rigid, expr = self.clip.sample(t, self.actor)
            self.paint["local"].write(mat(np.linalg.inv(rigid[2])))
            self.light[:3, 3] = -self.light[:3, :3] @ (
                rigid[2][:3, 3] + (-0.98, 0.43, 0.31)
            )
            self.z["vp"].write(mat(self.light))
            self.paint["light"].write(mat(self.light))
        else:
            skin, rigid, expr = (
                pose(rig, t),
                [np.eye(4)] * 3 + [wheel_pose(t)],
                expression(t),
            )
        self.pose.write(np.ascontiguousarray(skin.transpose(0, 2, 1)))
        first = int(rig["first"])
        delta = rig["morph"]
        face = rig["vertices"][first : first + delta.shape[1]].copy()
        face[:, :3] += np.einsum("i,ijk->jk", expr.astype("f4"), delta)
        self.actor.write(face, offset=first * 17 * 4)
        if cam is None:
            cam = self.clip.camera(t) if self.clip else camera(t)
        vp, v, dx, dy, dist = lens(cam)
        self.paint["eye"] = cam[:3]
        self.paint["vp"].write(mat(vp))
        ctx.enable_only(gl.DEPTH_TEST)
        if self.afternoon and (t >= 4.65 or t == 0):
            self.work_buffer.use()
            self.work_buffer.clear()
            self.z["vp"].write(mat(self.shop))
            for i, vaos in self.draws:
                if rigid[i] is not None:
                    self.z["mesh"] = i
                    self.z["rigid"].write(mat(rigid[i]))
                    vaos[0].render()
            self.z["vp"].write(mat(self.light))
        for k, (target, program) in enumerate(
            ((self.light_buffer, self.z), (self.multisample, self.paint))
        ):
            target.use()
            target.clear()
            if k:
                self.shadow.use(2)
            for i, vaos in self.draws:
                if rigid[i] is None:
                    continue
                program["mesh"] = i
                program["rigid"].write(mat(rigid[i]))
                vaos[k].render()
        if self.visor is not None:
            i, glass = self.visor
            if rigid[i] is not None:
                # Blend only reflected light. Keep the face's distance and
                # normals for ambient occlusion and the lens focus pass.
                self.paint["mesh"] = -1
                self.paint["rigid"].write(mat(rigid[i]))
                ctx.enable(gl.BLEND)
                self.multisample.depth_mask = False
                glass.render()
                self.multisample.depth_mask = True
        if self.multisample != self.scene:
            ctx.copy_framebuffer(self.scene, self.multisample)
        ctx.enable_only(gl.NOTHING)
        self.mid.use()
        self.sky.use(3)
        self.normal.use(4)
        a, quad = self.fx[0]
        a["ray"] = v
        a["dx"] = dx
        a["dy"] = dy
        a["focal"] = self.size[0] * dist / cam[-1]
        a["eye"] = cam[:3]
        a["clock"] = t
        quad.render(vertices=3)
        target = self.shutter if first_sample else self.out
        target.use()
        self.plate.build_mipmaps(0, 6)
        self.plate.use(5)
        b, quad = self.fx[1]
        b["focus"] = dist
        b["aperture"] = 0.014 if t < 1.91 or t >= 9.55 else 0.0063
        if self.clip and t >= 16.85:
            b["aperture"] = 0.002 if t < 18.04 else 0.0048
        if hasattr(self.clip, "aperture"):
            b["aperture"] = self.clip.aperture(t)
        b["second"] = second_sample
        b["previous"] = 6
        if second_sample:
            self.shutter.color_attachments[0].use(6)
        else:
            self.plate.use(6)
        quad.render(vertices=3)
        if first_sample:
            return None
        return self.out.read(components=3)


def _preview_command(size, fps, out):
    return [
        get_ffmpeg_exe(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{size[0]}x{size[1]}",
        "-r",
        str(fps),
        "-i",
        "pipe:0",
        "-vf",
        "vflip,scale=out_color_matrix=bt709,format=yuv420p",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_primaries",
        "bt709",
        "-movflags",
        "+faststart",
        "-c:v",
        "libx264",
        "-threads",
        "8",
        "-preset",
        "fast",
        "-crf",
        "16",
        str(out),
    ]


def encode(renderer, fps, out, first=0, end=DURATION, cuts=(1.91, 4.65, 7.32, 9.55), *, audio=None):
    size = renderer.size
    start = time.monotonic()
    if recording.uses_preset(size):
        fps = recording.FPS
        out = out.with_suffix(".mkv")
        frames = round(fps * end) - round(fps * first)
        cmd = recording.raw_command(size, out, frames, flip=True, audio=audio)
    else:
        cmd = _preview_command(size, fps, out)
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as enc:
        for i in range(round(fps * first), round(fps * end)):
            # Integrate two subframes of real movement, keeping cuts sharp.
            t = i / fps
            later = t + 0.20 / fps
            if any(t < cut <= later for cut in cuts):
                later = t
            renderer.frame(t, first_sample=True)
            enc.stdin.write(renderer.frame(later, second_sample=True))
            if not i % 30:
                print(i, round(time.monotonic() - start, 2), flush=True)
    if enc.returncode:
        raise RuntimeError(enc.returncode)
    print(out, flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--take", action="store_true")
    p.add_argument("--movie", action="store_true")
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--fps", type=int, default=60)
    p.add_argument("--samples", type=int, default=4)
    p.add_argument("--out", type=Path, default=OUTPUT / (STEM + ".mp4"))
    p.add_argument("--audio", type=Path, help="Use a prepared audio mix for a 1440p+ movie")
    p.add_argument("--stills", nargs="+", type=float)
    args = p.parse_args()
    high_resolution = recording.uses_preset((args.width, args.width * 9 // 16))
    if args.audio and not (args.movie and high_resolution):
        p.error("--audio requires a 1440p+ movie")
    if args.movie and high_resolution:
        args.fps = recording.FPS
    data = read_rig()
    if args.take:
        export(data, args.fps)
    if args.movie or args.stills:
        studio = Studio(data, args.width, args.samples)
        if args.stills:
            for t in args.stills:
                frame = pg.image.frombytes(studio.frame(t), studio.size, "RGB", True)
                pg.image.save(frame, BUILD / f"shot{t:05.2f}.png")
        if args.movie:
            args.out.parent.mkdir(exist_ok=True, parents=True)
            encode(studio, args.fps, args.out, audio=args.audio)


if __name__ == "__main__":
    main()
