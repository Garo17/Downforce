"""Transparent removable film for the DF-89 eye ports and driver-eye camera."""

from functools import lru_cache
from math import cos, sin

import numpy as np

from .driver_1989_mesh import SIGMA_NUMBER, _visor_point
from .visor import PINCH, RELEASE
from .visor_hand import DF89_TAB, GP_TAB, SIGMA_TAB, tearoff_contact

_TABS = (GP_TAB, DF89_TAB, SIGMA_TAB)
_COLUMNS = 33
_ROWS = 7
_U = np.linspace(0, 1, _COLUMNS)


def _tile():
    """Dust rings, angular rubber chips, and each mark's arrival on the sheet."""
    rng = np.random.default_rng(897)
    shape = (512, 1024)
    noise, age, seed, size = rng.random((4, *shape), dtype="f4")
    # Stamp into the wraparound border as well. Store premultiplied ages
    # so small flecks keep their onset when seen at lower mip levels.
    grit = np.clip((seed - 0.993) * 2000, 0, 1) * (0.28 + 0.54 * noise)
    chip = np.zeros_like(grit)
    arrival = grit * age
    y, z = np.nonzero(seed > 0.9983)
    rubber = noise[y, z] > 0.57
    radius = 0.9 + 2.8 * size[y, z] ** 3
    for dy in range(-4, 5):
        for dx in range(-4, 7):
            row, col = (y + dy) % shape[0], (z + dx) % shape[1]
            jitter = noise[row, col]
            r = np.hypot(dx, dy) / radius
            ring = np.clip(2.6 - 2.2 * r, 0, 1) * (0.33 + 0.48 * np.minimum(r, 1))
            torn = (abs(dx - 0.4 * dy) + 1.6 * abs(dy)) / radius
            flake = np.clip(1.95 - torn + 0.7 * jitter, 0, 1)
            spot = np.where(rubber, flake, ring) * (0.63 + 0.37 * jitter)
            replace = spot > grit[row, col] + chip[row, col]
            i, j = row[replace], col[replace]
            grit[i, j] = (spot * ~rubber)[replace]
            chip[i, j] = (spot * rubber)[replace]
            arrival[i, j] = (spot * age[y, z])[replace]
    return np.rint(np.stack((grit, chip, arrival, noise), axis=2) * 255).astype("u1")


@lru_cache(maxsize=3)
def _sheet(shell):
    """Fitted film, in helmet coordinates. UV runs left to right, top to bottom."""
    sheet = np.empty((_ROWS, _COLUMNS, 5), "f4")
    for i, v in enumerate(np.linspace(0, 1, _ROWS)):
        for j, u in enumerate(_U):
            angle = (2 * u - 1) * 1.02
            c, s = cos(angle), sin(angle)
            if shell == 0:
                # The original Grand Prix car has ellipsoidal smoked goggles.
                lat = (0.5 - v) * 1.82
                xyz = (0.144 + 0.060 * c * cos(lat), 0.114 * s * cos(lat), 0.748 + 0.053 * sin(lat))
            else:
                xyz = _visor_point(c, s, 0.748 - 0.676 * v, 0.005, shell == 2)
                if shell == 2:
                    xyz = np.asarray(xyz) * 0.92 + (0.017, 0, 0.097)
            sheet[i, j] = (*xyz, u, v)
    return sheet


def _smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def _peel(shell, phase):
    """Uncurl at the pinched end first, preserving the length along each strip."""
    sheet = _sheet(shell).copy()
    tab = _TABS[shell]
    progress = (phase - PINCH) / (RELEASE - PINCH)
    lift = _smooth(progress * 1.8)
    flight = max(0.0, (phase - RELEASE) / (1 - RELEASE))
    # The airflow rolls the free strip back over the driver's left shoulder.
    travel = np.array((-1.85 * flight**1.5, -0.56 * flight, 0.42 * flight))
    grip = tearoff_contact(tab, phase) + travel
    xyz = sheet[:, :, :3]
    segments = np.diff(xyz, axis=1)
    lengths = np.linalg.norm(segments, axis=2, keepdims=True)
    u = _U[1:]
    opening = _smooth(progress * 2.0 - 0.92 * u)
    bend = 0.47 * np.sin(7 * u - 8 * progress) - 1.2 * flight
    wave = 0.27 * np.sin(13 * u - 11 * progress) + flight * np.sin(19 * u - 32 * flight)
    flat = np.stack((bend, np.full_like(u, 1 - flight), wave), axis=1)
    direction = segments / lengths * (1 - opening[:, None]) + flat * opening[:, None]
    direction /= np.maximum(0.01, np.linalg.norm(direction, axis=2, keepdims=True))
    edge = xyz[:, 0].copy()
    edge += grip - tab
    # The plastic narrows where it folds between thumb and forefinger.
    edge[:, 2] -= (edge[:, 2] - grip[2]) * 0.15 * lift
    xyz[:, 0] = edge
    xyz[:, 1:] = edge[:, None] + np.cumsum(direction * lengths, axis=1)
    return sheet


_VERTEX = """
#version 330
uniform mat4 camera, model;
in vec3 position;
in vec2 uv;
out vec2 sheet;
void main() {
    gl_Position = camera * model * vec4(position,1.);
    sheet = uv;
}
"""

_SCREEN = """
#version 330
out vec2 sheet;
void main() {
    sheet = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position = vec4(2.*sheet-1.,0.,1.);
}
"""

_FRAGMENT = """
#version 330
uniform sampler2D marks;
uniform vec2 coverage;
uniform float seed, pull, flight, brightness;
in vec2 sheet;
out vec4 pixel;
void main() {
    vec2 uv = sheet;
    float gleam = 0.;
    float scale = 1.;
#ifdef DRIVER
    // The left corner lifts first. The right post then lets go and
    // the film slips out of the field of view with the left hand.
    float bend = smoothstep(.0, .55, pull);
    float slide = smoothstep(.39,1.,pull);
    float edge = sheet.x - 1.19*pull + .12 + .14*sheet.y;
    uv.x += .15*bend*(1.-sheet.x) + 1.18*slide;
    uv.x += slide*(1.-slide)*(.45*(uv.y-.32)+.13*sin(6.*uv.y+4.*pull));
    uv.y += .04*bend*sin(5.*edge) + .16*slide*(sheet.x-.3);
    gleam = bend * (.19*exp(-abs(edge)*15.) + .41*exp(-abs(edge)*170.));
    gleam += bend*.31*smoothstep(.99,1.,uv.x);
    if (uv.x>1. || uv.y<0. || uv.y>1.) discard;
    // The eye focuses down the road. Leave the racing line and gauges clear.
    vec2 centre = (sheet-vec2(.5,.36))*vec2(1.,.74);
    scale = (.18+.66*smoothstep(.05,.47,length(centre))) *
            (1.-.89*smoothstep(.61,.91,sheet.y));
    uv = .5+(uv-.5)*vec2(.73,1.64);
#else
    float edge = min(min(uv.x,1.-uv.x),min(uv.y,1.-uv.y));
    float lift = smoothstep(.0,.38,pull);
    float curl = sin(13.*uv.x - 8.*pull + .9*uv.y);
    gleam = lift*(.095+.23*pow(abs(curl),8.)+.46*(1.-smoothstep(0.,.03,edge)));
#endif
    vec2 coord = vec2(.618034,.41421)*seed + uv*vec2(.534,.254);
    vec4 sampleMark = texture(marks,coord);
    float age = sampleMark.b/max(.005,sampleMark.r+sampleMark.g);
    vec2 spots = sampleMark.rg*smoothstep(vec2(-.01),vec2(.21),coverage-.78*age);
    float dust = spots.x + coverage.x*(.014+.05*sampleMark.a);
    float chip = spots.y;
    vec3 mud = mix(vec3(.27,.19,.104),vec3(.78,.68,.51),sampleMark.a);
    vec3 tint = mix(mud,vec3(.045,.043,.04),smoothstep(.0,.16,chip));
    float opacity = min(.96,scale*(dust+chip*1.26));
    vec3 colour = mix(tint,vec3(.75,.88,1.),gleam/max(.001,opacity+gleam));
    pixel = vec4(colour * brightness, min(.96,opacity+gleam)*(1.-smoothstep(.48,.98,flight)));
}
"""


class Films:
    """One reusable dynamic strip, three shell fits, one atlas for the field."""

    def __init__(self, gpu):
        ctx, keep = gpu.ctx, gpu._keep
        tile = _tile()
        self.texture = keep(ctx.texture(tile.shape[1::-1], 4, tile))
        self.texture.build_mipmaps()
        self.world = keep(ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT))
        driver = _FRAGMENT.replace("#version 330", "#version 330\n#define DRIVER")
        self.screen = keep(ctx.program(vertex_shader=_SCREEN, fragment_shader=driver))
        self.overlay = keep(ctx.vertex_array(self.screen, []))
        for program in (self.world, self.screen):
            program["marks"].value = 6
        a = np.arange(_ROWS * _COLUMNS, dtype="i4").reshape(_ROWS, _COLUMNS)[:-1, :-1]
        b = a + _COLUMNS
        indices = keep(ctx.buffer(np.stack((a, a + 1, b, b, a + 1, b + 1), axis=2)))

        def bind(buf):
            return keep(ctx.vertex_array(self.world, [(buf, "3f 2f", "position", "uv")], indices))

        self.fitted = [bind(keep(ctx.buffer(_sheet(i)))) for i in range(3)]
        self.buffer = keep(ctx.buffer(reserve=_sheet(0).nbytes, dynamic=True))
        self.moving = bind(self.buffer)

    @staticmethod
    def _state(program, number, visor, brightness):
        t = visor.phase
        released = t >= RELEASE
        program["seed"].value = number + 31 * (visor.layer - int(released))
        program["coverage"].value = (
            (visor.discarded_dirt, visor.discarded_rubber) if released else (visor.dirt, visor.rubber)
        )
        program["pull"].value = min(1, max(0, (t - PINCH) / (RELEASE - PINCH)))
        program["flight"].value = max(0, (t - RELEASE) / (1 - RELEASE))
        program["brightness"].value = brightness

    def draw(self, camera, films, brightness):
        self.texture.use(6)
        self.world["camera"].write(camera)
        for p, transform in films:
            shell = 0 if not p.vintage else 2 if p.number == SIGMA_NUMBER else 1
            self._state(self.world, p.number, p.visor, brightness)
            self.world["model"].write(transform)
            if p.tearoff > PINCH:
                self.buffer.write(_peel(shell, p.tearoff))
                self.moving.render()
            else:
                self.fitted[shell].render()

    def cockpit(self, view, brightness):
        self.texture.use(6)
        self._state(self.screen, view.number, view.visor, brightness)
        self.overlay.render(vertices=3)
