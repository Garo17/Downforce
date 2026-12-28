"""Deform each character once, sharing the resulting mesh between passes."""

import numpy as np

from .grid_walk import asset

_SKIN = """
uniform mat4x3 bones[32];
in vec3 vertex, direction;
#ifdef MORPHS
uniform float closure;
// Expression, gaze, hair and seven garment regions (tools/grid_cloth.py).
uniform vec3 acting[10];
uniform vec3 follow[5];
uniform vec3 halfway;
in vec4 strand;
in vec3 lidPosition, lidNormal;
in vec3 delta0, change0, delta1, change1, delta2, change2;
in uint region;
#endif
in vec4 material, weights;
in uvec4 joints;
out vec3 position, normal;
out vec4 finish;

void main() {
    mat4x3 skin = weights.x * bones[joints.x] + weights.y * bones[joints.y]
                + weights.z * bones[joints.z] + weights.w * bones[joints.w];
    vec3 p = vertex, n = direction;
#ifdef MORPHS
    // Each region carries three local morph targets.
    // Apply them in bind space so each deformation follows the skeleton.
    vec3 w = acting[region];
    if (region == 2u) {
        int i = clamp(int(strand.w), 0, 3);
        w = mix(follow[i], follow[i+1], strand.w - float(i));
    }
    p += closure * lidPosition + mat3(delta0, delta1, delta2) * w;
    n += closure * lidNormal + mat3(change0, change1, change2) * w;
#endif
    position = skin * vec4(p, 1.);
    normal = normalize(mat3(skin) * n);
    finish = material;
#ifdef MORPHS
    if (region == 2u) {
        // Two offset reflection bands follow the fibre rather than the
        // normal of the whole lock. Project into its bent tangent plane.
        vec3 t = mat3(skin) * strand.xyz;
        t -= normal * dot(normal, t);
        t *= inversesqrt(max(.0001, dot(t,t)));
        float facing = max(0., dot(normal, halfway));
        float h = dot(t, halfway);
        float high = h - .078 * facing, low = h + .16 * facing;
        finish.rgb += facing * (vec3(.125,.119,.115) * exp(-60.*high*high)
                              + material.rgb * .22 * exp(-18.*low*low));
    }
#endif
}
"""


def _frames(length, seconds):
    # Interpolate at the render clock, independently of the 120 Hz simulation.
    f = min(length - 1, max(0.0, seconds * 24))
    a = int(f)
    return a, min(length - 1, a + 1), f - a


def _mix(values, a, b, t):
    return values[a] + t * (values[b] - values[a])


def sample(skin, lids, seconds, acting=None):
    frame = _frames(len(skin), seconds)
    pose = _mix(skin, *frame), float(_mix(lids, *frame))
    if acting is None:
        return pose
    return *pose, _mix(acting, *frame)


def _program(gpu, *, morphs=False):
    header = "#version 330\n" + ("#define MORPHS\n" if morphs else "")
    return gpu._keep(
        gpu.ctx.program(
            vertex_shader=header + _SKIN, varyings=["position", "normal", "finish"]
        )
    )


class _Actor:
    def __init__(self, gpu, program, data, vertices):
        self.count = len(vertices)
        mesh = gpu._mesh(
            vertices, data["indices"].astype("i4", copy=False), dynamic=True
        )
        self.mesh = mesh[:2]
        self.output = mesh[2]
        inputs = [
            (
                gpu._keep(gpu.ctx.buffer(vertices)),
                "3f 3f 4f",
                "vertex",
                "direction",
                "material",
            ),
            (gpu._keep(gpu.ctx.buffer(data["weights"])), "4f", "weights"),
            (gpu._keep(gpu.ctx.buffer(data["joints"])), "4u1", "joints"),
        ]
        if "acting" in data:
            self.skin = data["skin"]
            self.lids = data["lids"]
            self.acting = np.concatenate((data["acting"], data["cloth"]), axis=1)
            self.follow = data["follow"]
            inputs += [
                (gpu._keep(gpu.ctx.buffer(data["strand"])), "4f2", "strand"),
                (
                    gpu._keep(gpu.ctx.buffer(data["blink"])),
                    "3f 3f",
                    "lidPosition",
                    "lidNormal",
                ),
                (gpu._keep(gpu.ctx.buffer(data["group"])), "1u1", "region"),
                (
                    gpu._keep(gpu.ctx.buffer(data["morph"])),
                    "3f2 3f2 3f2 3f2 3f2 3f2",
                    "delta0",
                    "change0",
                    "delta1",
                    "change1",
                    "delta2",
                    "change2",
                ),
            ]
        self.vao = gpu._keep(gpu.ctx.vertex_array(program, inputs))

    def deform(self, gpu):
        self.vao.transform(self.output, mode=gpu.gl.POINTS, vertices=self.count)
        return self.mesh


class Sigma:
    """Pose the seated driver from the rack and the same clock as the car."""

    def __init__(self, gpu, model, vertices):
        from .sigma import DriverRig

        self.gpu = gpu
        self.program = _program(gpu)
        self.actor = _Actor(gpu, self.program, model, vertices)
        # Both head variants share the skinned buffer. Rotate the loose
        # hair after wind deformation, leaving the suit and arms in car space.
        indices = model["indices"].astype("i4")
        self.body = gpu._mesh_views(self.actor.output, indices[int(model["body_start"]) :])
        self.head = gpu._mesh_views(self.actor.output, indices[: int(model["body_start"])])
        self.face = gpu._mesh_views(self.actor.output, indices[: int(model["face_end"])])
        self.rig = DriverRig(model)
        self.bones = np.zeros((32, 4, 3), "f4")

    def pose(
        self, angle, speed, elapsed, helmet, *, shift_reach=0.0, shift_throw=0.0, tearoff=0.0,
        tearoff_grip=None, gesture=None,
    ):
        matrices = self.rig.pose(
            angle, 0 if helmet else speed, elapsed,
            shift_reach=shift_reach, shift_throw=shift_throw,
            tearoff=tearoff if helmet else 0.0, tearoff_grip=tearoff_grip, gesture=gesture,
        )
        self.bones[: len(matrices)] = matrices[:, :3].transpose(0, 2, 1)
        self.program["bones"].write(self.bones)
        self.gpu.car_fb.use()
        self.actor.deform(self.gpu)
        return self.body


class GridCast:
    def __init__(self, gpu):
        self.gpu = gpu
        self.program = _program(gpu, morphs=True)
        self.actors = {}
        self.bones = np.zeros((32, 4, 3), "f4")

    def pose(self, actors, eye, sun):
        # Transform feedback writes the existing 10-float circuit vertex layout.
        # A complete framebuffer must be bound even with rasterisation off.
        self.gpu.car_fb.use()
        halfway = np.asarray(eye) + np.asarray(sun) / np.linalg.norm(sun)
        halfway /= max(1e-6, np.linalg.norm(halfway))
        for name, (seconds, model) in actors.items():
            if name not in self.actors:
                with np.load(asset(name)) as data:
                    self.actors[name] = _Actor(
                        self.gpu, self.program, data, data["vertices"]
                    )
            actor = self.actors[name]
            matrices, blink, acting = sample(
                actor.skin, actor.lids, seconds, actor.acting
            )
            self.bones[: len(matrices)] = matrices
            self.program["bones"].write(self.bones)
            self.program["closure"].value = blink
            self.program["acting"].write(acting)
            self.program["follow"].write(_mix(actor.follow, *_frames(len(actor.follow), seconds)))
            self.program["halfway"].value = tuple(model[:3, :3].T @ halfway)
            yield actor.deform(self.gpu), model
