"""Animated, non-colliding Mario Raceway landmarks, driven by simulation time."""

from math import cos, sin, tau

import numpy as np

from .goldstone import _Mesh, _Site
from .raceway_map import ITEM_ROWS, SIGN
from .raceway_scenery import BLUE, INK, RED, WHITE
from .track import PX_PER_M


def _billboard(unit):
    """A balanced double-sided sign with a violet case and a sunburst of arrows."""
    mesh = _Mesh()
    for side in (1, -1):
        site = _Site(mesh, (0, 0), (0, side))
        p = site.p
        if side == 1:
            site.box(0, 0, -31, 150, 10, 62, 0x6130D5)
            mesh.quad(p(75, -5, -31), p(-75, -5, -31), p(-75, 5, -31), p(75, 5, -31), INK)
        site.box(0, 5, -28.5, 145, 1, 57, INK)
        site.box(0, 5.6, -26, 140, 1, 52, 0xFFEA19)
        for x in (40, 54):
            for s in (-1, 1):
                mesh.quad(
                    p(x, 6.3, 18 * s),
                    p(x + 9, 6.3, 18 * s),
                    p(x + 13, 6.3, 0),
                    p(x + 4, 6.3, 0),
                    RED,
                )
        # The roundel picks up the cap on the main grandstand.
        for r, y, col in [(22, 6.4, RED), (17, 6.9, WHITE)]:
            for j in range(28):
                a, b = tau * j / 28, tau * (j + 1) / 28
                mesh.quad(
                    p(-45, y, 0),
                    p(-45 + r * sin(a), y, r * cos(a)),
                    p(-45 + r * sin(b), y, r * cos(b)),
                    p(-45, y, 0),
                    col,
                )
        site.lettering("M", (-45, 7.5, 0), 4.3, (0, -3.05), RED)
        for dx, y, z, colour in [(1.9, 6.7, -2, WHITE), (0, 7.3, 0, INK), (-1.2, 8.0, 1.5, BLUE)]:
            site.lettering("GO", (2 + dx, y, z), 3.9, (0, -4.65), colour)
            site.box(30 + dx, y, z - 5, 6, 0.42, 21, colour)
            site.box(30 + dx, y, z - 16, 6, 0.42, 6, colour)
    vertices = mesh.vertices()
    vertices[:, :3] *= unit
    return vertices


def _cube():
    """UV axes are outward-facing on all six sides, including top and bottom."""
    data = []
    axes = np.eye(3)
    for i in range(3):
        for s in (-1, 1):
            n = axes[i] * s
            u = axes[(i + 1) % 3]
            v = np.cross(n, u)
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1)):
                data.append([*(n + a * u + b * v), a, b])
    return np.array(data, dtype="f4")


_COUNT = sum(map(len, ITEM_ROWS))
_BOX_VERTEX = """#version 330
in vec3 pos;
in vec2 uv;
uniform vec4 centres[COUNT];
uniform float time;
uniform float unit;
uniform mat4 camera;
out vec2 st;
out vec3 colour;
out float alpha;
mat2 spin(float t){return mat2(cos(t),sin(t),-sin(t),cos(t));}
void main(){
    int i=gl_InstanceID;
    vec4 c=centres[i];
    float t=time*1.9+float(i)*0.73;
    vec3 p=pos;
    p.yz=spin(0.55)*p.yz;
    p.xz=spin(0.47)*p.xz;
    p.xy=spin(t)*p.xy;
    vec3 world=c.xyz+unit*(3.65*p+vec3(0.,0.,9.+0.9*sin(1.8*t)));
    gl_Position=camera*vec4(world,1.);
    st=uv;
    colour=0.58+0.42*cos(2.2*p.z+vec3(0.,2.09,4.19)+t);
    alpha=c.w;
}
""".replace("COUNT", str(_COUNT))

_BOX_FRAGMENT = """#version 330
in vec2 st;
in float alpha;
in vec3 colour;
out vec4 frag;
float rect(vec2 p, vec2 halfSize) {
    vec2 d=abs(p)-halfSize;
    return max(d.x,d.y);
}
void main(){
    if(!gl_FrontFacing || alpha<0.01) discard;
    vec2 p=st;
    float edge=smoothstep(0.82,0.97,max(abs(p.x),abs(p.y)));
    float outer=length(p-vec2(0.,0.25));
    float mark=max(abs(outer-0.285)-0.096, min(-p.x,0.24-p.y));
    mark=min(mark,rect(p-vec2(0.,-0.077),vec2(0.10,0.17)));
    mark=min(mark,rect(p-vec2(0.,-0.48),vec2(0.11)));
    float aa=clamp(fwidth(mark)*0.65,0.02,0.27);
    float outline=1.-smoothstep(.073-aa,.073+aa,mark);
    float ink=1.-smoothstep(-aa,aa,mark);
    vec3 rgb=mix(colour,vec3(1.),edge);
    rgb=mix(rgb,vec3(0.12,0.06,0.32),outline);
    rgb=mix(rgb,vec3(1.),ink);
    frag=vec4(rgb,alpha*max(0.43+0.51*edge,outline));
}
"""


def _visibility(centres, cars):
    """Fade locally, before a box can obscure a driver or overlap a car."""
    if not len(cars):
        return np.ones(len(centres))
    delta = centres[:, None, :2] - cars[None, :, :2]
    distance = np.sqrt((delta**2).sum(axis=2).min(axis=1))
    return np.clip((distance - 4.5) / 5.5, 0, 1)


class RacewayProps:
    def __init__(self, gpu, plan):
        self.unit = plan.scale / PX_PER_M
        self.board = gpu._mesh(_billboard(self.unit))
        x, y = plan.world(*SIGN)
        self.pivot = (x, y, gpu.terrain.sample(x, y) + 65 * self.unit)
        self.centres = np.ones((_COUNT, 4), dtype="f4")
        self.centres[:, :2] = [plan.world(*pt) for row in ITEM_ROWS for pt in row]
        self.centres[:, 2] = gpu.terrain.sample(*self.centres[:, :2].T)
        self.program = gpu._keep(
            gpu.ctx.program(vertex_shader=_BOX_VERTEX, fragment_shader=_BOX_FRAGMENT)
        )
        self.program["unit"].value = self.unit
        buf = gpu._keep(gpu.ctx.buffer(_cube()))
        self.boxes = gpu._keep(gpu.ctx.vertex_array(self.program, [(buf, "3f 2f", "pos", "uv")]))

    def rotation(self, elapsed):
        a = elapsed * tau / 6.0 - 0.12
        c, s = cos(a), sin(a)
        x, y, z = self.pivot
        return np.array([[c, -s, 0, x], [s, c, 0, y], [0, 0, 1, z], [0, 0, 0, 1]], dtype="f4")

    def draw(self, gpu, matrix, cars, elapsed):
        self.centres[:, 3] = _visibility(self.centres, cars)
        self.program["centres"].write(self.centres)
        self.program["time"].value = elapsed
        self.program["camera"].write(matrix)
        gpu.ctx.enable(gpu.gl.BLEND)
        self.boxes.render(instances=_COUNT)
        gpu.ctx.disable(gpu.gl.BLEND)
