"""Depth-tested driver-eye instruments. Resources live on the graphics worker."""

import numpy as np
import pygame as pg

from .cockpit_1989 import LAMPS, WHITE, _face, lcd
from .cockpit_arms import (
    PaddleGrip,
    TearoffGrip,
    arm_pose,
    glove_mesh,
    lever_transform,
    paddle_flex,
    shift_grip,
    sleeve_mesh,
)
from .cockpit_lighting import LIGHTING, light_camera, material_texture
from .cockpit_trim import windscreen_mesh
from .cockpit_wheel import (
    lever_mesh,
    paddle_mesh,
    paddle_mount_mesh,
    paddle_transform,
    wheel_mesh,
)
from .constructors_1989 import windscreen_height
from .dashboard_1989_faces import AMBER, ATLAS_TOP, PANELS, RED, SIZE, panel_surface
from .dashboard_1989_mesh import SWITCHES, dashboard_mesh, needle_mesh, needle_transform
from .draw import text
from .driver_1989_mesh import STEERING_RATIO
from .renderer3d import _uniform
from .scene3d import rotation

_VERTEX = """
#version 330
uniform mat4 camera, model;
in vec3 position, normal, colour;
in float polish;
out vec3 point, axis, tint, local, localNormal;
flat out float finish;
void main() {
    point = (model * vec4(position, 1.)).xyz;
    axis = mat3(model) * normal;
    localNormal = normal;
    tint = colour;
    finish = polish;
    local = position;
    // Keep the embroidery readable on the reflected left glove.
    if (polish == -12.) local.y = (position.y - .018 + .06*(position.x+.040)) * sign(determinant(mat3(model)));
    if (polish == -14.) local.y = (position.y + .010) * sign(determinant(mat3(model)));
    gl_Position = camera * vec4(point, 1.);
}
"""

_FRAGMENT = """
#version 330
uniform sampler2D legends, rear;
uniform vec4 apertures[3];
uniform vec3 emissive;
uniform vec4 pointer;
uniform vec3 paint, trim, lamps, sun, eye;
uniform vec3 suit, piping;
uniform bool sigma;
uniform bool footwell;
uniform vec3 leftFoot, rightFoot;
uniform float brightness;
in vec3 point, axis, tint, local, localNormal;
flat in float finish;
out vec4 pixel;
""" + LIGHTING + """

// Piped panel and embroidery follow the taper of the back of the hand.
vec3 gloveBack(vec3 p) {
    vec3 leather = vec3(.145,.157,.22);
    // Recess the seams between knuckles and pick up a little light on
    // the rolled edge of the leather where it joins the thumb.
    float fold = smoothstep(-.036,-.013,p.x) * smoothstep(.004,.016,abs(p.y));
    float groove = cos((p.z-.009)*331.);
    leather *= 1. + fold * (.17*groove - .16*pow(max(0.,-groove),6.));
    float seam = abs(abs(p.y)-.014+.12*(p.x+.040));
    leather += .055*(1.-smoothstep(.0003,.0013,seam))*smoothstep(.010,.020,p.z);
    vec2 uv = vec2(p.y, p.x + .041) * 1000.;
    vec2 d = abs(uv)-vec2(7.+uv.y*.10,10.);
    float edge = length(max(d,0.))+min(max(d.x,d.y),0.)-5.;
    float stitch = .5+.5*sin((uv.x+uv.y)*2.5);
    vec3 ivory = vec3(.97,.93,.82);
    if (p.z < .002 || edge > 2.) return leather;
    if (edge > 0.) return leather + .10*stitch*(1.-abs(edge-1.));
    if (edge > -.8) return vec3(.07,.08,.11);
    if (edge > -2.) return mix(leather,piping,.8);
    vec3 panel = mix(leather, suit, .69);
    uv *= 1.2;
    if (sigma) {
        float y = abs(uv.y-1.);
        bool bars = y > 5. && y < 8. && abs(uv.x) < 7.;
        bool centre = abs(uv.x - 1.6 + y * .94) < 2. && y < 6.;
        if (bars || centre) return ivory*(.92+.08*stitch);
    } else if (abs(uv.y) < 7.) {
        float stripe = uv.x - .45*uv.y;
        if (abs(stripe+3.) < 2.2) return ivory;
        if (abs(stripe-3.) < 2.2) return piping;
    }
    return panel;
}

// Distances are in faceplate pixels, independent of the framebuffer size.
vec3 instrumentGlass(vec2 uv, vec3 ink, vec3 view, vec3 lightDir, float beam) {
    int i = int(round(abs(tint.z))) - 1;
    vec4 window = apertures[i];
    vec2 p = tint.xy - window.xy;
    vec2 q = p / window.zw;
    vec2 gap = window.zw - abs(p);
    bool dial = tint.z < 0.;
    float clearance = dial ? window.z - length(p) : min(gap.x, gap.y);
    float top = dial ? clearance + max(0., p.y) : window.w + p.y;
    float seal = (.60+.40*smoothstep(0.,4.,clearance)) * (.75+.25*smoothstep(0.,9.,top));
    if (dial) {
        // The pointer stands 2 mm above the scale. Project its soft shadow
        // from the same pivot and direction as the moving mesh.
        vec2 delta = 1000.*(point.yz-pointer.xy) + vec2(1.5*lightDir.y, 2.);
        float along = clamp(dot(delta,pointer.zw),-8.,31.);
        float d = length(delta-along*pointer.zw);
        float shadow = min(smoothstep(.4,3.,d),smoothstep(3.,6.,length(delta)));
        seal *= .57+.43*shadow;
    }

    // Dark filters over the LED modules admit a little spill from the
    // neighbouring illuminated segments. Unlit LCD segments stay passive.
    if (emissive[i] > .5) {
        vec2 pitch = 1.45 / vec2(textureSize(legends, 0));
        vec3 spill = texture(legends, uv+pitch).rgb + texture(legends, uv-pitch).rgb
                   + texture(legends, uv+vec2(pitch.x,-pitch.y)).rgb
                   + texture(legends, uv+vec2(-pitch.x,pitch.y)).rgb;
        ink += .042*max(spill-vec3(.55,.34,.28),vec3(0.));
    }
    // Reflect the bright opening above the driver's shoulder. A domed
    // cover rolls the reflection around the rim of the gauge.
    vec3 normal = normalize(vec3(-1., 0., .22) + vec3(0.,q.x,-q.y)*(dial ? .125 : .018));
    vec3 ray = reflect(-view,normal);
    float horizon = ray.z + .40*ray.y - .35*ray.y*ray.y + .055;
    float sky = smoothstep(-.045,.058,horizon);
    float streak = 1.-smoothstep(.0,.027,abs(horizon+.015));
    float specular = pow(max(dot(ray,lightDir),0.), 30.);
    float reflection = .009 + .10*sky + .035*streak + .10*specular*beam;
    // LCDs reflect available light. Only the filter on an LED panel darkens.
    float light = mix((.68+.32*brightness)*(.78+.29*beam), .98, emissive[i]);
    return ink * light * seal + vec3(.76,.88,1.) * reflection * brightness;
}

void main() {
    vec3 n = normalize(axis);
    vec3 v = normalize(eye-point);
    if (dot(n,v) < 0.) n = -n;
    float edge = pow(1.-clamp(dot(n,v), 0., 1.), 3.);
    vec3 sky = vec3(.69, .82, 1.);
    float light = .67 + .33 * brightness;
    vec3 l = normalize(sun);
    // Special materials follow dashboard_1989_mesh. The real glass and
    // printed legends have independent surfaces and texture coordinates.
    int material = int(-finish);
    if (material == 6) {
        vec3 glass = texture(rear, tint.xy).rgb;
        // Shadow of the inset rubber seal, in mm from the glass edge.
        vec2 uv = vec2((tint.x - (point.y < 0. ? .428 : 0.)) / .572, tint.y);
        vec2 gap = min(uv, 1.-uv) * vec2(115.,46.);
        float seal = .63 + .37*smoothstep(0.,1.8,min(gap.x,gap.y));
        pixel = vec4(mix(glass, sky, .13+.08*(1.-tint.y))*seal, 1.);
        return;
    }
    if (material == 16) {
        // Clear acrylic. A narrow polished bevel catches the sky above
        // the darker cut edge. Filter both bands at the current pixel size.
        float d = tint.x;
        float aa = clamp(fwidth(d), .35, 1.6);
        float lip = 1.-smoothstep(1.4-aa*.5,1.4+aa*.5,d);
        float bevel = 1.-smoothstep(.1,.48+aa*.45,abs(d-.38));
        float base = 1.-smoothstep(4.,13.,tint.y);
        float side = pow(abs(tint.z), 4.);
        float sunlit = directSun * abs(dot(n,l));
        vec3 film = mix(vec3(.12,.19,.23), sky, .14+.35*edge+.12*side);
        vec3 rim = mix(vec3(.085,.14,.17), sky+.15, bevel*(.54+.43*sunlit));
        float opacity = .078+.08*edge+.045*side+.07*base;
        pixel = vec4(mix(film,rim,lip)*light, mix(opacity,.65,lip));
        return;
    }
    float lit = visibility(n,l);
    float lambert = max(dot(n,l),0.);
    float beam = footwell ? 1. : lit*directSun;
    float faceLight = beam*smoothstep(.0,.55,lambert);
    if (material == 4 || material == 5 || material == 15) {
        vec2 uv = tint.xy / vec2(textureSize(legends, 0));
        vec3 ink = texture(legends, uv).rgb;
        if (material == 5) {
            if (ink.r < .1) discard;
            pixel = vec4(ink * light * (.71+.32*faceLight), 1.);
        } else if (material == 15) {
            float diffuse = .71 + .5*lambert*beam;
            float sheen = .045*pow(max(dot(reflect(-v,n),l),0.), 7.)*beam;
            pixel = vec4((ink*diffuse + sheen*sky)*light, 1.);
        } else if (abs(tint.z) > .5) {
            pixel = vec4(instrumentGlass(uv,ink,v,l,faceLight), 1.);
        } else {
            // A soft shadow from the top of the sunken rubber seal.
            float shade = .83 + .17*smoothstep(41., 51., tint.y);
            pixel = vec4(ink * shade * (.8+.2*brightness)*(.78+.29*faceLight) + sky * .025, 1.);
        }
        return;
    }
    vec3 base = tint;
    float gloss = max(0., finish);
    float highlight = max(dot(reflect(-l,n), v), 0.);
    if (material >= 7 && material <= 9) {
        float activeLamp = lamps[material-7];
        // Coloured moulded lens over an incandescent bulb. The fluting
        // stays on the lens while the sky glint follows the driver's eye.
        float radius = length(n.yz);
        float flute = .5+.5*cos(radius*36.);
        float lens = max(dot(n,v),0.);
        float bulb = pow(max(-n.x,0.), 3.);
        vec3 colour = base*(.105 + .15*bulb + .05*flute);
        colour += activeLamp*(base*(.54+.41*bulb+.11*flute)+vec3(.56,.50,.29)*bulb*bulb);
        vec3 ray = reflect(-v,n);
        colour += sky * (.13*smoothstep(.4,.9,ray.z) + .1*edge);
        colour += .62*pow(highlight, 32.)*beam + .18*pow(lens, 48.);
        pixel = vec4(colour, 1.);
        return;
    }
    // Sample in part space so the grain follows the hand or wheel. The
    // detail map's mip chain filters the fibres down to their mean tone.
    vec2 uv = local.yz + local.x*vec2(.61,.77);
    vec3 ray = reflect(-v,n);
    float horizon = smoothstep(-.13,.48,ray.z);
    float rim = pow(1.-clamp(dot(n,v),0.,1.), 1.7);
    float sheen = 0.;
    float coat = 0.;
    if (material == 1) {
        vec2 sheet = footwell ? vec2(point.x,point.y+point.z) : point.yz;
        vec2 bias = vec2(sheet.x+sheet.y, sheet.x-sheet.y);
        float weave = texture(materialDetail,bias*12.).a-.5;
        float thread = .55 + .45*abs(l.y-l.z);
        base *= .65 + weave*thread;
        base *= .58 + .42*smoothstep(.108,.145,abs(point.y));
        coat = .025 + .043*horizon;
        gloss = .24;
    } else if (material == 2 || material == 3) {
        base = material == 2 ? paint : trim;
        // Pigmented fibreglass under a smooth reflective clear coat.
        float peel = texture(materialDetail,uv*8.).r-.5;
        base *= .98 + .035*peel;
        coat = .025 + .18*smoothstep(.08,.26,ray.z+.05*peel);
        gloss = .73;
    } else if (material == 13) {
        // Longitudinal ribs with a compressed lip at both ends of the knit.
        float rib = .5 + .5*cos(atan(local.y,local.z)*42.);
        base = vec3(.13,.14,.19) * (.7+.50*rib+.37*pow(rib,6.));
    } else if (material == 14) {
        vec2 patchUV = vec2(atan(local.y,local.z) * .78, -(local.x+.024)*96.) + .5;
        vec2 at = vec2(sigma ? 0. : 112., 0.) + clamp(patchUV,0.,1.)*vec2(108.,36.);
        vec3 ink = texture(legends, at / vec2(textureSize(legends,0))).rgb;
        base = vec3(.095,.105,.16) + .85*ink;
    } else if (material >= 10) {
        base = material == 10 ? suit : material == 11 ? piping : gloveBack(local);
        gloss = .08;
    }
    if (material >= 10 || (finish >= .09 && finish < .13)) {
        vec4 grain = fibres(local*19.,localNormal)-.5;
        if (material == 12 || abs(finish-.095)<.002) {
            // Grained palm and finger leather has a broad, low highlight.
            base *= 1.+.31*grain.g;
            sheen = (.04+.04*grain.g)*pow(highlight, 7.)*beam+.067*rim;
        } else if (finish > 0.) {
            // Short suede pile brightens along the grazing edge of the grip.
            base *= .93 + .51*grain.r;
            sheen = (.14+.09*grain.r)*rim + .026*lambert*beam;
        } else {
            // Woven fireproof fabric and knitted cuffs.
            base *= .96+.19*grain.r;
            sheen = .076*rim;
        }
        gloss = .045;
    } else if (material == 0 && gloss > .29 && all(lessThan(abs(base-base.gbr),vec3(.18)))) {
        float brush = texture(materialDetail,uv*14.).b-.5;
        base *= 1.+brush*.19;
        coat = gloss*(.06+.14*smoothstep(.05,.35,ray.z+.15*brush));
    }
    // Only direct light is blocked by the moving geometry. Indirect light
    // from the sky and the cockpit lining keeps the dark materials legible.
    vec3 daylight = mix(vec3(1.13,.97,.82),vec3(1.,.985,.965),brightness);
    float ambient = .59 + .15*n.z + (footwell ? 0. : .15*(1.-directSun));
    vec3 colour = base * (ambient + daylight*(.61*lambert*beam));
    colour += sky * (horizon*(.012+.085*gloss) + edge*.052 + sheen + coat*(.26+rim));
    colour += daylight*gloss*beam*(.40*pow(highlight, 19.)+.57*pow(highlight, 108.));
    // A soft shoulder retains texture in bright cloth and paint.
    vec3 peak = max(colour-.81, vec3(0.));
    colour = min(colour,vec3(.81)) + .19*peak/(.19+peak);
    if (footwell) {
        // Diffuse light through the cockpit opening. Shade the heel tray
        // and pedal faces underneath the moving shoes.
        vec3 d = min(abs(point-leftFoot), abs(point-rightFoot));
        float under = 1.-smoothstep(.094,.145,point.z);
        float behind = smoothstep(.98,1.08,point.x);
        float shadow = 1.-smoothstep(.035,.10,d.y);
        float occlusion = shadow * max(under*(1.-smoothstep(.05,.17,d.x)), behind);
        if (material >= 10 || (finish > .09 && finish < .13)) occlusion *= .18;
        float side = smoothstep(.145,.24,abs(point.y));
        colour *= (1.-.62*occlusion) * (1.-.36*side);
        colour *= .59+.41*smoothstep(.085,.26,point.z);
    }
    pixel = vec4(colour*light, 1.);
}
"""


class Dashboard:
    def __init__(self, gpu):
        self.gpu = gpu
        keep, ctx = gpu._keep, gpu.ctx
        self.program = keep(ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT))
        self.program["legends"].value = 0
        self.program["rear"].value = 1
        self.program["cockpitDepth"].value = 2
        # Leave units 3 and 4 intact for the road coverage and wet film
        # sampled by the heat shimmer pass after the cockpit.
        self.program["sceneryDepth"].value = 6
        self.program["materialDetail"].value = 7
        side = round(768 * gpu.quality.scale)
        self.shadow, self.shadow_target = gpu._map((side, side))
        self.shadow.filter = (gpu.gl.LINEAR, gpu.gl.LINEAR)
        self.detail = material_texture(gpu)

        def bind(buf):
            layout = (buf, "3f 3f 3f 1f", "position", "normal", "colour", "polish")
            colour = keep(ctx.vertex_array(self.program, [layout]))
            depth = keep(ctx.vertex_array(gpu.depth, [(buf, "3f 28x", "position")]))
            return colour, depth

        def upload(vertices):
            return bind(keep(ctx.buffer(vertices)))

        self._upload = upload
        self.fixed = upload(dashboard_mesh())
        self.needle = upload(needle_mesh())
        self.wheel = upload(wheel_mesh())
        self._panels = {"": (self.fixed, self.wheel)}
        self._screens = {}
        self.lever = upload(lever_mesh())
        self.closed = glove_mesh()
        self.glove = upload(self.closed)
        # The relaxed hand and the grip on the spherical knob share the
        # wheel glove's topology. Only the moving right glove needs an upload.
        self.release = glove_mesh(opened=True) - self.closed
        self.knob = glove_mesh(knob=True) - self.closed
        self.on_lever = upload(self.closed + self.knob)
        self.fingers = keep(ctx.buffer(reserve=self.closed.nbytes, dynamic=True))
        self.moving = bind(self.fingers)
        self.sleeve = upload(sleeve_mesh())
        self.footwell = None
        # On a paddle car the palms remain planted. Give each pair of
        # fingertips its own buffer so opposite pulls can overlap.
        self.mount = upload(paddle_mount_mesh())
        paddle_glove = glove_mesh(paddles=True)
        self.grip = upload(paddle_glove)
        self.paddle_grip = PaddleGrip()
        self.resting = upload(self.paddle_grip.wrapped)
        paddle_rest = np.vstack((paddle_glove, self.paddle_grip.wrapped.reshape(-1, 10)))
        self.tearoff_grips = {
            False: TearoffGrip(self.closed, False),
            True: TearoffGrip(paddle_rest, True),
        }
        self.tearoff_buffer = keep(ctx.buffer(reserve=paddle_rest.nbytes, dynamic=True))
        self.tearoff_glove = bind(self.tearoff_buffer)
        self.paddles = {}
        for side in (-1, 1):
            buf = keep(ctx.buffer(reserve=self.paddle_grip.wrapped.nbytes, dynamic=True))
            self.paddles[side] = upload(paddle_mesh(side)), buf, bind(buf)
        if not pg.font.get_init():
            pg.font.init()
        self.sheet = pg.Surface((SIZE[0], ATLAS_TOP))
        for x, badge in ((54, "WREN"), (166, "DF 89")):
            text(self.sheet, badge, x, 18, 32, "code", WHITE, "center", spacing=2)
        self.texture = keep(ctx.texture((SIZE[0], ATLAS_TOP + SIZE[1]), 3))
        self.previous = None
        for i, (_, caption, _) in enumerate(LAMPS):
            text(self.sheet, caption, i * 54 + 27, 194, 16, "code", WHITE, "center", spacing=1)
        for i, caption in enumerate(SWITCHES):
            text(self.sheet, caption, i * 48 + 24, 218, 16, "code", WHITE, "center", spacing=1, max_w=46)
        self._write(self.sheet, 0)

    def _write(self, surface, top):
        self.texture.write(pg.image.tobytes(surface, "RGB"), viewport=(0, top, *surface.get_size()))

    def _display(self, data):
        if self.previous == data:
            return
        if self.previous is None or self.previous.chassis != data.chassis:
            if data.chassis not in self._panels:
                self._panels[data.chassis] = (
                    self._upload(dashboard_mesh(data.chassis)),
                    self._upload(wheel_mesh(data.chassis)),
                )
            self.fixed, self.wheel = self._panels[data.chassis]
            if data.chassis:
                # Each pane has its own origin and seal, even on stacked
                # displays. Upload these only when changing constructor.
                openings = np.zeros((3, 4), dtype="f4")
                luminous = np.zeros(3, dtype="f4")
                for i, window in enumerate(PANELS[data.chassis].windows):
                    x, y, w, h = window.rect
                    openings[i] = x + w / 2, ATLAS_TOP + y + h / 2, w / 2, h / 2
                    luminous[i] = window.glass in (AMBER, RED) or window.tach == "arc"
                self.program["apertures"].write(openings)
                self.program["emissive"].write(luminous)
        if data.chassis:
            self._write(panel_surface(data, hardware=False), ATLAS_TOP)
            self.previous = data
            return
        if self.previous is None or self.previous.chassis or self.previous.code != data.code:
            self.sheet.fill("black", (166, 184, 144, 20))
            text(self.sheet, f"DF 89  /  {data.code}", 238, 194, 16, "code", WHITE, "center", spacing=2)
        # Only the LCD pixels are shared with the external-camera panel.
        self.sheet.blit(_face(data.code, data.redline), (31, 41), (31, 41, 286, 104))
        lcd(self.sheet, data)
        self._write(self.sheet, 0)
        self.previous = data

    def _depth_pass(self, camera, parts):
        program = self.gpu.depth
        program["camera"].write(camera)
        for (_, depth), model in parts:
            program["model"].write(model)
            depth.render()

    def _cast_shadows(self, view, sun, parts):
        # Use the exact steering, shift and finger poses about to be drawn.
        # The world car map spans tens of metres and only contains the
        # exterior driver, so it cannot resolve a fingertip on the rim.
        gpu = self.gpu
        camera = _uniform(light_camera(sun))
        target = gpu.ctx.fbo
        previous = gpu.ctx.viewport
        try:
            self.shadow_target.use()
            self.shadow_target.clear(depth=1)
            self._depth_pass(camera, parts)
        finally:
            target.use()
            gpu.ctx.viewport = previous
        self.program["cockpitLight"].write(camera)
        # Scenery is in world coordinates. Map the cockpit through the same
        # sprung chassis as the driver's eye, including heave, pitch and roll.
        static = getattr(gpu, "static_light", None)
        self.program["scenery"].value = static is not None
        if static is not None:
            light = np.frombuffer(static, dtype="f4").reshape(4, 4).T
            self.program["sceneryLight"].write(_uniform(light @ view.chassis_model))

    def _clear_silhouette(self, camera, parts):
        # The world near plane slices through the external car. Clear those
        # samples only under the cockpit, retaining road depth for heat and focus.
        gpu = self.gpu
        target = gpu.ctx.fbo
        far = camera.copy()
        far[2] = far[3]
        target.color_mask = (False,) * 4
        gpu.ctx.depth_func = "1"
        try:
            target.use()
            self._depth_pass(_uniform(far), parts)
        finally:
            gpu.ctx.depth_func = "<"
            target.color_mask = (True,) * 4
            target.use()

    def draw(self, view, direction, brightness, clouds=0.0):
        gpu, program = self.gpu, self.program
        self._display(view.panel[0])
        self.texture.use(0)
        gpu.rear_image.use(1)
        self.shadow.use(2)
        getattr(gpu, "static", self.shadow).use(6)
        self.detail.use(7)
        gpu.ctx.enable_only(gpu.gl.DEPTH_TEST)
        program["suit"].value = tuple(c / 255 for c in view.suit[0])
        program["piping"].value = tuple(c / 255 for c in view.suit[1])
        program["brightness"].value = brightness
        program["directSun"].value = 1.0 - clouds
        program["footwell"].value = False
        if view.pedal_camera != 2:
            self._driver(view, direction, clouds)
        if view.pedal_camera:
            from .pedal_camera import PedalCamera

            if self.footwell is None:
                self.footwell = PedalCamera(gpu, program)
            self.footwell.draw(view)

    def _driver(self, view, direction, clouds):
        gpu, program = self.gpu, self.program
        data, (paint, trim) = view.panel
        rim = getattr(view, "rim_degrees", None)
        angle = view.steering * STEERING_RATIO if rim is None else np.deg2rad(rim)
        wheel = _uniform(view.column @ rotation(x=-angle))
        parts = [(self.fixed, gpu.identity), (self.wheel, wheel)]
        pointer = needle_transform(data.chassis, data.rpm)
        if pointer is not None:
            program["pointer"].value = (*pointer[1:3, 3], *pointer[1:3, 1])
            parts.append((self.needle, _uniform(pointer)))
        if view.manual_lever:
            parts.append((self.lever, _uniform(lever_transform(view.shift_throw))))
        if view.paddles:
            parts.append((self.mount, _uniform(view.column)))
        tearoff = getattr(view, "tearoff", 0.0)
        for side, pull, extend in zip((-1, 1), view.paddle_pull, view.paddle_reach, strict=True):
            reach = view.shift_reach if side == 1 else 0.0
            tearing = side == -1 and 0 < tearoff < 1
            gesture = getattr(view, "gesture", None) if side == -1 and not tearing else None
            hand, forearm = arm_pose(
                view.column, angle, side, reach, view.shift_throw,
                paddles=view.paddles, chassis=data.chassis,
                tearoff=tearoff if tearing else 0.0, cabin=view.cabin, gesture=gesture,
            )
            grip = _uniform(hand)
            glove = self.glove
            if view.paddles:
                blade, buf, moving = self.paddles[side]
                hinge = paddle_transform(view.column, side, pull)
                parts.append((blade, _uniform(hinge)))
                if not (tearing or gesture):
                    if pull or extend:
                        flex = paddle_flex(hand, hinge)
                        buf.write(self.paddle_grip.vertices(1.0 if pull else extend, flex))
                    parts.append((moving if pull or extend else self.resting, grip))
                    glove = self.grip
            elif reach == 1:
                glove = self.on_lever
            elif reach:
                self.fingers.write(shift_grip(reach, self.closed, self.release, self.knob))
                glove = self.moving
            if tearing or gesture:
                fingers = self.tearoff_grips[view.paddles]
                if tearing:
                    vertices = fingers.vertices(tearoff)
                else:
                    opening = 0.0 if gesture.kind == "victory" else gesture.weight
                    vertices = fingers.released(opening)
                self.tearoff_buffer.write(vertices)
                glove = self.tearoff_glove
            parts.extend(((glove, grip), (self.sleeve, _uniform(forearm))))
        sun = view.chassis_axes.T @ direction
        if clouds < 1:
            self._cast_shadows(view, sun, parts)
        self._clear_silhouette(view.cabin, parts)
        program["camera"].write(_uniform(view.cabin))
        rays = view.cabin[[0, 1, 3]]
        program["eye"].value = tuple(np.linalg.solve(rays[:, :3], -rays[:, 3]))
        program["sun"].value = tuple(sun)
        program["paint"].value = tuple(c / 255 for c in paint)
        program["trim"].value = tuple(c / 255 for c in trim)
        program["sigma"].value = view.sigma_suit
        program["lamps"].value = data.lamps
        if data.chassis:
            height = windscreen_height(data.chassis)
            if height not in self._screens:
                self._screens[height] = self._upload(windscreen_mesh(height))[0]
            # The road and cockpit have different near planes. Blend over the
            # world without clearing its depth, then draw the opaque fittings.
            program["model"].write(gpu.identity)
            gpu.ctx.enable_only(gpu.gl.BLEND)
            try:
                self._screens[height].render()
            finally:
                gpu.ctx.enable_only(gpu.gl.DEPTH_TEST)
        for (colour, _), model in parts:
            program["model"].write(model)
            colour.render()
