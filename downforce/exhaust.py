"""Depth-tested heat refraction in the wake of cars ahead of the driver."""

import numpy as np

from .scene3d import transforms


def sources(view, poses, conditions):
    """One chassis frame per running rival. The GPU emits both banks together."""
    if view.mode not in (1, 3) or getattr(view, "rear", False) or len(poses) < 2:
        return []
    x, y = view.origin
    rain = conditions.rain if conditions else 0.0
    result = []
    for car in poses:
        if car.vacant or car.exhaust <= 0 or car.speed <= 1:
            continue
        dx, dy = car.x - x, car.y - y
        ahead = -dx * view.eye[0] - dy * view.eye[1]
        if ahead <= 1 or dx * dx + dy * dy >= 65**2:
            continue
        distance = (dx * dx + dy * dy) ** 0.5
        # Fade out while drawing alongside and as the jets become subpixel.
        strength = min(1.0, (ahead - 1) / 3, (65 - distance) / 35, (car.speed - 1) / 5)
        strength *= car.exhaust * min(1.0, max(0.25, 0.82 + 0.35 * car.long_g)) * (1 - 0.8 * rain)
        body = next(transforms(car))
        # DF-89 tailpipes and the midpoint of each DF-01 pair (274 and 368 mm).
        tail, width, height = (-1.60, 0.256, 0.251) if car.vintage else (-1.70, 0.321, 0.330)
        body[:3, 3] = body[:3] @ (tail, 0, height, 1)
        # Follow a short arc back along the path the car has just taken.
        body[:3, 2] = body[:3, 1] * (car.yaw_rate / (2 * max(7.0, car.speed)))
        body[3] = width, car.speed, strength, car.number
        result.append(body)
    return result


_VERTEX = """
#version 330
uniform mat4 camera, sources[26];
uniform vec3 eye;
uniform vec2 focus;
uniform float seconds;
out vec2 local;
flat out float seed, strength;
void main() {
    mat4 car = sources[gl_InstanceID / 24];
    float bank = (gl_InstanceID % 24 < 12) ? -1. : 1.;
    float t = float(gl_InstanceID % 12) / 12.;
    float fast = smoothstep(0.,75.,car[1].w);
    seed = car[3].w * 3.71 + bank * 1.23;
    float d = .06 + t * mix(1.45,3.35,fast);
    float curl = sin(seed + 13.*t - seconds*16.);
    float lateral = bank*car[0].w + t*(.06*curl + bank*.045);
    vec3 centre = car[3].xyz - d*car[0].xyz + lateral*car[1].xyz + d*d*car[2].xyz;
    centre.z += t*(.12 + mix(.39,.14,fast)*t + .046*curl);
    float radius = .115 + t*(.29-.055*fast);
    vec3 right = normalize(cross(eye,vec3(0,0,1)));
    vec3 up = cross(right,eye);
    local = vec2(gl_VertexID & 1,gl_VertexID >> 1)*2.-1.;
    vec3 world = centre + radius*(local.x*right + local.y*up);
    gl_Position = camera * vec4(world,1.);
    strength = car[2].w * (1.-smoothstep(.22,1.,t));
    // Disperse the jet at the following nose, before a close draft can
    // project a hot slice across the driver's own wheels and bodywork.
    strength *= smoothstep(2.25,3.15,length(centre.xy-focus));
}
"""

_FRAGMENT = """
#version 330
uniform sampler2D scene, depth_map, turbulence;
uniform float seconds;
in vec2 local;
flat in float seed, strength;
out vec4 pixel;
void main() {
    float fade = strength * (1.-smoothstep(.1,1.,dot(local,local)));
    if (fade < .01) discard;
    vec2 size = vec2(textureSize(scene,0));
    vec2 uv = gl_FragCoord.xy / size;
    // Coherent rising eddies across overlapping slices, with a different
    // phase for each outlet. The framebuffer's positive Y points down.
    vec2 p = gl_FragCoord.xy / size.y * vec2(.30,.53) + seed;
    float a = texture(turbulence,p + seconds*vec2(.012,.049)).r - .5;
    float b = texture(turbulence,p*1.67 + seconds*vec2(-.024,.074)).r - .5;
    vec2 wave = vec2(.55*(a-b),a+.62*b);
    vec2 bent = uv + wave*vec2(size.y/size.x,1.)*.0034*fade;
    // Hardware depth rejects covered slices. Also reject a displaced tap
    // that would pull the following car's nose or tyre into the hot air.
    if (texture(depth_map,bent).r < gl_FragCoord.z) discard;
    pixel = vec4(texture(scene,bent).rgb,fade);
}
"""


class Exhaust:
    def __init__(self, gpu):
        self.ctx, self.gl = gpu.ctx, gpu.gl
        self.program = gpu._keep(self.ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT))
        self.program["depth_map"].value = 1
        self.program["turbulence"].value = 8
        self.vao = gpu._keep(self.ctx.vertex_array(self.program, []))
        self.frames = np.zeros((self.program["sources"].array_length, 4, 4), dtype="f4")

    def draw(self, view, sources, elapsed):
        self.frames[:len(sources)] = sources
        self.program["sources"].write(self.frames.transpose(0, 2, 1).tobytes())
        self.program["camera"].write(np.ascontiguousarray(view.matrix.T, dtype="f4"))
        self.program["eye"].value = view.eye
        self.program["focus"].value = view.origin
        self.program["seconds"].value = elapsed
        self.ctx.enable(self.gl.BLEND | self.gl.DEPTH_TEST)
        self.ctx.fbo.depth_mask = False
        try:
            self.vao.render(mode=self.gl.TRIANGLE_STRIP, vertices=4, instances=24 * len(sources))
        finally:
            self.ctx.fbo.depth_mask = True
            self.ctx.disable(self.gl.BLEND)
