"""Adelaide engine fires and dry powder, sampled on the incident clock."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class Plume:
    """World positions in metres. A stowed nozzle cannot emit powder."""

    source: tuple[float, float, float]
    nozzle: tuple[float, float, float] | None
    heat: float
    spray: float
    elapsed: float


# Generate the particles in the vertex shader. A mirror, a paused frame and
# a developed photograph all see the same trajectories without a particle pool.
_FIRE = 72
_POWDER = 112
_VERTEX = """
#version 330
uniform mat4 camera;
uniform vec3 eye, source, nozzle;
uniform float seconds, heat, spray;
uniform int first;
out vec2 local;
flat out vec3 detail;
flat out int kind;

void main() {
    int i = gl_InstanceID + first;
    vec3 right = abs(eye.z) > .9999 ? vec3(1.,0.,0.) :
                 normalize(cross(eye,vec3(0.,0.,1.)));
    vec3 up = cross(right,eye);
    vec3 centre = source;
    vec2 radius;
    local = vec2(gl_VertexID & 1,gl_VertexID >> 1)*2.-1.;
    float seed = float(i)*2.39996;
    vec2 spiral = vec2(cos(seed),sin(seed));
    float t = seconds;
    float a, strength;
    if (i < 36) {
        // A dense column breaks into eddies as the wind carries it away.
        kind = 0;
        a = fract(t*.32 + float(i)/36.);
        centre.xy += vec2(1.7,-.84)*a*a + spiral*(.14+.63*a);
        centre.xy += .18*a*vec2(sin(a*11.+seed),cos(a*9.-seed));
        centre.z += .28 + 6.*a;
        radius = vec2((.44+1.58*a)*(.94+.12*sin(3.*seed)));
        strength = sqrt(heat)*.75*smoothstep(0.,.12,a)*(1.-smoothstep(.24,1.,a));
    } else if (i < 48) {
        // Keep the feet of the flames anchored at several points on the engine.
        kind = 1;
        a = t*1.85;
        float outer = float(i-36)/11.;
        float h = (.24+.51*heat)*(.86+.14*sin(8.*t+seed))*(.67+.33*outer);
        centre.xy += spiral*(1.-outer)*.44;
        centre.z += .65*h;
        radius = vec2(.18+.19*heat,h);
        strength = heat;
    } else if (i < 72) {
        // Hot fragments accelerate upwards in the convective flow.
        kind = 2;
        a = fract(t*(.93+.35*sin(seed)) + float(i)/24.);
        centre.xy += vec2(.36,-.15)*a*a + spiral*(.1+.55*a);
        centre.z += .14 + a*(1.25+.64*a);
        radius = vec2(.013,.046);
        strength = heat*(1.-a*a);
    } else if (i < 112) {
        // Spent powder rolls outwards from the impact point, then settles.
        kind = 3;
        a = fract(t*(.77+.16*sin(seed)) + float(i)/40.);
        centre.xy += spiral*a*(1.23+.37*sin(4.*seed));
        centre.z += a*(1.08+.6*cos(seed*6.)-1.54*a);
        radius = vec2(.26+.72*a);
        strength = spray*.48*(1.-smoothstep(.08,1.,a));
    } else {
        // A continuous conical jet. The first few centimetres use more
        // samples to keep the narrow stream attached to the nozzle.
        kind = 3;
        a = float(i-112)/71.;
        a = a*(.42+.58*a);
        centre = mix(nozzle,source,a);
        float spread = a*(.06+.11*a);
        float turn = 21.*t-16.*a;
        centre.xy += spread*(.47*spiral+.34*vec2(cos(turn),sin(turn)));
        centre.z += a*(1.-a)*.34 + spread*(.46*sin(turn)+.47*spiral.y);
        radius = vec2(.029+a*(.25+.25*a));
        strength = spray*(.69-.37*a);
    }
    detail = vec3(seed,a,strength);
    vec3 pos = centre + right*(radius.x*local.x) + up*(radius.y*local.y);
    gl_Position = camera * vec4(pos,1.);
}
"""

_FRAGMENT = """
#version 330
in vec2 local;
flat in vec3 detail;
flat in int kind;
out vec4 pixel;
uniform float seconds;

float hash(vec2 p) {
    vec3 q = fract(p.xyx * vec3(.1031,.1030,.0973));
    q += dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
float noise(vec2 p) {
    vec2 i = floor(p), t = fract(p);
    t = t*t*(3.-2.*t);
    return mix(mix(hash(i),hash(i+vec2(1,0)),t.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),t.x),t.y);
}
void main() {
    vec2 p = local;
    float seed = detail.x, a = detail.y, strength = detail.z;
    float r2 = dot(p,p);
    if (kind == 1) {
        // The flame narrows and tears as hot gas leaves the pool.
        vec2 uv = vec2(p.x*2.5+seed, p.y*2.1-a*2.3);
        float curl = noise(uv)+.44*noise(uv*2.36)+.21*noise(uv*5.2)-.825;
        float y = p.y*.5+.5;
        float x = p.x + y*(.6*curl + .15*sin(seed+a*4.+p.y*4.));
        float fuel = .87-y-abs(x)*(.69+.39*y)+.55*curl;
        float core = smoothstep(.04,.68,fuel);
        vec3 flame = mix(vec3(1.,.135,.012),vec3(1.,.84,.14),core);
        flame += vec3(0.,.17,.53)*smoothstep(.62,.9,fuel);
        float opacity = smoothstep(-.12,.15,fuel) * smoothstep(.04,.27,y);
        opacity *= 1.-smoothstep(.71,1.,max(abs(p.x),p.y));
        pixel = vec4(flame, strength*.87*opacity);
    } else if (kind == 2) {
        pixel = vec4(1.,.66,.07,strength*(1.-smoothstep(.0,1.,r2)));
    } else {
        vec2 uv = p*2.6+seed+vec2(a*.6,-seconds*.87);
        float curl = noise(uv)+.51*noise(uv*2.1)+.25*noise(uv*4.7)-.88;
        float density = clamp(1.-r2+.68*curl,0.,1.);
        float shade = 1.+.14*p.y+.21*curl;
        vec3 colour = kind == 3 ? vec3(.94,.97,1.) :
                      mix(vec3(.068,.064,.072),vec3(.38,.39,.41),a);
        pixel = vec4(colour*shade,strength*density*(1.-smoothstep(.38,1.,r2)));
    }
}
"""


class Effects:
    """Depth-tested particles share the scene's colour and depth buffers."""

    def __init__(self, gpu):
        self.ctx, self.gl = gpu.ctx, gpu.gl
        self.program = gpu._keep(
            self.ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
        )
        self.particles = gpu._keep(self.ctx.vertex_array(self.program, []))

    def draw(self, view, plumes):
        if not plumes:
            return
        program = self.program
        program["camera"].write(np.ascontiguousarray(view.matrix.T, dtype="f4"))
        program["eye"].value = tuple(view.eye)
        self.ctx.enable(self.gl.BLEND | self.gl.DEPTH_TEST)
        self.ctx.fbo.depth_mask = False
        try:
            for p in plumes:
                fire = p.heat > 0
                powder = p.spray > 0 and p.nozzle is not None
                if not (fire or powder):
                    continue
                program["source"].value = p.source
                program["nozzle"].value = p.nozzle if powder else p.source
                program["heat"].value = p.heat
                program["spray"].value = p.spray
                program["seconds"].value = p.elapsed
                program["first"].value = 0 if fire else _FIRE
                count = (_FIRE if fire else 0) + (_POWDER if powder else 0)
                self.particles.render(
                    self.gl.TRIANGLE_STRIP, vertices=4, instances=count
                )
        finally:
            self.ctx.fbo.depth_mask = True
            self.ctx.disable(self.gl.BLEND)
