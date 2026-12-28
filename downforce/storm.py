"""Water and airborne spray from the simulation's current weather snapshot."""

from copy import copy
from dataclasses import dataclass, replace
from math import cos, sin, tan

import numpy as np

from . import shaders
from .neural import DT
from .vehicle import Car
from .weather import tyre_water
from .wheel_loss import active

# Weather.grid's longest axis is capped at 800 by the simulation.
_MAP_SIZE = 800


def scene_elapsed(view, poses, conditions):
    """Use the same simulation clock for animated scenery in every pass."""
    exposure = getattr(view, "exposed_scene", None)
    if exposure is not None:
        return exposure.elapsed
    prestart = getattr(view, "prestart", None)
    if prestart is not None:
        return prestart
    if conditions is not None:
        return conditions.elapsed
    # The rear-view mirror can have no cars in its field of view.
    clock = getattr(view, "signals", None) or view
    return getattr(clock, "elapsed", poses[0].elapsed if poses else 0.0)


@dataclass(frozen=True, slots=True)
class Conditions:
    elapsed: float
    hazards: tuple = ()
    rain: float = 0.0
    water: float = 0.0
    clouds: float = 0.0
    wind: float = 0.0
    scale: float = 0.0
    size: tuple = ()
    film: bytes = b""
    wakes: tuple = ()
    responses: tuple = ()
    recoveries: tuple = ()
    clearances: tuple = ()
    medical: tuple = ()

    # RGB contains bonded rubber, loose marbles and braking marks respectively.
    deposits: tuple = ()
    sun: tuple = shaders.DEFAULT_SUN
    brightness: float = 1.0
    cloud_wind: tuple = ()
    road_excess: float | None = None  # mean asphalt temperature above ambient, °C
    crowd_events: tuple = ()
    in_pits: tuple = ()
    start_hour: float = 15.0
    sun_rate: float = 1.0
    billboards: tuple = ()
    loose_wheels: tuple = ()
    wheel_obstructions: tuple = ()
    wheel_pickups: tuple = ()
    npc_hits: tuple = ()

    @classmethod
    def sample(cls, run, focus):
        """Shared by practice, qualifying and the GP. Never tick a visual clock."""
        data = cls._weather(run, focus)
        cars = getattr(run, "cars", None)
        if cars is not None:
            field = enumerate(cars)
        elif hasattr(run, "loose_wheel_field"):
            field = run.loose_wheel_field()
        else:
            field = run.field() if hasattr(run, "field") else ()
        loose = tuple(
            (i + 7, getattr(car.wing, "year", None) == 1989, loss)
            for i, car in field
            if active(loss := getattr(car, "wheel_loss", None), data.elapsed)
        )
        clock = getattr(run, "race", None) or run
        pickups = getattr(clock, "wheel_pickups", ()) or getattr(run, "wheel_pickups", ())
        npc_hits = getattr(clock, "npc_hits", ()) or getattr(run, "npc_hits", ())
        if loose or pickups or npc_hits:
            data = replace(
                data,
                loose_wheels=loose,
                wheel_obstructions=getattr(run, "wheel_obstructions", ()),
                wheel_pickups=pickups,
                npc_hits=npc_hits,
            )
        setup = getattr(run, "world_setup", None)
        if setup and setup.get("tyre_billboards"):
            data = replace(data, billboards=tuple(setup["tyre_billboards"]))
        events = getattr(run, "spectator_events", None)
        visits = getattr(getattr(run, "pits", None), "visits", ())
        if events or visits:
            data = replace(
                data,
                crowd_events=tuple(events.recent) if events else (),
                in_pits=tuple(i + 7 for i, visit in enumerate(visits) if visit is not None),
            )
        climate = getattr(run, "climate", None)
        if climate is not None:
            data = replace(
                data,
                sun=tuple(climate.sun),
                brightness=float(climate.brightness),
                start_hour=getattr(climate, "start_hour", 15.0),
                sun_rate=getattr(climate, "rate", 1.0),
                cloud_wind=tuple(climate.wind),
                road_excess=float(climate.road - climate.ambient) if hasattr(climate, "road") else None,
            )
        surface = getattr(run, "surface", None)
        if surface is not None:
            pixels = surface.pixels()
            if pixels:
                return replace(data, deposits=((surface.nx, surface.ny), surface.scale, pixels))
        return data

    @classmethod
    def _weather(cls, run, focus):
        weather = getattr(run, "weather", None)
        clock = getattr(run, "race", None) or run
        elapsed = clock.elapsed - getattr(run, "countdown", 0) * DT
        hazards = tuple(copy(h) for h in getattr(run, "hazards", ()))
        dispatch = getattr(run, "rescue", None)
        responses = tuple(dispatch.calls.values()) if dispatch else ()
        recovery = tuple(dispatch.recoveries) if dispatch else ()
        clearance = tuple(dispatch.clearances) if dispatch else ()
        incident = {"responses": responses, "recoveries": recovery, "clearances": clearance,
                    "medical": tuple(dispatch.medical) if dispatch else ()}
        if weather is None or not weather.enabled:
            return cls(elapsed, hazards, **incident)
        car = run.cars[focus]
        rain = weather.rain_at(car.x, car.y)
        grey = min(1.0, 0.86 * rain + 0.38 * weather.rain + 0.22 * weather.water)
        if not weather.water and not weather.rain and not rain and not weather.grid.any():
            return cls(elapsed, hazards, wind=weather.forecast.bearing, **incident)
        # One byte per drainage cell, with no views into the live simulation.
        pixels = (weather.grid * 255 + 0.5).astype("u1").tobytes()
        wakes = tuple((tyre_water(weather, c), c.yaw_rate) for c in run.cars)
        return cls(
            elapsed,
            hazards,
            rain,
            wakes[focus][0],
            grey,
            weather.forecast.bearing,
            weather.scale,
            (weather.nx, weather.ny),
            pixels,
            wakes,
            **incident,
        )


def heat_shimmer(conditions):
    """Dry solo drives lack a thermal model. Assume sun-warmed asphalt there."""
    data = conditions or Conditions(0)
    excess = data.road_excess if data.road_excess is not None else 16 * data.brightness
    hot = min(1.0, max(0.0, (excess - 6) / 13))
    dry = max(0.0, 1 - max(data.rain * 20, data.water * 10, data.clouds))
    return hot * hot * (3 - 2 * hot) * dry


def _grades(pose):
    if pose.contacts:
        _, p1, b1 = pose.contacts[2]
        _, p2, b2 = pose.contacts[3]
        return tan((p1 + p2) / 2), tan((b1 + b2) / 2)
    return 0.0, 0.0


def _plane(pose):
    """Return a homogeneous plane through the focused car's tyre contact patch."""
    c, s = cos(pose.heading), sin(pose.heading)
    grade, bank = _grades(pose)
    normal = np.array([s * bank - c * grade, -s * grade - c * bank, 1.0])
    normal /= np.linalg.norm(normal)
    return np.append(normal, -normal @ [pose.x, pose.y, pose.z])


def _matrix(m):
    return np.ascontiguousarray(m.T, dtype="f4").tobytes()


# Small screen-space quads on the driver's visor. A bead clings, then runs
# down under gravity or out towards the rim in the airstream. The framebuffer
# is read directly into pygame, so positive screen Y is down.
_BEADS = """
#version 330
uniform vec2 viewport;
uniform float seconds, rain, wind, speed;
out vec2 local, axis;
out float opacity, trail;

float hash(float seed) {
    vec3 p = fract(vec3(seed) * vec3(.1031,.103,.0973));
    p += dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}
void main() {
    float id = float(gl_InstanceID);
    float clock = seconds*(.29+.43*hash(id+.18))+hash(id+.53);
    float age = fract(clock);
    float seed = id+floor(clock)*.713;
    vec2 uv = vec2(hash(seed+2.43), .78*hash(seed+3.71));
    float size = pow(hash(seed+6.7), 2.8);
    float air = smoothstep(5.,55.,speed);
    vec2 flow = vec2(air*(uv.x-.5)*1.8+wind, .50-.94*air);
    float run = smoothstep(.37,1.,age)*size;
    float scale = viewport.x/1280.;
    vec2 centre = uv*viewport + flow*run*run*130.*scale;
    // Keep the sight line through the apex clear, even in a downpour.
    float rim = length((centre/viewport-vec2(.5,.36))*vec2(2.8,4.));
    opacity = smoothstep(.42,.95,rim)*smoothstep(0.,.08,age)*(1.-smoothstep(.78,1.,age));
    opacity *= smoothstep(0.,.20,rain-.8*hash(seed+8.1));
    float radius = (1.6+5.1*size)*scale;
    axis = length(flow)>.001 ? normalize(flow) : vec2(0.,1.);
    trail = 4.*run*length(flow);
    vec2 corner = vec2(gl_VertexID&1, gl_VertexID>>1)*2.-1.;
    local = 1.35*mat2(axis.y,-axis.x,axis)*corner + axis*(corner.y-1.)*trail*.5;
    gl_Position = vec4(2.*(centre+radius*local)/viewport-1.,0.,1.);
}
"""

_GLASS = """
#version 330
in vec2 local, axis;
in float opacity, trail;
out vec4 pixel;
void main() {
    float back = max(0.,-dot(local,axis));
    float across = length(local+axis*back);
    float tail = (1.-smoothstep(.04,.34,across))*(1.-smoothstep(0.,trail+.01,back));
    // Surface tension keeps small beads round. Stretch the trailing edge
    // of a running drop along its path, leaving a fine wet thread behind.
    vec2 bead = local + axis*back*min(.44,.19*trail);
    float r = length(bead);
    float edge = 1.-smoothstep(.78,1.18,r);
    // Dark upper meniscus, inverted bright sky below, pin reflection above.
    float gleam = 1.-smoothstep(.06,.39,length(bead+vec2(.28,.47)));
    float sky = smoothstep(.04,.73,bead.y);
    vec3 colour = mix(vec3(.05,.10,.15),vec3(.91,.97,1.),max(sky,gleam));
    float alpha = edge*(.08+.36*r*r+.37*gleam+.17*sky);
    pixel = vec4(colour,opacity*max(alpha,.12*tail));
}
"""


class Storm:
    def __init__(self, gpu):
        self.gpu = gpu
        keep, ctx = gpu._keep, gpu.ctx
        self.water = keep(ctx.texture((_MAP_SIZE, _MAP_SIZE), 1))
        self.water.repeat_x = self.water.repeat_y = False
        gpu.main["film"].value = 4
        gpu.main["reflection"].value = 5
        gpu.main["deposits"].value = 14
        self.deposits = None
        self.marbles = None
        self.last_pixels = None
        mirror = keep(ctx.texture((640, 384), 4))
        mirror.repeat_x = mirror.repeat_y = False
        self.mirror = keep(ctx.framebuffer([mirror], keep(ctx.depth_renderbuffer(mirror.size))))
        self.mist = keep(ctx.program(vertex_shader=shaders.MIST, fragment_shader=shaders.MIST_LIGHT))
        self.particles = keep(ctx.vertex_array(self.mist, []))
        self.visor = keep(ctx.program(vertex_shader=_BEADS, fragment_shader=_GLASS))
        self.beads = keep(ctx.vertex_array(self.visor, []))
        capacity = self.mist["source"].array_length
        self.jets = np.zeros((capacity, 4), dtype="f4")
        self.motion = np.zeros_like(self.jets)
        self.grades = np.zeros((capacity, 2), dtype="f4")

    def prepare(self, view, poses, conditions, parts=(), signals=None):
        """Upload light and water, then render reflections for the two driving views."""
        gpu = self.gpu
        main = gpu.main
        data = conditions if conditions is not None else Conditions(0.0)
        elapsed = scene_elapsed(view, poses, conditions)
        value = (data.clouds, data.rain, data.scale / _MAP_SIZE, elapsed)
        for program in (main, gpu.sky, gpu.downsample.program):
            program["storm"].value = value
            program["wind"].value = data.cloud_wind or (cos(data.wind), sin(data.wind))
        main["has_mirror"].value = False
        # This worker lives for one track. Allocate its exact grid once, including
        # partial edge cells on imports. A clean weekend disables the old texture.
        marbles = getattr(view, "marbles", None)
        if data.deposits:
            size, scale, pixels = data.deposits
            if self.deposits is None:
                self.deposits = gpu._keep(gpu.ctx.texture(size, 3))
                self.deposits.repeat_x = self.deposits.repeat_y = False
            if pixels != self.last_pixels:
                self.deposits.write(pixels, alignment=1)
                self.last_pixels = pixels
            self.deposits.use(14)
            main["depositScale"].value = scale / size[0], scale / size[1]
        elif marbles:
            # Standalone 1989 sessions only need the loose (green) channel.
            # Share the GP sampler without sending a full circuit each frame.
            if self.marbles is None:
                self.marbles = gpu._keep(gpu.ctx.texture(marbles.size, 1))
                self.marbles.repeat_x = self.marbles.repeat_y = False
                self.marbles.swizzle = "0R01"
            if marbles.clear:
                self.marbles.write(bytes(marbles.size[0] * marbles.size[1]), alignment=1)
            for rect, pixels in marbles.patches:
                self.marbles.write(pixels, viewport=rect, alignment=1)
            self.marbles.use(14)
            main["depositScale"].value = tuple(marbles.scale / n for n in marbles.size)
        else:
            main["depositScale"].value = 0., 0.
        self.water.use(4)
        if not data.film:
            return
        self.water.write(data.film, viewport=(0, 0, *data.size), alignment=1)
        if view.mode not in (1, 3) or getattr(view, "rear", False) or not poses:
            return
        pose = min(poses, key=lambda p: (p.x - view.origin[0]) ** 2 + (p.y - view.origin[1]) ** 2)
        plane = _plane(pose)
        reflect = np.eye(4) - 2 * np.outer(np.r_[plane[:3], 0], plane)
        mirror_camera = _matrix(view.matrix @ reflect)
        main["has_mirror"].value = True
        main["plane"].value = tuple(plane)
        main["mirror_camera"].write(mirror_camera)
        main["camera"].write(mirror_camera)
        main["surface"].value = 3
        # Avoid sampling a render target while it's bound for writing.
        self.water.use(5)
        self.mirror.use()
        # Transparent texels expose the reflected sky in the material shader.
        self.mirror.clear(0, 0, 0, 0, depth=1.0)
        gpu.ctx.enable_only(gpu.gl.DEPTH_TEST)
        if gpu.furniture:
            main["model"].write(gpu.identity)
            gpu.furniture[0].render()
            if gpu.crowd:
                gpu.crowd.draw(view.matrix @ reflect, self.mirror.height)
        if signals is not None:
            gpu.race_control.draw(main["model"], view.matrix @ reflect, signals)
        for mesh, transform in parts:
            main["model"].write(transform)
            mesh[0].render()
        self.mirror.color_attachments[0].use(5)

    def _emitters(self, poses, data):
        """Two water fans per moving car, one per rear contact patch."""
        j = 0
        for p in poses:
            water, yaw = data.wakes[p.number - 7]
            if water <= 0.015 or p.speed < 1.5:
                continue
            c, s = cos(p.heading), sin(p.heading)
            slopes = _grades(p)
            for i, side in enumerate((-Car.HALF_TRACK, Car.HALF_TRACK)):
                z = p.contacts[2 + i][0] if p.contacts else p.z
                self.jets[j] = (p.x - Car.REAR * c - side * s, p.y - Car.REAR * s + side * c, z, water)
                self.motion[j] = (c, s, p.speed, yaw)
                self.grades[j] = slopes
                j += 1
        return j

    def draw(self, view, poses, conditions):
        if not conditions or not conditions.film:
            return
        count = self._emitters(poses, conditions)
        if not count and not conditions.rain:
            return
        gpu = self.gpu
        ctx, gl = gpu.ctx, gpu.gl
        program = self.mist
        program["viewport"].value = view.size
        program["seconds"].value = conditions.elapsed
        ctx.enable_only(gl.DEPTH_TEST | gl.BLEND)
        ctx.fbo.depth_mask = False
        try:
            if count:
                program["drops"].value = 0
                program["camera"].write(_matrix(view.matrix))
                program["centre"].value = view.origin
                program["ppm"].value = view.ppm
                program["source"].write(self.jets)
                program["motion"].write(self.motion)
                program["slope"].write(self.grades)
                self.particles.render(vertices=6, instances=count * 80)
            if conditions.rain:
                ctx.disable(gl.DEPTH_TEST)
                program["drops"].value = 1
                wind = 0.15 * cos(view.angle + conditions.wind)
                program["wind"].value = (wind, 0.0)
                program["rain"].value = conditions.rain
                w, h = view.size
                self.particles.render(vertices=6, instances=round(w * h / 1100))
                if view.mode == 3 and not view.rear:
                    self.visor["viewport"].value = view.size
                    self.visor["seconds"].value = conditions.elapsed
                    self.visor["rain"].value = conditions.rain
                    self.visor["speed"].value = view.speed
                    self.visor["wind"].value = wind
                    self.beads.render(mode=gl.TRIANGLE_STRIP, vertices=4, instances=310)
        finally:
            ctx.fbo.depth_mask = True
            ctx.enable_only(gl.DEPTH_TEST)
