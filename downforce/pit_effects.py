"""Depth-tested tyre haze and refractive exhaust trails for the DF-89 launch."""

import numpy as np

from .car_mesh import _Mesh
from .crew_motion import Part
from .pit_approach import SPIN_TIME, distance
from .scene3d import transforms
from .strategy import EXIT
from .vehicle import Car


def _quad():
    mesh = _Mesh()
    mesh.face(0xFFFFFF, [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)])
    return mesh.finish()


_BILLBOARD = _quad()
_SPIN_DISTANCE = distance(SPIN_TIME)
_HAZE_TIME = 0.77


def effects(car, seconds):
    """Emit at the pipes and the two contact patches. No previous frame required."""
    if not 0 < seconds < EXIT:
        return
    body = next(transforms(car))
    for side in (-1, 1):
        m = body.copy()
        m[:3, 3] = body[:3] @ (-1.60, side * 0.256, 0.251, 1)
        # As for the loaded wheels, the shader uses the otherwise constant
        # bottom row for per-instance data, not homogeneous coordinates.
        m[3] = seconds, side, car.speed, EXIT
        yield Part(f"Exhaust {side}", ("heat",), _BILLBOARD, m)
    if seconds < SPIN_TIME + _HAZE_TIME:
        for side in (-1, 1):
            m = np.eye(4, dtype="f4")
            m[:3, 3] = -Car.REAR, side * Car.HALF_TRACK, 0.03
            # Each wisp is left where the tyre slipped. Sampling the car's
            # current travel would move it again after the tyre bites.
            m[3] = seconds, side, _SPIN_DISTANCE, SPIN_TIME
            yield Part(f"Tyre smoke {side}", ("smoke",), _BILLBOARD, m)


_VERTEX = """
#version 330
uniform mat4 camera, model;
uniform vec3 eye;
uniform bool heat;
in vec3 position;
out vec2 local;
flat out float seed, age, strength;
void main() {
    float time = model[0].w, side = model[1].w, duration = model[3].w;
    float i = float(gl_InstanceID) + 0.5;
    vec3 centre = model[3].xyz;
    vec3 right = abs(eye.z) > 0.9999 ? vec3(1,0,0) : normalize(cross(eye, vec3(0,0,1)));
    vec3 up = normalize(cross(eye, right));
    seed = i * 2.40 + side * 4.0;
    float radius;
    if (heat) {
        age = time;
        float a = i / 10.0;
        // The first pulse rolls back from the pipes. As road speed picks
        // up, the air stretches the remaining shimmer into a thinner wake.
        float speed = smoothstep(0.,24.,model[2].w);
        float pulse = time - 0.18*a;
        float blast = 1.-smoothstep(0.16,0.54,pulse);
        float wave = sin(14.*a-15.*time+side);
        float reach = 1.93 + 0.53*blast + 0.87*speed;
        centre += mat3(model) * vec3(-reach*a, a*(0.04+0.044*blast)*wave,
                                      a*a*(0.32+0.12*blast-0.15*speed));
        radius = 0.11 + (0.26 + 0.14*blast - 0.07*speed)*a;
        strength = (0.78 + 0.22*blast - 0.41*a) * (1.-smoothstep(0.5,1.,a))
            * smoothstep(0.,0.065,pulse) * (1.-smoothstep(duration-0.60,duration,time));
    } else {
        // Constant acceleration until grip. A small difference between
        // the two patches keeps them from producing identical puffs.
        float u = (i + side*0.23) / 14.;
        age = max(0.,time-duration*u);
        // Normalised derivative of the extra rotation in rolling_wheel().
        float slip = 6.75*u*(1.-u)*(1.-u);
        float wake = 1.-exp(-4.*age);
        centre.x += model[2].w*u*u - 0.083 - wake*(0.24+0.08*cos(seed));
        centre.y += side*(0.064 + 0.27*age + (0.046+0.11*age)*sin(seed));
        centre.z += age*(0.41+0.12*cos(seed)) + 0.026*wake*sin(seed+8.*age);
        radius = 0.098 + 0.53*age + 0.035*wake;
        strength = 0.29 * slip * smoothstep(0.,0.051,age)
            * (1.-smoothstep(0.080,0.77,age));
    }
    local = position.xy;
    vec3 world = centre + radius*(local.x*right + local.y*up);
    gl_Position = camera * vec4(world, 1.);
}
"""

_FRAGMENT = """
#version 330
uniform sampler2D scene;
uniform bool heat;
in vec2 local;
flat in float seed, age, strength;
out vec4 pixel;
float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(.1031,.1030,.0973));
    q += dot(q, q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
float field(vec2 p) {
    vec2 i = floor(p), t = fract(p);
    t = t*t*(3.-2.*t);
    return mix(mix(hash(i),hash(i+vec2(1,0)),t.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),t.x),t.y);
}
void main() {
    float r2 = dot(local,local);
    if (r2 >= 1. || strength <= 0.) discard;
    float fade = strength * (1.-smoothstep(0.20,1.,r2));
    if (heat) {
        vec2 size = vec2(textureSize(scene,0));
        vec2 uv = gl_FragCoord.xy / size;
        vec2 t = gl_FragCoord.xy / size.y * vec2(54.,89.) + vec2(age*7.,age*12.);
        vec2 swirl = mat2(.8,.6,-.6,.8)*t + .6*field(t*0.62);
        vec2 wave = vec2(field(t + field(swirl)),field(swirl*1.45+4.)) - 0.5;
        vec3 bent = texture(scene, uv + wave*vec2(.003,.006)*fade).rgb;
        pixel = vec4(bent + vec3(.036,.027,.018)*wave.y, fade);
    } else {
        vec2 uv = local*2.6 + seed + vec2(age*.6,-age*.87);
        float curl = field(uv) + .51*field(uv*2.1) + .25*field(uv*4.7) - .88;
        float density = clamp(1.-r2+.68*curl,0.,1.);
        vec3 shade = vec3(.89,.92,.97) * (1.+.1*local.y+.2*curl);
        pixel = vec4(shade, fade*density);
    }
}
"""


class Effects:
    """Composite against the resolved colour while retaining scene depth."""

    def __init__(self, gpu):
        self.ctx, self.gl = gpu.ctx, gpu.gl
        self.program = gpu._keep(self.ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT))
        buf = gpu._keep(self.ctx.buffer(_BILLBOARD))
        self.vao = gpu._keep(self.ctx.vertex_array(self.program, [(buf, "3f 28x", "position")]))

    def draw(self, view, parts):
        p = self.program
        p["camera"].write(np.ascontiguousarray(view.matrix.T, dtype="f4"))
        p["eye"].value = view.eye
        self.ctx.enable(self.gl.BLEND | self.gl.DEPTH_TEST)
        self.ctx.fbo.depth_mask = False
        try:
            for part in parts:
                heat = part.key == ("heat",)
                p["heat"].value = heat
                p["model"].write(np.ascontiguousarray(part.model.T, dtype="f4"))
                self.vao.render(instances=10 if heat else 14)
        finally:
            self.ctx.fbo.depth_mask = True
            self.ctx.disable(self.gl.BLEND)
