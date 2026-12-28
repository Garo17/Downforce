"""Live onboard view into the DF-89 pedal box, on the dashboard render target."""

import numpy as np

from .car_mesh import _unit
from .cockpit_legs import ANKLE, boot_mesh, foot_poses, leg_mesh, leg_pose
from .pedal_box import footwell_mesh, pedal_mesh, pushrod_mesh, pushrod_pose
from .renderer3d import _uniform


def projection(width, height):
    eye = np.array((0.540, -0.084, 0.605))
    forward = _unit(np.array((0.978, 0, 0.257)) - eye)
    right = _unit((-forward[1], forward[0], 0))
    down = np.cross(right, forward)
    view = np.eye(4)
    view[:3, :3] = (right, down, forward)
    view[:3, 3] = -view[:3, :3] @ eye
    lens = min(width * 1.00, height * 1.64)
    camera = np.array([
        (2 * lens / width, 0, 0, 0), (0, 2 * lens / height, 0, 0),
        (0, 0, 1, -0.04), (0, 0, 1, 0),
    ])
    return camera @ view, eye


class PedalCamera:
    def __init__(self, gpu, program):
        self.gpu, self.program = gpu, program

        def upload(vertices):
            buf = gpu._keep(gpu.ctx.buffer(vertices))
            layout = (buf, "3f 3f 3f 1f", "position", "normal", "colour", "polish")
            return gpu._keep(gpu.ctx.vertex_array(program, [layout]))

        self.leg = upload(leg_mesh(True)), upload(leg_mesh(False)), upload(boot_mesh())
        self.tubs = tuple(upload(footwell_mesh(paddles)) for paddles in (False, True))
        self.pushrod = upload(pushrod_mesh())
        gas = upload(pedal_mesh(2))
        self.pedals = (
            (upload(pedal_mesh(0)), upload(pedal_mesh(1)), gas),
            (None, upload(pedal_mesh(1, wide=True)), gas),
        )

    def draw(self, view):
        ctx, program = self.gpu.ctx, self.program
        target = ctx.fbo
        w, h = target.size
        if view.pedal_camera == 1:
            width = round(0.24 * w)
            height = round(0.6 * width)
            x, y = round(0.014 * w), round(0.905 * h) - height
            rim = max(2, round(w * 0.0025))
            target.clear(0.045, 0.062, 0.082, 1, viewport=(x-rim, y-rim, width+2*rim, height+2*rim))
        else:
            x, y, width, height = 0, 0, w, h
            target.clear(0.04, 0.055, 0.07, 1)
        camera, eye = projection(width, height)
        pedals, boots = foot_poses(view.paddles, view.pedals, view.brake_reach)
        program["footwell"].value = True
        program["camera"].write(_uniform(camera))
        program["eye"].value = tuple(eye)
        program["sun"].value = (-0.34, -0.48, 0.82)
        program["leftFoot"].value = tuple((boots[0] @ ANKLE)[:3])
        program["rightFoot"].value = tuple((boots[1] @ ANKLE)[:3])
        previous = ctx.viewport
        ctx.viewport = x, y, width, height
        try:
            program["model"].write(self.gpu.identity)
            self.tubs[view.paddles].render()
            for mesh, model in zip(self.pedals[view.paddles], pedals, strict=True):
                if mesh is not None:
                    program["model"].write(_uniform(model))
                    mesh.render()
                    program["model"].write(_uniform(pushrod_pose(model)))
                    self.pushrod.render()
            for side, boot in zip((-1, 1), boots, strict=True):
                thigh, shin = leg_pose(side, boot)
                for mesh, model in zip(self.leg, (thigh, shin, boot), strict=True):
                    program["model"].write(_uniform(model))
                    mesh.render()
        finally:
            ctx.viewport = previous
