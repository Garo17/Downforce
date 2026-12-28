"""Compute one gaze and reaction per visible seat before instancing its mesh."""

from math import cos, sin

import numpy as np

from .spectator_events import MAX_MOMENTS, battle_strengths
from .spectator_shader import RANDOM
from .spectators import CARER, CHILD, LAP_CHILD, POSES
from .staff_attention import incidents

# Transform feedback keeps the car search off the much denser body meshes.
# Bearing is measured in each fan's local +Y direction, including mirrored poses.
_VERTEX = (
    """#version 330
in vec4 seat, stance, look;
in vec3 partner; // signed pair phase, local yaw and elevation to partner
out vec3 watch, reaction, pointing;
out vec4 exchange;
uniform int entries, events, reports;
uniform float clock;
uniform vec4 cars[26];     // x, y, cockpit height, race number
uniform vec4 motion[26];   // velocity XY, speed, battle intensity
"""
    + f"""
uniform vec4 moments[{MAX_MOMENTS}];  // x, y, age, signed seed (negative for a crash)
uniform vec4 incidents[{MAX_MOMENTS}]; // x, y, age, severity for garage staff
const int poses = {POSES};
const float child = {float(CHILD)}, lapChild = {float(LAP_CHILD)}, carer = {float(CARER)};
"""
    + RANDOM
    + """
float bearing(vec2 delta, float front) {
    float side = dot(delta, stance.xy) / stance.z;
    return clamp(atan(-side,front), -1.33, 1.33);
}

float gesture(float age, float duration, float ease) {
    return smoothstep(0.,ease,age)*(1.-smoothstep(duration-ease,duration,age));
}

// Race time keeps both sides of an exchange together, even in different
// batches, the mirror, or a photo rendered after the race has moved on.
void familyGlance(bool young, vec3 target, float interrupt) {
    bool paired = partner.x > 0.;
    float phase = paired ? partner.x : 1.+stance.w;
    uint seed = floatBitsToUint(phase);
    float period = 5.3+3.4*fanRandom(seed,1);
    float cycle = clock/period+phase;
    int step = int(floor(cycle));
    float age = fract(cycle)*period - .15 - 1.23*fanRandom(seed ^ 0x33c1u,step);
    float style = fanRandom(seed ^ 0x92d1u,step);
    float duration = .86+.78*fanRandom(seed ^ 0xa51bu,step);
    float side = fanRandom(seed ^ 0x298fu,step) < .5 ? -1. : 1.;
    // A child can point without asking, or look up between cars.
    if (young && style < .78 && target.z > 0.) {
        float reach = target.z*gesture(age,duration,.32)*(1.-interrupt);
        pointing = vec3(target.xy,side*reach);
        watch.xy = mix(watch.xy,target.xy,reach);
        watch.z = max(watch.z,reach);
    }
    if (!paired || style < .24 || style > .91) return;
    float ask = duration*(.59+.35*fanRandom(seed ^ 0x5a31u,step));
    float delay = young ? 0. : .17+.39*fanRandom(seed ^ 0xd097u,step);
    float local = age-ask-delay;
    float hold = .94+.65*fanRandom(seed ^ (young ? 0x8b47u : 0x727fu),step);
    float amount = gesture(local,hold,.29+.11*fanRandom(seed ^ 0x730cu,step));
    if (amount <= 0.) return;
    float yaw = clamp(partner.y,-1.61,1.61);
    float pitch = young ? clamp(partner.z+.06,.21,.54) : clamp(partner.z,-.53,-.14);
    if (look.y == lapChild) {
        // Look back over one shoulder while the adult dips towards that side.
        yaw = side*sign(stance.z)*(1.63+.22*fanRandom(seed ^ 0xf56bu,step));
        pitch = .52+.18*fanRandom(seed ^ 0x34e5u,step);
    } else if (look.y == carer) {
        yaw = side*sign(stance.z)*.32;
        pitch = clamp(partner.z-.13,-.76,-.51);
    }
    if (!young) {
        // Some answer with a quiet glance, others nod once or twice.
        float reply = fanRandom(seed ^ 0x9471u,step);
        float beats = reply > .76 ? 2. : 1.;
        float nod = sin(3.14159*beats*clamp((local-.24)/(hold-.42),0.,1.));
        if (reply > .21) pitch -= (.11+.13*reply)*nod*nod;
    }
    exchange.xyz = vec3(yaw,pitch,amount*(1.-interrupt));
}

void converse(vec3 target, float interrupt) {
    float phase = -partner.x;
    uint seed = floatBitsToUint(phase);
    float period = 9.5+7.5*fanRandom(seed,3);
    float cycle = clock/period+phase;
    int step = int(floor(cycle));
    float age = fract(cycle)*period-2.9*fanRandom(seed ^ 0x29e5u,step);
    if (age < 0. || age > 6. || fanRandom(seed ^ 0xda37u,step) < .23) return;

    // Unmirror the bearing so the two neighbours always pick one speaker.
    bool opens = (partner.y*stance.z > 0.) == (fanRandom(seed ^ 0x941du,step) < .5);
    float delay = .22+.42*fanRandom(seed ^ 0xa9cbu,step);
    float line = 1.15+.84*fanRandom(seed ^ 0x6b41u,step);
    float reply = fanRandom(seed ^ 0x7e33u,step);
    float answer = reply < .43 ? 0. : .49+.85*reply;
    float end = line+.38+answer;
    float style = fanRandom(seed ^ 0xb187u,step);
    float span = 1.22+.74*fanRandom(seed ^ 0x4f7du,step);
    // A passing car can prompt a remark or draw both eyes back to the track
    // at the end of one. The listener follows the gesture a beat later.
    bool before = style < .31;
    float local = age-(before ? span-.38 : 0.);
    float pointingAge = before ? age : local-end+.51;
    float follow = 0.;
    if (style < .69 && target.z > 0.) {
        float offset = opens ? 0. : .66*delay;
        follow = target.z*gesture(pointingAge-offset,span,.42)*(1.-interrupt);
        if (opens) {
            float hand = fanRandom(seed ^ 0xad6fu,step) < .5 ? -1. : 1.;
            pointing = vec3(target.xy,hand*follow);
        }
        watch.xy = mix(watch.xy,target.xy,follow);
        watch.z = max(watch.z,follow);
    }

    float start = opens ? 0. : delay;
    float linger = .38*fanRandom(seed ^ (opens ? 0x5245u : 0xbeafu),step);
    float turn = gesture(local-start,end+linger-start,.43+.15*stance.w);
    turn *= (1.-interrupt)*(1.-follow);
    if (turn <= 0.) return;
    float pitch = clamp(partner.z,-.29,.29);
    float phrase = opens ? gesture(local-.25,line-.25,.18)
                         : (answer > 0. ? gesture(local-line-.11,answer,.17) : 0.);
    if (!opens && reply > .15) {
        float beats = reply < .31 ? 2. : 1.;
        float nod = sin(3.14159*beats*clamp((local-delay-.24)/(line-.35),0.,1.));
        pitch -= (.10+.13*stance.w)*nod*nod;
    }
    float beat = local*(5.4+3.5*stance.w)+17.*stance.w;
    pitch += .066*phrase*sin(beat);
    exchange = vec4(clamp(partner.y,-1.62,1.62),pitch,turn,phrase*turn);
}

void main() {
    watch = vec3(0.);
    reaction = vec3(0.);
    pointing = vec3(0.);
    exchange = vec4(0.);
    bool young = look.y == child || look.y == lapChild;
    bool garage = look.y == -2.;
    bool neighbours = partner.x < 0.;
    if (entries == 0 && (garage ? reports : events) == 0 && partner.x == 0.) return;
    float eye = seat.z + seat.w * (int(look.w) >= poses ? 1.58 : .80);
    vec2 forward = vec2(-stance.y,stance.x);
    // These traits travel with the seat across culling, LOD and camera changes.
    vec4 trait = fract(stance.w * vec4(317.,733.,1291.,2183.));
    float lag = .018 + .19*trait.x*trait.x;
    float weight = 0.;
    vec3 target = vec3(0.);
    float interestWeight = 0.;
    for (int i = 0; i < entries; ++i) {
        vec2 delta = cars[i].xy - seat.xy - lag*motion[i].xy;
        float d2 = dot(delta,delta);
        if (d2 > 10404. || d2 < .01) continue;
        float d = sqrt(d2);
        float front = dot(delta,forward);
        float seen = smoothstep(-.38,.14,front/d) * smoothstep(1.,7.,motion[i].z);
        seen *= garage ? 1.-smoothstep(23.+9.*trait.y,49.+29.*trait.y,d)
                       : 1.-smoothstep(39.+24.*trait.y,98.+4.*trait.y,d);
        if (seen <= 0.) continue;

        // Blend across a pack, giving different drivers priority in each seat.
        float favourite = fract(stance.w * (cars[i].w*37.+1.));
        float proximity = seen / (1.+d2/484.);
        float duel = garage ? 0. : motion[i].w;
        float salience = proximity*proximity*(1.+1.7*duel);
        float score = salience*(.09+favourite*favourite*favourite);
        float tilt = clamp(atan(cars[i].z-eye,d),-.68,.26);
        vec2 aim = vec2(bearing(delta,front), tilt);
        watch.xy += score*aim;
        if (look.y >= 0.) {
            // Flag bearers cheer a fly-by even without an overtake. Use the
            // car's travel time past this seat, including the fan's own lag.
            vec2 direction = motion[i].xy/motion[i].z;
            float along = dot(delta,direction);
            float across = length(delta-along*direction);
            float age = along/motion[i].z;
            float burst = smoothstep(-.88,-.18,age)
                        * (1.-smoothstep(.35,1.15+.32*trait.z,age));
            float local = seen*smoothstep(0.,.13,front/d)*(1.-smoothstep(24.,58.,across));
            float pace = smoothstep(5.,26.,motion[i].z);
            // A train of cars sustains the wave without stacking impulses.
            reaction.y = max(reaction.y,local*pace*burst);
        }
        if (young || neighbours) {
            // Point through the passing pack, excluding traffic behind
            // the stand, slow cars and those on a distant straight.
            float nearCar = smoothstep(.08,.39,front/d)*smoothstep(4.,13.,motion[i].z)
                          * (1.-smoothstep(32.+9.*trait.y,55.+9.*trait.y,d));
            // Share a favourite for the gesture, even if the neighbours
            // usually prefer to watch different cars in a battle.
            float pick = neighbours ? fract(-partner.x*(cars[i].w*37.+1.)) : favourite;
            float choice = salience*(.09+pick*pick*pick);
            float interest = nearCar*choice*choice;
            target.xy += interest*aim;
            interestWeight += interest;
            target.z = max(target.z,nearCar);
        }
        weight += score;
        watch.z = max(watch.z,seen);
        reaction.x = max(reaction.x,seen*duel);
    }
    watch.xy /= max(1.e-8,weight);
    // Mechanics at the garage doors follow the cars without cheering.
    // Brace briefly, then lean out to see what happened.
    if (garage) {
        watch.z *= .8 + .2*trait.z;
        for (int i = 0; i < reports; ++i) {
            vec4 report = incidents[i];
            vec2 delta = report.xy-seat.xy;
            float d = length(delta);
            if (d < .1 || d >= 85.) continue;
            float front = dot(delta,forward);
            float local = (1.-smoothstep(27.,85.,d))*smoothstep(-.39,.05,front/d);
            float offset = fract(trait.w+dot(report.xy,vec2(.173,.421)));
            float t = report.z-.07-.42*trait.x-.003*d-.18*offset;
            float end = 1.65+1.7*trait.y+.39*offset;
            float alert = local*report.w*smoothstep(0.,.23,t)*(1.-smoothstep(.58*end,end,t));
            if (report.w > .8) {
                float recoil = smoothstep(0.,.1,t)*(1.-smoothstep(.13,.38+.34*offset,t));
                reaction.z = max(reaction.z,local*recoil*(.46+.54*trait.w));
            }
            if (alert > reaction.x) {
                reaction.x = alert;
                watch.z = max(watch.z,alert);
                watch.xy = mix(watch.xy,vec2(bearing(delta,front),-.13),alert/watch.z);
            }
        }
        if (neighbours) {
            target.xy /= max(1.e-10,interestWeight);
            converse(target,smoothstep(.02,.38,max(reaction.x,reaction.z)));
        }
        return;
    }
    watch.z *= 1.-.69*pow(trait.z,7.);
    // Some sit forward only at the last moment. Even in a long train the
    // crowd should shift its weight and hands at different times.
    float tension = sin(clock*(1.2+1.7*trait.y)+57.*stance.w);
    reaction.x = smoothstep(.04+.43*trait.x,.71+.29*trait.x,reaction.x)
               * smoothstep(.10,.61,trait.w)*(.84+.16*tension);

    target.xy /= max(1.e-10,interestWeight);
    // React where the manoeuvre happened even after both cars have left.
    // The nearest witnesses generally notice first. Each incident draws
    // a different subset, with a slower ripple through the back rows.
    float concern = 0.;
    for (int i = 0; i < events; ++i) {
        vec4 event = moments[i];
        vec2 delta = event.xy - seat.xy;
        float d = length(delta);
        if (d < .1 || d >= 108.) continue;
        bool crash = event.w < 0.;
        float front = dot(delta,forward);
        float local = (1.-smoothstep(37.,crash ? 108. : 88.,d))*smoothstep(-.34,.17,front/d);
        if (local <= 0.) continue;
        float seed = abs(event.w);
        float delay = .6*trait.x + .4*fract(stance.w*3797.+seed);
        float t = event.z - .07 - d*.003 - pow(delay,1.6)*(crash ? .78 : 1.08);
        if (!crash && t <= 0.) continue;
        float duration = (crash ? 1.05 : .72) + 1.84*fract(stance.w*5323.+seed);
        float response = smoothstep(0.,crash ? .12 : .26,t)
                       * (1.-smoothstep(.54*duration,duration,t));
        float interest = smoothstep(crash ? .04 : .22,.48,fract(trait.w+seed));
        float amount = local*interest*response;
        if (crash) {
            // Eyes follow through the impact before the hands come up.
            // Linger on the scene even after the wreck has gone.
            float notice = smoothstep(0.,.24,t);
            float hold = local*(1.-smoothstep(duration,duration+1.1,t));
            float glance = smoothstep(0.,.18,event.z-.24*delay);
            float focus = hold*max(notice,glance*(1.-watch.z))*(.76+.24*trait.z);
            watch.xy = mix(watch.xy,vec2(bearing(delta,front),-.18),focus);
            watch.z = max(watch.z,focus);
            concern = max(concern,hold*notice);
            reaction.z = max(reaction.z,max(amount,.12*concern));
        } else {
            reaction.y = max(reaction.y,amount);
            // Once the cars have gone, neighbours can still indicate the
            // part of the track where they just saw the pass.
            if (neighbours) {
                float recent = gesture(event.z-.44,3.17,.72)*smoothstep(.08,.39,front/d)
                             * (1.-smoothstep(32.,55.,d));
                if (recent > target.z) {
                    vec2 spot = vec2(bearing(delta,front),-.18);
                    target.xy = mix(spot,target.xy,target.z/recent);
                    target.z = recent;
                }
            }
        }
    }
    reaction.xy *= 1.-concern;
    if (young || partner.x != 0.) {
        float interrupt = max(concern,smoothstep(.02,.30,reaction.z));
        if (neighbours) {
            converse(target,max(interrupt,smoothstep(.05,.72,reaction.y)));
        } else {
            familyGlance(young,target,interrupt);
        }
    }
}
"""
)


class Attention:
    def __init__(self, gpu):
        self.program = gpu._keep(
            gpu.ctx.program(
                vertex_shader=_VERTEX,
                varyings=["watch", "reaction", "pointing", "exchange"],
            )
        )
        self.cars = np.zeros((26, 4), "f4")
        self.motion = np.zeros_like(self.cars)
        self.events = np.zeros((MAX_MOMENTS, 4), "f4")
        self.reports = np.zeros_like(self.events)
        self.frame = None

    def prepare(self, now, poses, conditions):
        visits = conditions.in_pits if conditions else ()
        cars = tuple(
            sorted(
                (p.number, p.x, p.y, p.z, p.heading, p.speed)
                for p in poses
                if p.speed > 1 and not p.vacant and p.number not in visits
            )
        )
        events = conditions.crowd_events if conditions else ()
        # The spectator shader takes just the position, age and severity.
        reports = tuple(r[:4] for r in incidents(now, conditions))[:MAX_MOMENTS]
        key = now, cars, events, reports
        if key == self.frame:
            return
        self.frame = key
        self.program["clock"].value = now
        n = len(cars)
        if n:
            for i, (number, x, y, z, angle, speed) in enumerate(cars):
                self.cars[i] = x, y, z + 0.62, number
                self.motion[i] = speed * cos(angle), speed * sin(angle), speed, 0
            if n > 1:
                x, y, z, _ = self.cars[:n].T
                vx, vy, speed, battle = self.motion[:n].T
                battle[:] = battle_strengths(
                    x, y, z, vx / speed, vy / speed, speed
                ).max(axis=1)
            self.program["cars"].write(self.cars)
            self.program["motion"].write(self.motion)
        self.program["entries"].value = n
        count = 0
        for event in events:
            age = now - event.time
            if 0 < age < 5:
                seed = 1 + (event.time * 0.739 + event.x * 0.133 + event.y * 0.371) % 1
                self.events[count] = (
                    event.x,
                    event.y,
                    age,
                    -seed if event.kind == "crash" else seed,
                )
                count += 1
        if count:
            self.program["moments"].write(self.events)
        self.program["events"].value = count
        if reports:
            self.reports[: len(reports)] = reports
            self.program["incidents"].write(self.reports)
        self.program["reports"].value = len(reports)


class Batch:
    """One input row and four dynamic attributes per spectator."""

    def __init__(self, gpu, attention, count):
        self.gl = gpu.gl
        self.rows = gpu._keep(gpu.ctx.buffer(reserve=count * 19 * 4, dynamic=True))
        self.cues = gpu._keep(gpu.ctx.buffer(reserve=count * 13 * 4, dynamic=True))
        self.solve = gpu._keep(
            gpu.ctx.vertex_array(
                attention.program,
                [(self.rows, "4f 4f 16x 4f 3f", "seat", "stance", "look", "partner")],
            )
        )

    def draw(self, vao, data):
        self.rows.orphan()
        self.rows.write(data)
        self.cues.orphan()
        self.solve.transform(self.cues, mode=self.gl.POINTS, vertices=len(data))
        vao.render(instances=len(data))
