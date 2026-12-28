"""Visible consequences of existing GP health and service records.

These objects live on the GPU side of the pipe. Damage variants reuse the
chassis buffer. Cosmetic effects depend on the race clock, never wall time.
"""

from math import cos, sin

import numpy as np

from .car_mesh import (
    body_mesh,
    gp_arm,
    gp_left_arm_offset,
    suspension_mesh,
    wheel_mesh,
    wing_mesh,
    wing_start,
)
from .driver_1989_mesh import (
    SIGMA_NUMBER,
    STEERING_RATIO,
    driver_helmet,
    fit_gp_wheel,
    gp_paddle_arms,
    gp_tearoff_arm,
    gp_wheel_local,
    helmet_pose,
    paddle_fingers,
    sigma_helmet,
    sigma_visor,
    steering_mesh,
    steering_paddles,
    wheel_turn,
)
from .incidents import COOLANT
from .scene3d import WHEEL_NAMES, loaded_wheels, loose_wheel_transform, transforms
from .tyre_flex import pack_flex
from .vehicle import Car
from .visor_hand import DF89_TAB, GP_TAB, SIGMA_TAB, tearoff_contact
from .wheel_1989_mesh import rim_for
from .wheel_loss import active, motion_age

_PADDLES_REST = ((0.0, 0.0), (0.0, 0.0))


def _dented(base, front, rear, detached=()):
    """Fold panels on the affected side, keeping the cockpit and numbers intact."""
    result = base.copy()
    x, y, z = result[:, :3].T
    for forward, damage in ((True, front), (False, rear)):
        if not damage:
            continue
        sign = -1 if damage < 0 else 1
        strength = abs(damage) * 0.5
        # Taper the distortion to zero before the driver's bulkhead.
        along = (x - 1.42) if forward else (-1.03 - x)
        end = np.clip(along + 0.12, 0, 1)
        edge = np.clip((y * sign + 0.23) * 2.1, 0, 1)
        fold = end * edge * strength
        crease = np.sin(y * 41 + x * 18)
        x += (-1 if forward else 1) * fold * (0.18 + crease * 0.039)
        y -= sign * fold * 0.102
        z += fold * ((0.21 if forward else -0.12 - 0.17 * np.clip(z - 0.39, 0, 1)) + crease * 0.035)
        # Exposed alloy and dirt across the same moving vertices. Neither
        # unrelated team liveries nor other axles share these changes.
        scrape = (fold > 0.061) & (z > 0.18) & ((np.abs(y) > 0.105) | (z > 0.45))
        result[scrape, 6:9] = (0.31, 0.32, 0.29)
        result[scrape & (crease < -0.47), 6:9] = (0.08, 0.09, 0.095)
        result[scrape & (crease > 0.43), 6:9] = (0.91, 0.84, 0.68)
        result[scrape, 9] = 0.25
    for part in detached:
        direction = 1 if part == "Front" else -1
        cut = 1.64 if part == "Front" else 1.45
        exposed = direction * base[:, 0] > cut
        # Fold loose outer triangles back at the broken panel edge. Vertex
        # offsets for the animated cockpit and paddles stay the same.
        x[exposed] = direction * (cut + 0.025 * np.sin(27 * y[exposed]))
        y[exposed] *= 0.56
        z[exposed] = 0.21 + 0.25 * z[exposed]
        result[exposed, 6:9] = (0.34, 0.35, 0.33)
    return result


def wing_piece(block, front, severity):
    """Isolate a complete assembly, including its stays, plates and transfers."""
    piece = block[(block[:, 0] > 0) == front]
    if abs(severity) == 3:
        # Collapse only these triangles. Buffer size and cockpit offsets stay fixed.
        piece[:, :3] = 0
    elif severity:
        x, y, z = piece[:, :3].T
        sign = -1 if severity < 0 else 1
        outboard = np.clip((sign * y / abs(y).max() - 0.36) / 0.64, 0, 1)
        fold = outboard ** 2 * abs(severity) * 0.5
        crease = np.sin(y * 57 + x * 26)
        x += (-1 if front else 1) * fold * (0.112 + 0.017 * crease)
        y -= sign * 0.092 * fold
        z += (0.215 if front else -0.19) * fold
        piece[(fold > 0.24) & (crease > 0.18), 6:10] = (0.55, 0.53, 0.49, 0.17)
    return piece


def _damaged_body(base, p, paint, paddles):
    result = _dented(base, p.front, p.rear, p.detached)
    if p.wing.fitted:
        # A suspension or body-panel job must leave both wing assemblies alone.
        start = wing_start(p, paint, paddles)
        block = wing_mesh(p.number, paint, p.wing, p.sponsors)
        target = result[start:start + len(block)]
        for front, level in ((True, p.front_wing), (False, p.rear_wing)):
            if (p.wing.front if front else p.wing.rear):
                target[(block[:, 0] > 0) == front] = wing_piece(block, front, level)
    return result


def _body_vertices(key, p, paddles, cache=None):
    if cache and p.vintage and not p.vacant:
        base = cache.array(f"car-{p.number}", lambda: body_mesh(*key, separate_head=True))
    else:
        options = {}
        if paddles and not p.vintage:
            options["paddles"] = True
        if any(p.sponsors) and not p.vintage:
            options["sponsors"] = p.sponsors
        base = body_mesh(*key, separate_head=True, **options)
    if not paddles:
        return base
    blades = tuple(blade.rest for blade in steering_paddles())
    if not p.vintage:
        blades = (*gp_paddle_arms(), *(fit_gp_wheel(blade) for blade in blades))
    return np.concatenate((base, *blades))


def _paddle_regions(p, body_size):
    from .car_1989_mesh import shift_arm

    blades = steering_paddles()
    fingers = paddle_fingers(p.number if p.vintage else None)
    arm_size = shift_arm(p.number).rest.nbytes if p.vintage else gp_paddle_arms()[0].nbytes
    # The two arms precede the two blades. Each arm ends with its moving fingers.
    blade_start = body_size - sum(blade.rest.nbytes for blade in blades)
    arm_end = blade_start - arm_size
    for blade, curl in zip(blades, fingers, strict=True):
        yield blade, curl, blade_start, arm_end - curl.rest.nbytes
        blade_start += blade.rest.nbytes
        arm_end += arm_size


def _move_paddles(buf, p, motion, previous, *, left_busy, returned):
    regions = zip(_paddle_regions(p, buf.size), motion, previous, strict=True)
    for hand, (region, (reach, pull), (old_reach, old_pull)) in enumerate(regions):
        blade, fingers, blade_offset, finger_offset = region
        if pull != old_pull:
            vertices = blade.vertices(pull)
            buf.write(vertices if p.vintage else fit_gp_wheel(vertices), offset=blade_offset)
        if hand == 0 and left_busy:
            continue
        if reach != old_reach or pull != old_pull or (hand == 0 and returned and reach):
            vertices = fingers.vertices(reach, pull)
            buf.write(vertices if p.vintage else fit_gp_wheel(vertices), offset=finger_offset)


def _move_left_arm(buf, p, paint, paddles, phase, contact, gesture):
    if p.vintage:
        from .car_1989_mesh import tearoff_arm

        arm = tearoff_arm(p.number)
        vertices = arm.vertices(phase, contact, gesture=gesture)
    elif paddles:
        arm = gp_tearoff_arm()
        if phase:
            contact = gp_wheel_local(contact)
        vertices = (
            fit_gp_wheel(arm.vertices(phase, contact, gesture=gesture))
            if phase or gesture else gp_paddle_arms()[0]
        )
    else:
        arm = gp_arm(-1)
        vertices = arm.vertices(phase, contact, gesture=gesture)
        buf.write(vertices, offset=gp_left_arm_offset(p.number, paint))
        return
    blades = sum(blade.rest.nbytes for blade in steering_paddles()) if paddles else 0
    buf.write(vertices, offset=buf.size - 2 * arm.rest.nbytes - blades)


def _wheel(gpu, number, rim, front, wet, punctured=False, hot=False, servicing=False):
    if rim is None and not (wet or punctured or hot):
        return gpu.wheels[0 if front else 1]
    tyre = front, wet, punctured, hot
    key = "wheel", rim, tyre, servicing
    if key not in gpu.bodies:
        vertices = wheel_mesh(*tyre, vintage=rim is not None, number=number, servicing=servicing)
        gpu.bodies[key] = gpu._mesh(vertices)
        if hasattr(gpu, "wheel_draws"):
            gpu.wheel_draws.add(id(gpu.bodies[key]))
    return gpu.bodies[key]


def loose_wheels(gpu, poses, conditions, elapsed):
    """World objects remain on track even after their cars leave the camera field."""
    events = getattr(conditions, "loose_wheels", ()) or (
        (p.number, p.vintage, p.wheel_loss) for p in poses if p.wheel_loss
    )
    for number, vintage, loss in events:
        if active(loss, elapsed):
            age = motion_age(loss, elapsed)
            corner = WHEEL_NAMES.index(loss.corner)
            rim = rim_for(number) if vintage else None
            mesh = _wheel(gpu, number, rim, corner < 2, loss.wet)
            model = loose_wheel_transform(loss, age, vintage, gpu.terrain)
            yield mesh, model, number, vintage, corner


def parts(gpu, p, paint, *, servicing=False, onboard=False):
    """Yield the body, fitted wheels, driver parts including the head, then suspension."""
    if getattr(p, "pigment", ()) and not p.vintage:
        paint = p.pigment
    key = (p.number, paint, p.wing)
    if p.vacant:
        key += (p.skirt, True)
    elif p.skirt:
        key += (p.skirt,)
    paddles = p.paddles and not p.vacant and (not p.vintage or p.number != SIGMA_NUMBER)
    body_key = ("paddles", *key) if paddles else key
    if any(p.sponsors) and not p.vintage:
        body_key = ("sponsors", p.sponsors, *body_key)
    if body_key not in gpu.bodies:
        base = _body_vertices(key, p, paddles, getattr(gpu, "grid_cache", None))
        body, shadow, buf = gpu._mesh(base, dynamic=True)
        gpu.bodies[body_key] = ((body, shadow), buf, (0, 0, (), 0, 0), None)
        if isinstance(getattr(gpu, "body_numbers", None), dict):
            gpu.body_numbers[id(gpu.bodies[body_key][0])] = p.number
    mesh, buf, old, previous = gpu.bodies[body_key]
    damage = p.front, p.rear, p.detached, p.front_wing, p.rear_wing
    if damage != old:
        base = _body_vertices(key, p, paddles)
        buf.write(_damaged_body(base, p, paint, paddles) if any(damage) else base)
        previous = None  # The full upload resets the cockpit to its rest pose.
        gpu.bodies[body_key] = (mesh, buf, damage, previous)
    previous = previous or (_PADDLES_REST, None, None)
    old_paddles, old_shift, old_left = previous
    motion, shift = _PADDLES_REST, None
    sigma = p.vintage and p.number == SIGMA_NUMBER
    head = None if p.vacant else helmet_pose(p)
    # The peeling strip is animated in helmet space. Transform the whole
    # pull, including its direction, before solving the arm in chassis space.
    tab = SIGMA_TAB if sigma else DF89_TAB if p.vintage else GP_TAB
    contact = tab
    if p.tearoff:
        contact = head[:3, :3] @ tearoff_contact(tab, p.tearoff) + head[:3, 3]
    gesture = p.gesture if not (p.vacant or p.tearoff) else None
    left = gesture
    if sigma:
        left = None
    elif p.tearoff:
        left = p.tearoff, tuple(contact)
    if left != old_left:
        _move_left_arm(buf, p, paint, paddles, p.tearoff, contact, gesture)
    if paddles:
        motion = tuple(
            (1.0 if pull else reach, pull)
            for reach, pull in zip(p.paddle_reach, p.paddle_pull, strict=True)
        )
        returned = bool(old_left and not left)
        if motion != old_paddles or (returned and motion[0][0]):
            _move_paddles(buf, p, motion, old_paddles, left_busy=bool(left), returned=returned)
    elif p.vintage and not (sigma or p.vacant):
        shift = (p.shift_reach, p.shift_throw) if p.shift_reach else None
        if shift != old_shift:
            from .car_1989_mesh import shift_arm

            arm = shift_arm(p.number)
            vertices = arm.vertices(*shift) if shift else arm.rest
            buf.write(vertices, offset=buf.size - arm.rest.nbytes)
    if (motion, shift, left) != previous:
        gpu.bodies[body_key] = (mesh, buf, damage, (motion, shift, left))
    vintage = p.vintage
    servicing = servicing and vintage
    wheel_angles = ()
    if vintage and not servicing and p.wheel_spin_offsets:
        wheel_angles = tuple(p.wheel_spin + offset for offset in p.wheel_spin_offsets)
    body, *axles = transforms(p, wheel_angles=wheel_angles)
    loaded_wheels(p, axles, wheel_angles=wheel_angles)
    # Sample before the pit animation pulls detached wheels off their hubs.
    discs = vintage or p.manual_lever or p.paddles
    gear = suspension_mesh(
        body, axles, p.wheel_spin, vintage=vintage, number=p.number, servicing=servicing,
        brake_glow=(p.brake_glow or (0.0,) * 4) if discs else None,
        wheel_angles=wheel_angles,
    )
    if p.tyre_flex and not servicing:
        pack_flex(axles, p.tyre_flex)
    key = ("suspension", p.number, vintage, servicing, discs)
    if key not in gpu.bodies:
        gpu.bodies[key] = gpu._mesh(gear, dynamic=True)
    else:
        gpu.bodies[key][2].write(gear)
    links = gpu.bodies[key][:2]
    yield mesh, body
    rim = rim_for(p.number) if vintage else None
    missing = p.missing_wheel
    for i, m in enumerate(axles):
        if i == missing:
            continue
        punctured = WHEEL_NAMES[i] == p.puncture
        yield _wheel(gpu, p.number, rim, i < 2, p.wet, punctured, p.brakes, servicing), m
    if sigma and not p.vacant:
        rim = getattr(p, "rim_degrees", None)
        angle = p.steering * STEERING_RATIO if rim is None else np.deg2rad(rim)
        if p.tearoff and p.sigma_helmet:
            driver = gpu.sigma_driver(
                angle, p.speed, p.elapsed, True, tearoff=p.tearoff, tearoff_grip=contact,
            )
        elif gesture:
            driver = gpu.sigma_driver(angle, p.speed, p.elapsed, p.sigma_helmet, gesture=gesture)
        elif p.shift_reach:
            driver = gpu.sigma_driver(
                angle, p.speed, p.elapsed, p.sigma_helmet,
                shift_reach=p.shift_reach, shift_throw=p.shift_throw,
            )
        else:
            driver = gpu.sigma_driver(angle, p.speed, p.elapsed, p.sigma_helmet)
        if not onboard:
            yield driver, body
        if "steering" not in gpu.bodies:
            gpu.bodies["steering"] = gpu._mesh(steering_mesh())
        yield gpu.bodies["steering"], body @ wheel_turn(angle)
        if p.sigma_helmet and not onboard:
            if "sigma helmet" not in gpu.bodies:
                gpu.bodies["sigma helmet"] = gpu._mesh(sigma_helmet())
                gpu.bodies["sigma visor"] = gpu._mesh(sigma_visor())[0]
            head = body @ head
            yield gpu.bodies["sigma helmet"], head
            yield gpu.sigma.face, head
        elif not onboard:
            yield gpu.sigma.head, body @ head
    elif not (p.vacant or onboard):
        key = ("helmet", vintage, p.number)
        if key not in gpu.bodies:
            gpu.bodies[key] = gpu._mesh(driver_helmet(p.number, vintage))
        yield gpu.bodies[key], body @ head
    yield links, body


_VERTEX = """
#version 330
uniform mat4 camera;
in vec3 position;
in vec3 detail;
in vec4 tint;
out vec3 material;
out vec4 paint;
void main() {
    gl_Position = camera * vec4(position,1);
    material = detail;
    paint = tint;
}
"""

_FRAGMENT = """
#version 330
in vec3 material;
in vec4 paint;
out vec4 pixel;
float hash(vec2 p) {
    vec3 h = fract(p.xyx * vec3(.1031,.1030,.0973));
    h += dot(h,h.yzx+33.33);
    return fract((h.x+h.y)*h.z);
}
float noise(vec2 p) {
    vec2 i = floor(p), t = fract(p);
    t = t*t*(3.-2.*t);
    return mix(mix(hash(i),hash(i+vec2(1,0)),t.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),t.x),t.y);
}
void main() {
    vec2 p = material.xy;
    float r2 = dot(p,p);
    pixel = paint;
    if(material.z < .5) {
        // Oil haze. Soft edges, lit upper wisps and a turbulent core.
        vec2 offset = p * 3. + material.z;
        float ripple = noise(offset) + .41*noise(offset*2.) + .26*noise(offset*5.) - .84;
        float falloff = clamp(1.-r2+.27*ripple, 0., 1.);
        pixel.a *= falloff * falloff;
        pixel.rgb *= 1.-.16*p.y + .24*ripple;
    } else if(material.z > 3.5) {
        // Tyre smoke. Break up the perimeter and roll smaller eddies
        // through the core as the hot rubber rises away from the road.
        vec2 q = 2.2*p + vec2(material.z,-.73*material.z);
        vec2 curl = vec2(noise(q),noise(q+13.7))-.5;
        vec2 edge = p + .33*curl;
        float billow = noise(2.2*q+curl) + .43*noise(4.6*q) + .18*noise(9.1*q);
        float density = (1.-smoothstep(.01,.87,dot(edge,edge))) * (1.-smoothstep(.68,1.,r2));
        // Feather the intersection with the tarmac over the lower third of
        // the radius. The three tint channels hold light, clearance and radius.
        pixel.a *= density * (.24 + .80*billow) * smoothstep(0., .33*paint.b, paint.g);
        pixel.rgb = vec3(.89,.90,.91) * paint.r * (.90-.11*p.y + .11*billow);
    } else if(material.z > 1.5) {
        // Oil stain following the actual road elevation. A thin rainbow rim
        // encircles the darker pool; the ring breaks up as the fluid thins.
        float rr = r2 + .18*noise(p*8.) + .12*noise(p*13.) - .15;
        vec3 film = .39+.31*cos(vec3(0.,2.1,4.2)+38.*rr+2.*p.x);
        pixel.rgb += smoothstep(.34,.65,rr) * film * .36;
        pixel.a *= 1.-smoothstep(.69,.78,rr);
    }
}
"""


def _quad(out, a, b, c, d):
    out.extend((a, b, c, a, c, d))


def _spills(out, hazards, elapsed, terrain):
    """Persistent slicks and shards disappear on expiry or collection."""
    for hazard in hazards:
        life = min(1.0, hazard.expires - elapsed)
        if life <= 0:
            continue
        seed = hazard.x * 8.61 + hazard.y
        co, si = cos(seed), sin(seed)

        def at(u, v, offset=0.018, hazard=hazard, co=co, si=si):
            x = hazard.x + (co * u - si * v) * hazard.radius
            y = hazard.y + (si * u + co * v) * hazard.radius
            return x, y, terrain.sample(x, y) + offset

        if hazard.kind == "oil":
            # Split the decal into tiles to avoid floating over a cambered apex.
            colour = (0.12, 0.21, 0.19) if hazard.detail == COOLANT else (0.08, 0.09, 0.115)
            points = [
                (*at(u * 0.5, v * 0.4), u * 0.5, v * 0.5, 2, *colour, 0.89 * life)
                for u in range(-2, 3)
                for v in range(-2, 3)
            ]
            for i in range(20):
                if i % 5 != 4:
                    _quad(out, points[i], points[i + 1], points[i + 6], points[i + 5])
        else:
            if hazard.detail:
                _quad(out, *(
                    (*at(u, v, z), 0, 0, 1, r, g, b, life)
                    for u, v, z, r, g, b in (
                        (-0.45, -0.16, 0.03, 0.27, 0.29, 0.28),
                        (0.26, -0.29, 0.10, 0.78, 0.27, 0.16),
                        (0.42, 0.13, 0.16, 0.57, 0.21, 0.13),
                        (-0.26, 0.25, 0.04, 0.36, 0.38, 0.35),
                    )
                ))
            for j in range(10):
                angle = j * 1.82 + seed
                u, v = j * 0.085 * sin(angle), j * 0.085 * cos(angle)
                length = 0.37 if j == 0 else 0.08 + 0.05 * cos(angle)
                a = (*at(u, v), 0, 0, 1, 0.13, 0.1, 0.08, life)
                b = (*at(u + length, v + 0.03), 0, 0, 1, 0.26, 0.19, 0.16, life)
                c = (
                    *at(u - 0.04, v + 0.09, 0.08),
                    0,
                    0,
                    1,
                    1.0,
                    0.36 if j % 3 else 0.88,
                    0.24 if j % 3 else 0.76,
                    life,
                )
                d = (*at(u - 0.04, v + 0.14), 0, 0, 1, 0.38, 0.36, 0.35, life)
                out.extend((a, b, c, b, c, d))


def _sparks(out, p, terrain):
    """Short orange streaks where the specified rim is grinding on tarmac."""
    fwd_x, fwd_y = cos(p.heading), sin(p.heading)
    side = 1 if p.puncture[1] == "R" else -1
    axle = Car.FRONT if p.puncture[0] == "F" else -Car.REAR
    speed = min(45, abs(p.speed))
    for j in range(12):
        t = (p.elapsed * (5.75 + 0.8 * sin(1.1 * j)) + j * 0.088) % 1.0
        dx = axle - (0.1 + speed * 0.12 * t)
        dy = side * (Car.HALF_TRACK + 0.1 + t * (0.09 + 0.31 * cos(j * 4.7)))
        x, y = p.x + fwd_x * dx - fwd_y * dy, p.y + fwd_y * dx + fwd_x * dy
        z = terrain.sample(x, y) + 0.032 + t * (1 - t) * (0.53 + 0.45 * sin(j * 1.75))
        span = 0.46 * (1 - t) + 0.035
        a = (x + 0.008 * fwd_y, y - 0.008 * fwd_x, z - 0.005, 0, 0, 1, 1, 0.93, 0.69, 1 - t)
        b = (x - 0.008 * fwd_y, y + 0.008 * fwd_x, z + 0.005, 0, 0, 1, 1, 0.89, 0.37, 1 - t)
        c = (x - span * fwd_x, y - span * fwd_y, z + 0.032, 0, 0, 1, 1, 0.36, 0.04, 0.6 * (1 - t))
        out.extend((a, b, c))


def _wake(out, p, view, terrain):
    """Billboards rise from the twin exhausts and curve into the car's wake."""
    c, s = cos(p.heading), sin(p.heading)
    ca, sa = cos(view.angle), sin(view.angle)
    ct, st = cos(view.tilt), sin(view.tilt)
    speed = abs(p.speed)
    length = min(16, 0.49 * speed) + 0.28
    for j in range(40):
        phase = (p.elapsed * 1.44 + j / 40) % 1.0
        dist = length * phase**1.18
        bend = dist * dist * p.yaw_rate / (2 * max(speed, 7))
        drift = (0.04 + 0.061 * dist) * sin(j * 2.73 + phase * 5)
        lateral = (0.33 if j % 2 else -0.33) + drift + bend
        x = p.x - c * (1.71 + dist) - s * lateral
        y = p.y - s * (1.71 + dist) + c * lateral
        z = terrain.sample(x, y) + 0.34 + phase * (1.7 + 0.29 * cos(j * 3.5))
        r = (0.40 + phase * 2.1) * (0.92 + 0.08 * sin(j * 1.57)) * (0.77 + 0.23 * p.smoke)
        # Fade near the chase lens instead of veiling the whole viewport.
        near = 1.0
        if view.mode == 1:
            w = view.matrix[3] @ (x, y, z, 1)
            if w < 0.24:
                continue
            near = min(1.0, (w - 0.24) * 1.65)
        alpha = min(1.0, p.smoke**0.72) * near * (1 - phase) ** 1.6
        colour = (0.19, 0.21, 0.26) if j % 3 == 0 else (0.69, 0.73, 0.79)
        quad = [
            (
                x + r * (ca * u + sa * ct * v),
                y + r * (-sa * u + ca * ct * v),
                z - r * st * v,
                u,
                v,
                -j - phase,
                *colour,
                alpha,
            )
            for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]
        _quad(out, *quad)


def particles(view, poses, conditions, terrain):
    out = []
    emissions = getattr(view, "emissions", {})
    if conditions is not None and conditions.hazards:
        _spills(out, conditions.hazards, conditions.elapsed, terrain)
    if getattr(view, "fragments", ()):
        from .rubber_flight import airborne_rubber

        airborne_rubber(out, view, terrain, view.fragments)
    for p in poses:
        if p.number in emissions:
            from .trails import airborne

            airborne(out, view, p, terrain, emissions[p.number])
        if p.puncture and abs(p.speed) > 6:
            _sparks(out, p, terrain)
        if p.smoke:
            _wake(out, p, view, terrain)
    # Smoke persists even when the originating car has left the shot or
    # is deliberately omitted from the driver's rear-view pass.
    if getattr(view, "lock_smoke", ()):
        from .lockup_1989 import plume

        plume(out, view, terrain, view.lock_smoke, conditions)
    if out:
        return np.asarray(out, dtype="f4")
    return None


class Effects:
    """One dynamic draw for at most 32 hazards, six flats and six plumes."""

    def __init__(self, gpu):
        self.terrain = gpu.terrain
        self.ctx, self.gl = gpu.ctx, gpu.gl
        self.program = gpu._keep(self.ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT))
        self.buffer = gpu._keep(
            self.ctx.buffer(reserve=(32 * 96 + 6 * (36 + 240 + 512)) * 40, dynamic=True)
        )
        self.vao = gpu._keep(
            self.ctx.vertex_array(
                self.program, [(self.buffer, "3f 3f 4f", "position", "detail", "tint")]
            )
        )

    def draw(self, view, poses, conditions):
        vertices = particles(view, poses, conditions, self.terrain)
        if vertices is None:
            return
        self.program["camera"].write(np.ascontiguousarray(view.matrix.T, dtype="f4"))
        # A full DF-89 field can light up its tyres and exhausts together.
        if vertices.nbytes > self.buffer.size:
            self.buffer.orphan(vertices.nbytes)
        self.buffer.write(vertices)
        self.ctx.enable(self.gl.BLEND | self.gl.DEPTH_TEST)
        self.ctx.fbo.depth_mask = False
        self.vao.render(vertices=len(vertices))
        self.ctx.fbo.depth_mask = True
        self.ctx.disable(self.gl.BLEND)
