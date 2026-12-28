"""Export the four DF-89 pit crew studies and photograph the actual game meshes."""

import os
import sys
from math import cos, sin, sqrt
from pathlib import Path

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame as pg

from downforce import crew_mesh
from downforce.car_mesh import _Mesh
from downforce.draw import INK, RED, rule, text
from downforce.pit3d import _place
from tools.crew_glb import write_glb

OUTPUT = ROOT / "output/Adelaide 1995/1989"


def lineup():
    studies = (
        ("Lollipop", "STOP paddle", -2.04, 0, -0.12),
        ("Wheel gun", "Air wrench and hose", -1.27, 0.06, -1.15),
        ("Tyre carrier", "Rear slick", 0.38, 0, 0.75),
        ("Front jack", "Trolley jack", 2.20, 0.15, 2.34),
    )
    groups = {}
    for role, (caption, tool, x, y, angle) in zip(crew_mesh.ROLES, studies, strict=True):
        body, head = crew_mesh.worker(role)
        parts = {
            "Body": body,
            "Head and headset": head,
            tool: crew_mesh.equipment(role, front=role == "gun"),
        }
        groups[caption] = (_place(x, y, 0, angle), parts)
    return groups


# Each sample projects the geometry towards the floor from one point on a
# large studio softbox. Depth is linear in height, regardless of direction.
_PROJECTION = """
#version 330
uniform vec2 slope;
vec3 project(vec3 p) {
    return vec3((p.xy - slope*p.z)/vec2(3.35, 2.2), .9 - .8*p.z);
}
"""

_CAMERA = """
#version 330
in vec3 position, normal, colour;
in float gloss;
uniform vec4 framing;
out vec3 n, paint, world;
out float shine;
void main() {
    world = position;
    n = normal;
    paint = colour;
    shine = gloss;
    float c = cos(framing.w), s = sin(framing.w);
    gl_Position = vec4(world.x/framing.x, (s*world.y - c*world.z + framing.z)/framing.y,
                       -(c*world.y + s*world.z)/12., 1.);
}
"""

_STUDIO = (
    _PROJECTION
    + """
uniform sampler2D heights;
uniform float weight;
in vec3 n, paint, world;
in float shine;
out vec4 pixel;

void main() {
    vec3 N = normalize(n);
    vec3 p = project(world + .002*N)*.5 + .5;
    float gap = (p.z - texture(heights, p.xy).r)*2.5;
    float shade = smoothstep(.001,.007,gap);
    vec3 value;
    if (world.z < -.0005) {
        vec2 xy = world.xy / vec2(5.83,14.67);
        vec3 paper = vec3(.987,.971,.931) - vec3(.060,.067,.077)*dot(xy,xy);
        value = paper * (1. - vec3(.65,.61,.56)*shade/(1. + 3.8*gap*gap));
    } else {
        vec3 view = normalize(vec3(0.,1.,.2));
        vec3 key = normalize(vec3(-.8,1.,1.16));
        vec3 fill = normalize(vec3(1.,.68,.24));
        vec3 rim = normalize(vec3(.72,-1.,.85));
        vec3 light = vec3(.62,.64,.70) + .10*N.z;
        light += vec3(.49,.46,.42)*max(0.,dot(N,key));
        light += vec3(.19,.22,.27)*max(0.,dot(N,fill));
        float edge = pow(1. - clamp(dot(N,view),0.,1.), 3.);
        float spec = pow(max(0.,dot(N,normalize(key + view))), 12.+28.*shine);
        value = paint*light + (.035 + .38*shine)*spec;
        value += vec3(.70,.86,1.)*(.15 + .24*edge)*max(0.,dot(N,rim));
        value *= 1. - .32*shade;
        // Compress the brightest planes of pale fabric and aluminium.
        value = min(value,.78) + .22*(1. - exp(-max(value-.78,0.)/.22));
    }
    pixel = vec4(value*weight, 1.);
}
"""
)


def _studio(ctx, groups, size, *, width=5.83, centre=0.928, tilt=0.20, samples=192):
    import moderngl as gl

    floor = _Mesh()
    floor.face(0, [(x, y, -0.001) for x, y in ((-6, -14), (6, -14), (6, 14), (-6, 14))])
    rows = [floor.finish()]
    for model, parts in groups.values():
        for part in parts.values():
            data = part.copy()
            data[:, :3] = data[:, :3] @ model[:3, :3].T + model[:3, 3]
            data[:, 3:6] = data[:, 3:6] @ model[:3, :3].T
            rows.append(data)
    vertices = ctx.buffer(np.concatenate(rows))
    depth = ctx.program(
        vertex_shader=_PROJECTION
        + "in vec3 position; void main(){ gl_Position = vec4(project(position),1.); }",
        fragment_shader="#version 330\nvoid main(){}",
    )
    caster = ctx.vertex_array(depth, [(vertices, "3f 28x", "position")])
    heights = ctx.depth_texture((3072, 2048))
    heights.compare_func = ""
    heights.repeat_x = heights.repeat_y = False
    shadow = ctx.framebuffer(depth_attachment=heights)
    light = ctx.program(vertex_shader=_CAMERA, fragment_shader=_STUDIO)
    light["framing"].value = width / 2, width / 2 * size[1] / size[0], centre, tilt
    scene = ctx.vertex_array(
        light, [(vertices, "3f 3f 3f f", "position", "normal", "colour", "gloss")]
    )
    target = ctx.simple_framebuffer(size, dtype="f4")
    target.use()
    target.clear()
    heights.use()
    ctx.enable_only(gl.DEPTH_TEST)
    scene.render()  # Seed depth before accumulating the visible surfaces.
    light["weight"].value = 1 / samples
    ctx.blend_func = gl.ONE, gl.ONE
    for i in range(samples):
        r = sqrt((i + 0.5) / samples)
        a = i * 2.39996323  # Golden angle for even coverage of a circular light.
        slope = (-0.21 + r * cos(a), 0.27 + r * sin(a))
        depth["slope"].value = light["slope"].value = slope
        shadow.use()
        shadow.clear()
        ctx.depth_func = "<"
        caster.render(first=len(rows[0]))
        target.use()
        ctx.enable(gl.BLEND)
        ctx.depth_func = "=="
        scene.render()
    return pg.image.frombytes(target.read(components=3), size, "RGB")


def photograph(groups):
    import moderngl as gl

    settings = (
        {"backend": "egl"} if sys.platform.startswith("linux") and not os.getenv("DISPLAY") else {}
    )
    ctx = gl.create_standalone_context(require=330, **settings)
    try:
        image = _studio(ctx, groups, (6720, 3360))
        plate = pg.transform.smoothscale(image, (2240, 1120))
    finally:
        ctx.release()
    pg.font.init()
    text(plate, "DOWNFORCE", 62, 72, 58, "title", INK)
    text(plate, "WREN    /    DF-89    PIT CREW    1989", 2178, 72, 34, "code", RED, "right")
    for y in (126, 996):
        rule(plate, 60, y, 2180, y, INK, 2)
    for x, name in zip((307, 768, 1165, 1824), groups, strict=True):
        text(plate, name.upper(), x, 1052, 29, "code", RED, "center", spacing=2)
    return plate


if __name__ == "__main__":
    OUTPUT.mkdir(exist_ok=True, parents=True)
    groups = lineup()
    write_glb(OUTPUT / "Wren DF-89 pit crew.glb", groups)
    pg.image.save(photograph(groups), OUTPUT / "Wren DF-89 pit crew 3D.png")
