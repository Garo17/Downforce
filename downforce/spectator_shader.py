"""Instance transforms for the seated and standing audience."""

from .spectator_family_mesh import CLAP_PALM, KNEE, LAP_PALM, PALM
from .spectator_mesh import (
    CHIN,
    DROP,
    ELBOW,
    ELBOW_SEATED,
    ELBOW_STANDING,
    FOLDED,
    GRIP,
    LEGS,
    PALMS_SEATED,
    PALMS_STANDING,
    SHOULDER,
)
from .spectators import (
    BEARERS,
    CARER,
    CHILD,
    CLAPPING,
    LAP_CHILD,
    POSES,
    WAVING,
    WAVING_BOTH,
)

RANDOM = """
float fanRandom(uint seed, int step) {
    uint bits = seed + uint(step)*747796405u;
    bits = (bits ^ (bits >> 16u))*0x7feb352du;
    bits = (bits ^ (bits >> 15u))*0x846ca68bu;
    return float(bits >> 8u)/16777216.;
}
"""

_POSE = (
    f"""
const vec3 chin = vec3{CHIN};
const vec3 knee = vec3{KNEE};
const float carer = {float(CARER)}, child = {float(CHILD)}, lapChild = {float(LAP_CHILD)};
const int poses = {POSES}, legs = {LEGS};
"""
    + RANDOM
    + """
in vec4 seat;       // world anchor and uniform scale
in vec4 stance;     // local X in world XY, signed breadth, phase seed
in vec4 look;       // head turn, flag layer, aspect, model index
in vec3 watch;      // local yaw, local pitch, tracking weight
in vec3 reaction;   // close battle, cheer, crash
in vec3 pointing;   // car yaw, pitch, signed reach (arm choice)
in vec4 exchange;   // partner yaw, pitch (including nod), turn weight, speech

mat2 spin(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c,s,-s,c);
}

// Ease to a new target, then hold it. Each channel and seat has its own clock.
float settle(uint seed, float clock) {
    int step = int(floor(clock));
    float amount = smoothstep(.12,.63,fract(clock));
    return 2.*mix(fanRandom(seed,step),fanRandom(seed,step+1),amount)-1.;
}

// A traveller keeps the original seat's portrait, palette and body mesh.
// On these draws the instance cues hold a foot solution, not race reactions.
vec3 walkFan(vec3 q, inout vec3 n, int joint) {
    float standing = watch.x, swing = watch.z;
    int variant = int(look.w);
    if (joint == legs) {
        float side = sign(q.x);
        vec2 ankle = side < 0. ? exchange.xy : exchange.zw;
        vec2 bend = side < 0. ? reaction.xy : pointing.xy;
        vec2 hip = vec2(0.,.015), rest = vec2(.365,-.006);
        vec2 foot = vec2(.349+side*(.05+float(variant%3)*.031)*.42,-.345);
        int part = int(fract(polish)*4.);
        // Plant both feet as the hips rise from the bench.
        ankle = mix(foot,ankle,standing);
        bend = mix(rest,bend,standing);
        if (part == 3) {
            q.yz -= foot;
            q.y = mix(q.y, (q.y-.05)*.75+.026,standing);
            q.yz += ankle;
        } else {
            vec2 from = part == 1 ? rest-hip : foot-rest;
            vec2 to = part == 1 ? bend-hip : ankle-bend;
            mat2 axis = spin(atan(from.y,from.x));
            mat2 target = spin(atan(to.y,to.x));
            vec2 local = transpose(axis)*(q.yz-(part==1?hip:rest));
            local.x *= length(to)/length(from);
            q.yz = (part==1?hip:bend)+target*local;
            n.yz = target*transpose(axis)*n.yz;
        }
    } else {
        if (joint == 1) {
            q -= chin;
            mat2 turn = spin(pointing.z);
            mat2 nod = spin(reaction.z);
            q.yz = nod*q.yz;
            n.yz = nod*n.yz;
            q.xy = turn*q.xy;
            n.xy = turn*n.xy;
            q += chin;
        } else if (joint!=0) {
            float side = (joint==2 || joint==6 || joint==11) ? 1. : -1.;
            if (joint!=6 && joint!=7) {
                // Unfold hands from the lap and relax them beside the hips.
                vec3 elbow = vec3(side*.261,.106,.194);
                bool clap = variant==0 || variant==9;
                bool folded = variant==3 || variant==6 || variant==12;
                vec3 palm = clap ? vec3(.087,.343,.176) :
                    (folded ? vec3(.055,.27,.123) : vec3(.146,.344,.086));
                palm.x *= side;
                vec3 arm = palm-elbow;
                mat2 open = spin(standing*atan(arm.x,arm.y));
                mat2 down = spin(standing*(-1.14-atan(arm.z,length(arm.xy))));
                q -= elbow;
                q.xy = open*q.xy;
                n.xy = open*n.xy;
                q.yz = down*q.yz;
                n.yz = down*n.yz;
                q += elbow;
            }
            vec2 shoulder = vec2(.035,.455);
            mat2 stride = spin(-.28*standing+.38*side*swing);
            q.yz = shoulder+stride*(q.yz-shoulder);
            n.yz = stride*n.yz;
        }
        mat2 lean = spin(watch.y);
        q.yz = lean*q.yz;
        n.yz = lean*n.yz;
    }
    q.x *= stance.z;
    n.x /= stance.z;
    mat2 axis = mat2(stance.xy,-stance.y,stance.x);
    n.xy = axis*n.xy;
    q.xy = axis*q.xy;
    return seat.xyz + seat.w*q;
}

vec3 placeFan(vec3 q, inout vec3 n, inout vec3 span, int joint, uint seed, float t) {
    if (look.y == -6.) return walkFan(q,n,joint);
    bool standing = int(look.w) >= poses;
    if (joint == 9 || joint == 10) {
        // Children swing their feet in short, uneven spells. Keep the
        // knees on the thighs and the heels clear of the bench and lap.
        float effort = settle(seed ^ 0xd62bu,t*(.23+.14*stance.w)+17.*stance.w);
        float beat = t*(4.6+2.9*stance.w) + 32.*stance.w;
        if (joint == 10) beat += 1.8+2.6*fanRandom(seed,8);
        float kick = smoothstep(-.55,.66,effort)*(1.-reaction.z);
        mat2 swing = spin(.06+kick*(.23+.21*sin(beat)));
        q.yz = knee.yz + swing*(q.yz-knee.yz);
        n.yz = swing*n.yz;
    } else if (joint != legs || (standing && q.z > -.68)) {
        float shift = settle(seed ^ 0x238bu, t*(.12+.15*stance.w)+13.7*stance.w);
        float rock = settle(seed ^ 0xf439u, t*(.24-.094*stance.w)+7.6*stance.w);
        float shock = reaction.z;
        float cheer = reaction.y*(1.-shock);
        float duel = reaction.x*(1.-reaction.y)*(1.-shock);
        bool garage = look.y == -2.;
        float recoil = (garage ? .18+.10*stance.w : .24+.24*stance.w)*shock;
        vec3 carry = vec3(.059*shift, .036*rock+.055*duel-.065*shock,
                          -.013*abs(shift)-.043*shock);
        if (joint == legs) {
            // Keep the soles planted while the pelvis moves over them.
            q += carry*smoothstep(-.68,-.13,q.z);
        } else {
            float breath = sin(t*(1.15+.86*stance.w) + 39.*stance.w);
            float rollAngle = .065*shift + .06*look.x + shock*(stance.w-.5)*.24;
            float leanAngle = (standing ? .024 : .053) + .092*rock + .012*breath
                            - (.18+.17*stance.w)*duel - cheer*(.03+.05*breath) + recoil;
            float torsoYaw = standing ? .29 : .23;
            if (garage) leanAngle += .11*duel;
            // A seated adult keeps both arms around the child. Let the
            // neck do most of the tracking without pulling elbows apart.
            if (look.y == carer) {
                rollAngle *= .22;
                leanAngle = .035+.14*leanAngle;
                torsoYaw = .04;
                shift *= .22;
            } else if (look.y == lapChild) {
                leanAngle = clamp(leanAngle,-.21,.085);
                rollAngle *= .63;
            }
            // Steady the pointing shoulder while the finger tracks the car.
            leanAngle = mix(leanAngle,-.045,abs(pointing.z));
            rollAngle *= 1.-.65*abs(pointing.z);
            // Turn a little through the shoulders when looking up or
            // leaning in to answer. The supporting arms stay on the lap.
            float tracking = mix(.13*shift, torsoYaw*watch.x, watch.z);
            float body = tracking;
            if (exchange.z > 0.) {
                float share = look.y == carer ? .06 : (look.y == lapChild ? .35 : .29);
                body = mix(body,share*exchange.x,exchange.z);
                float tilt = look.y == lapChild ? .13 : (look.y == carer ? .024 : .075);
                rollAngle = mix(rollAngle,sign(exchange.x)*tilt,exchange.z);
                leanAngle = mix(leanAngle,look.y == carer ? .012 : .035,exchange.z);
            }
            mat2 roll = spin(rollAngle);
            mat2 lean = spin(leanAngle);
            mat2 turn = spin(body);
            if (joint == 1) {
                float gaze = settle(seed ^ 0x31aeu, t*(.23+.21*stance.w)+5.7*stance.w);
                float glance = settle(seed ^ 0x4b03u, t*(.41-.15*stance.w)+9.3*stance.w);
                float yaw = mix(look.x + .67*gaze, (1.-torsoYaw)*watch.x + .043*gaze, watch.z);
                mat2 headTurn = spin(mix(yaw+tracking,exchange.x,exchange.z)-body);
                float idlePitch = -.04 + .19*glance - .05*abs(gaze);
                // Share the turn with the body, then compensate for the tilt at the neck.
                float tilt = leanAngle*headTurn[0].x - rollAngle*headTurn[0].y;
                float pitch = mix(idlePitch,watch.y-tilt,watch.z);
                mat2 nod = spin(mix(pitch,exchange.y-tilt,exchange.z) + shock*(.10+.13*stance.w));
                q -= chin;
                // Open the lower lip and jaw, keeping the teeth and upper face still.
                if (exchange.z > 0. && exchange.w > 0.) {
                    float jaw = smoothstep(.012,.081,q.y)*(1.-smoothstep(.040,.048,q.z));
                    float beat = t*(5.4+3.5*stance.w)+17.*stance.w;
                    float syllable = .54+.46*sin(beat*2.93+.85*sin(beat*1.43));
                    q.z -= .013*jaw*exchange.w*syllable;
                }
                q.yz = nod*q.yz;
                n.yz = nod*n.yz;
                q.xy = headTurn*q.xy;
                n.xy = headTurn*n.xy;
                q += chin;
            }
            q.xz = roll*q.xz;
            n.xz = roll*n.xz;
            q.yz = lean*q.yz;
            n.yz = lean*n.yz;
            q.xy = turn*q.xy;
            n.xy = turn*n.xy;
            if (joint == 5) {
                span.xz = roll*span.xz;
                span.yz = lean*span.yz;
                span.xy = turn*span.xy;
            }
            if (standing) q += carry;
        }
    }
    q.x *= stance.z;
    n.x /= stance.z;
    mat2 bearing = mat2(stance.xy,-stance.y,stance.x);
    n.xy = bearing*n.xy;
    q.xy = bearing*q.xy;
    if (joint == 5) {
        span.x *= stance.z;
        span.xy = bearing*span.xy;
    }
    q.z += standing ? .87 : .09;
    return seat.xyz + seat.w*q;
}

vec3 placeFan(vec3 q, inout vec3 n, int joint, uint seed, float t) {
    vec3 span = vec3(0.);
    return placeFan(q,n,span,joint,seed,t);
}
"""
)

SHADOW = (
    """#version 330
uniform mat4 camera;
uniform float fan_time;
in vec3 position;
in float polish;
"""
    + _POSE
    + """
void main() {
    vec3 n = vec3(0.);
    gl_Position = camera * vec4(placeFan(position,n,int(polish),floatBitsToUint(stance.w),fan_time),1.);
}
"""
)

_CLOTH = """
uniform int wakeCount;
uniform vec4 wakeCars[26];       // road position and car speed (m/s)
uniform vec2 wakeVelocity[26];   // horizontal velocity (m/s)

vec4 flagWake(vec3 pole) {
    vec4 wake = vec4(0.);
    for (int i=0; i<wakeCount; ++i) {
        vec4 car = wakeCars[i];
        vec3 offset = pole-car.xyz;
        if (abs(offset.z) >= 18./1.35) continue;
        vec2 direction = normalize(wakeVelocity[i]);
        float along = dot(offset.xy,direction);
        if (along < -1.45*car.w || along > .16*car.w) continue;
        vec2 side = offset.xy-along*direction;
        float distance = length(vec3(side,1.35*offset.z));
        if (distance >= 18.) continue;

        // The bow wave spreads outward and upward before reaching the cloth.
        // Afterwards the sheet rings down in the car's turbulent slipstream.
        float age = -along/car.w-(.035+.028*distance);
        float power = min(car.w/62.,1.5)*(1.-smoothstep(1.,18.,distance));
        power *= power*(1.-smoothstep(.95,1.3,age));
        float decay = max(age,0.);
        float pulse = smoothstep(-.16,0.,age)*exp(-5.5*decay);
        float ring = smoothstep(0.,.11,age)*exp(-2.8*decay)*sin(19.*age);
        vec2 flow = .72*direction + .46*side/max(length(side),1.);
        wake += power*vec4(2.6*pulse*vec3(flow,.19),ring);
    }
    return wake;
}

vec3 clothTangent(float u, float v, vec4 shape, vec2 hand, out vec3 across) {
    // Clamped hoist and two travelling bending modes. The arm's response
    // trails the stroke, with increasing lag toward the free hem.
    float bend = smoothstep(0.,.39,u);
    float edge = 2.*v-1.;
    float phase = 6.1*u + 1.2*(v-.5) + shape.w;
    float wave = sin(phase) + .27*sin(2.05*phase+.7);
    float waveV = 1.2*(cos(phase) + .5535*cos(2.05*phase+.7));
    float hem = 1.+.28*u*edge*edge;
    // Hand holds the weighted sine and cosine of the stroke. Delay its
    // motion progressively from the fixed edge to the loose corner.
    float trail = (spin(.69+2.2*u)*hand).x;
    float yaw = bend*(shape.x + trail + shape.z*hem*wave);
    float pitch = bend*(shape.y + .16*trail + .32*shape.z*cos(phase+1.)
                       - .13*edge*(1.-.5*u));
    float yawV = bend*shape.z*(hem*waveV + 1.12*u*edge*wave);
    float pitchV = bend*(-.384*shape.z*sin(phase+1.) - .26*(1.-.5*u));
    float cy = cos(yaw), sy = sin(yaw), cp = cos(pitch), sp = sin(pitch);
    across = yawV*vec3(-sy*cp,cy*cp,0.) + pitchV*vec3(-cy*sp,-sy*sp,cp);
    return vec3(cy*cp,sy*cp,sp);
}

vec3 deformCloth(vec3 rest, mat3 frame, vec2 size, vec2 uv, vec2 hand,
                 float seed, out vec3 clothNormal) {
    clothNormal = frame[1];
    if (uv.x <= 0.) return rest;

    // Applying the same air load across the sheet keeps stitches together.
    vec3 pole = rest - frame*vec3(size.x*uv.x,0.,size.y*(.5-uv.y));
    float pressure = .83+.17*sin(dot(pole.xy,wind)*.26 - 1.8*storm.w);
    vec4 wake = flagWake(pole);
    vec3 flow = transpose(frame)*(vec3(wind*pressure*(1.+.55*storm.y),0.)+wake.xyz);
    float air = length(flow);
    float ring = clamp(wake.w,-.9,.9);
    float yaw = atan(flow.y,.53+.66*max(flow.x,0.)) + .24*ring;
    float gravity = frame[2].z*(.84/(1.+2.15*air)+.16*storm.y);
    float pitch = clamp(.24*flow.z-gravity,-1.,.57);
    float flutter = min(.55,.25*air/(.50+air) + .42*abs(ring) + .30*length(hand));
    float phase = dot(pole.xy,wind)*.41 + seed - storm.w*7.7/sqrt(size.x);
    vec4 shape = vec4(yaw,pitch,flutter,phase);

    // Three-point Gaussian quadrature of the unit tangent gives a curved
    // strip the same arc length as its rest mesh. Differentiate across the
    // strip for its lit normal, including the twist between the two hems.
    vec3 displacement = vec3(0.), across = vec3(0.,0.,-size.y);
    float span = size.x*uv.x;
    for (int i=0; i<3; ++i) {
        float u = uv.x*(.5+.3872983346*float(i-1));
        float weight = span*(i == 1 ? 4./9. : 5./18.);
        vec3 slope;
        displacement += weight*clothTangent(u,uv.y,shape,hand,slope);
        across += weight*slope;
    }
    vec3 slope;
    vec3 tangent = clothTangent(uv.x,uv.y,shape,hand,slope);
    clothNormal = frame*normalize(cross(tangent,across));
    return rest + frame*(displacement-vec3(span,0.,0.));
}
"""

VERTEX = (
    _POSE
    + _CLOTH
    + f"""
const vec3 shoulder = vec3{SHOULDER}, flagElbow = vec3{ELBOW}, grip = vec3{GRIP};
const vec3 seatedElbow = vec3{ELBOW_SEATED}, standingElbow = vec3{ELBOW_STANDING};
const vec3 seatedPalms[3] = vec3[3]({", ".join(f"vec3{p}" for p in PALMS_SEATED)});
const vec3 standingPalms[3] = vec3[3]({", ".join(f"vec3{p}" for p in PALMS_STANDING)});
const vec3 palm = vec3{PALM}, lapPalm = vec3{LAP_PALM}, clapPalm = vec3{CLAP_PALM};
const float drop = {DROP};
const int firstBearer = {BEARERS[0]};
const int clapping = {sum(1 << index for index in CLAPPING)};
const int foldedArms = {sum(1 << index for index in FOLDED)};
const int waving = {sum(1 << index for index in WAVING)};
const int wavingBoth = {sum(1 << index for index in WAVING_BOTH)};
"""
    + """
uniform bool audience;
in vec4 wardrobe;   // packed 24-bit skin, hair, shirt and hat colours

vec3 dye(float rgb) {
    return vec3((ivec3(int(rgb)) >> ivec3(16,8,0)) & 255) / 255.;
}

// Fan and bout each have their own timing. Start and finish in the same
// compact hold so wrapping the clock cannot jerk the hoist.
float flagBurst(float t, uint seed, float style) {
    float clock = t*(.11+.073*style) + 14.*stance.w;
    int bout = int(floor(clock));
    float start = .055+.29*fanRandom(seed ^ 0x72d5u,bout);
    float duration = .29+.33*fanRandom(seed ^ 0x2adbu,bout);
    float part = (fract(clock)-start)/duration;
    return smoothstep(0.,.21,part)*(1.-smoothstep(.73,1.,part));
}

vec3 rotateFlagJoint(vec3 v, mat2 sweep, mat2 lift) {
    v.xz = sweep*v.xz;
    v.yz = lift*v.yz;
    return v;
}

void moveFlagArm(inout vec3 q, inout vec3 n, inout vec3 span, out vec2 clothDrive,
                 int joint, float t, uint seed) {
    float style = fanRandom(seed,18);
    float cadence = fanRandom(seed,19);
    float shock = reaction.z;
    float cheer = reaction.y*(1.-shock);
    float effort = max(flagBurst(t,seed,style)*(1.-shock),cheer);
    float phase = stance.w*31.4 + t*(3.55+2.4*cadence)
                + .39*sin(t*(.72+.43*style)+13.*stance.w);
    // Blend the two strokes, never the clock rate. A changing distance to
    // the car must not make the hand jump, even many laps into a race.
    float fast = phase*(1.57+.18*style);
    fast += .21*sin(fast);
    phase += .32*sin(phase);
    vec2 swing = mix(vec2(sin(phase),cos(phase)),vec2(sin(fast),cos(fast)),
                     smoothstep(.18,.90,cheer));
    swing *= 1.+.29*cheer;
    float stroke = swing.x;
    float lift = swing.y;
    vec2 flick = spin(.46)*swing;
    float shift = settle(seed ^ 0xc29eu,t*(.18+.09*style)+6.9*stance.w);
    vec2 upperAngles = mix(vec2(-.34-.08*style,-1.83+.12*shift),
                           vec2(-.53 + (.15+.14*style)*stroke,-.56+.23*cheer+.21*lift),
                           effort);
    vec2 lowerAngles = mix(vec2(.075+.09*shift,-.19),
                           vec2(-.16 + (.25+.15*style)*stroke,-.41+.16*cheer+.19*lift),
                           effort);
    vec2 wristAngles = mix(vec2(-.14-.14*style,.08+.075*shift),
                           vec2(-.22 + (.34+.19*style)*flick.x,.09+.21*flick.y),
                           effort);
    // Pull the elbow down and let the pole fall outward when a fan recoils.
    upperAngles = mix(upperAngles,vec2(-.54,-1.62),shock);
    lowerAngles = mix(lowerAngles,vec2(-.27,-.42),shock);
    wristAngles = mix(wristAngles,vec2(-.68+.13*style,.17),shock);
    mat2 shoulderSweep = spin(upperAngles.x), shoulderLift = spin(upperAngles.y);
    vec3 elbow = shoulder + rotateFlagJoint(flagElbow-shoulder,shoulderSweep,shoulderLift);
    if (joint == 6) {
        q = shoulder + rotateFlagJoint(q-shoulder,shoulderSweep,shoulderLift);
        n = rotateFlagJoint(n,shoulderSweep,shoulderLift);
        return;
    }

    mat2 arm = spin(lowerAngles.x), elbowPitch = spin(lowerAngles.y);
    const vec3 reach = grip-flagElbow;
    vec3 hand = elbow + rotateFlagJoint(reach,arm,elbowPitch);

    mat2 wrist = spin(wristAngles.x), polePitch = spin(wristAngles.y);
    if (joint == 5) {
        q.x = grip.x + drop*look.z*colour.x;
        span = rotateFlagJoint(span,wrist,polePitch);
        clothDrive = effort*(.36+.19*style)*swing;
        leafUV = vec3(colour.xy,look.y);
        shine = -1.;
    }

    vec3 held = hand + rotateFlagJoint(q-grip,wrist,polePitch);
    vec3 heldNormal = rotateFlagJoint(n,wrist,polePitch);
    if (joint == 2) {
        // Blend through the forearm so the curled fingers follow the pole.
        vec3 forearm = q-flagElbow;
        float flex = smoothstep(.48,.79,dot(forearm,reach)/dot(reach,reach));
        held = mix(elbow+rotateFlagJoint(forearm,arm,elbowPitch),held,flex);
        heldNormal = mix(rotateFlagJoint(n,arm,elbowPitch),heldNormal,flex);
    }
    q = held;
    n = heldNormal;
}

// A few fans clap or wave for a short burst between longer spells at rest.
// Use different start times, durations, stroke rates and gaps for each bout.
vec2 cheer(float t, uint seed) {
    float clock = t*(.095+.079*stance.w) + 17.6*stance.w;
    int step = int(floor(clock));
    if (fanRandom(seed ^ 0x8a9du,step) < .31) return vec2(0.);
    float start = .07 + .40*fanRandom(seed ^ 0xae9bu,step);
    float duration = .15 + .28*fanRandom(seed ^ 0xa21cu,step);
    float part = (fract(clock)-start)/duration;
    float lift = smoothstep(0.,.22,part)*(1.-smoothstep(.74,1.,part));
    return vec2(lift, sin(part*(9.+12.*fanRandom(seed ^ 0xfb07u,step))));
}

void moveArm(inout vec3 q, inout vec3 n, int joint, int variant, bool standing, float t, uint seed) {
    bool finger = joint == 11 || joint == 12;
    if (finger) joint -= 9;
    float side = (joint == 2 || joint == 6) ? 1. : -1.;
    bool forearm = joint == 2 || joint == 3;
    int pose = 1 << variant;
    bool clap = (pose & clapping) != 0;
    bool folded = (pose & foldedArms) != 0;
    bool wave = (pose & wavingBoth) != 0 || (side > 0. && (pose & waving) != 0);
    uint armSeed = seed ^ (side > 0. ? 0x10acu : 0xe81fu);
    float fidget = settle(armSeed,t*(.33+.26*stance.w)+6.3*stance.w);
    // Shoulder lift, elbow curl, reach across the body, and forearm roll.
    vec4 angles = fidget*vec4(standing ? .06 : .033, .12, .045, 0.);
    if ((clap || wave) && reaction.z < 1.) {
        vec2 burst = cheer(t,seed);
        burst.x *= 1.-smoothstep(0.,.12,reaction.z);
        if (clap) {
            angles.xyz += burst.x*vec3(standing ? .46 : .25,
                                       standing ? .53 : .34, .095+.12*burst.y);
        } else {
            angles += burst.x*vec4(1.31+.15*stance.w, .85+.22*stance.w, 0., .36*burst.y);
        }
    }
    if (any(greaterThan(reaction,vec3(0.)))) {
        float style = fanRandom(seed,5);
        float reach = fanRandom(armSeed,7);
        bool lead = (side > 0.) == (fanRandom(seed,9) > .5);
        // Folded and clapping base poses start with the palms closer together.
        float together = clap || folded ? .05 : (standing ? .32 : .17);
        if (reaction.x > 0.) {
            float point = lead && style > .46 ? .63+.23*reach : .24+.19*reach;
            if (look.y == -2.) point *= .55;
            angles = mix(angles,vec4(point,.40+.24*reach,together-.08,-.06),reaction.x);
        }
        if (reaction.y > 0.) {
            float stroke = sin(t*(6.1+9.1*stance.w) + 47.*stance.w);
            vec4 celebration;
            if (clap || (style < .30 && variant < firstBearer)) {
                // Both palms follow the same beat and open between claps.
                float clapInward = standing ? .60 : .34;
                if (clap) clapInward = standing ? .068 : .095;
                if (folded) clapInward = standing ? .12 : -.06;
                celebration = vec4(standing ? .91 : .63, standing ? .88 : .56,
                                   clapInward+.12*stroke, .05*stroke);
            } else if (lead || style > .68 || (pose & wavingBoth) != 0) {
                if (!lead) stroke = sin(t*(6.1+9.1*stance.w) + 47.*stance.w+1.25);
                celebration = vec4(1.64+.27*reach+.29*stroke, .97+.21*stroke,
                                   -.20+.13*stroke, -.13+.25*stroke);
            } else {
                celebration = vec4(.57+.19*stroke,.55+.29*reach,.03,.12*stroke);
            }
            angles = mix(angles,celebration,reaction.y);
        }
        if (reaction.z > 0.) {
            vec4 flinch;
            if (look.y == -2.) {
                flinch = vec4(.32+.4*reach,.6+.34*style,together-.12,.04);
            } else if (style < .43 && (lead || style < .16)) {
                // One or both hands rise to the face.
                flinch = vec4(1.35+.29*reach, standing ? 1.52 : 1.17,
                              together+.05*reach, -.09);
            } else if (style >= .43 && style < .78) {
                flinch = vec4(1.18+.47*reach, standing ? 1.22 : .73,
                              -.32-.15*reach, -.24+.31*reach);
            } else {
                flinch = vec4(.23+.29*reach,.77+.32*reach,together-.10,.12);
            }
            angles = mix(angles,flinch,reaction.z);
        }
    }
    // Open a child's wave wide enough to clear their head and hat.
    bool young = look.y == child || look.y == lapChild;
    if (young) {
        angles.z -= .45*smoothstep(.85,1.31,angles.x)*(1.-reaction.z);
    }
    // Let the other hand settle during a point. The selected elbow
    // straightens towards the moving target, with a little bend remaining.
    float reach = max(0.,side*pointing.z)*(1.-smoothstep(.0,.84,exchange.z));
    float pitch = clamp(pointing.y,-.49,.10) + .06*fanRandom(seed,12);
    float bend = .11+.14*fanRandom(seed,13);
    float lift = (standing ? 1.627 : 1.306)+pitch-bend;
    angles *= 1.-.83*exchange.z*(1.-reaction.z);
    // Accent a remark with the hand nearest the listener, below the faces.
    if (exchange.z > 0. && exchange.w > 0. && side*exchange.x < 0.) {
        float emphasis = .5+.5*sin(t*(4.6+2.8*stance.w)+31.*stance.w);
        float weight = exchange.w*(.52+.48*emphasis);
        angles.xy += weight*(standing ? vec2(.46,.69) : vec2(.26,.37));
    }
    angles *= 1.-abs(pointing.z);
    angles.x += reach*lift;
    if (forearm) {
        vec3 elbow = standing ? standingElbow : seatedElbow;
        elbow.x *= side;
        mat2 flex = spin(angles.y);
        mat2 cross = spin(side*angles.z);
        mat2 sweep = spin(side*angles.w);
        q -= elbow;
        vec3 arm;
        if (reach > 0.) {
            int hand = clap ? 1 : (folded ? 2 : 0);
            vec3 rest = standing ? standingPalms[hand] : seatedPalms[hand];
            if (young) rest = clap ? clapPalm : (look.y == lapChild ? lapPalm : palm);
            rest.x *= side;
            arm = rest-elbow;
            if (finger) q += normalize(arm)*((young ? .065 : .078)*reach);
        }
        q.yz = flex*q.yz;
        n.yz = flex*n.yz;
        q.xy = cross*q.xy;
        n.xy = cross*n.xy;
        q.xz = sweep*q.xz;
        n.xz = sweep*n.xz;
        if (reach > 0.) {
            mat2 unfold = spin(reach*atan(arm.x,arm.y));
            mat2 extend = spin(reach*(pitch+.02-lift-atan(arm.z,length(arm.xy))));
            q.xy = unfold*q.xy;
            n.xy = unfold*n.xy;
            q.yz = extend*q.yz;
            n.yz = extend*n.yz;
        }
        q += elbow;
    }
    vec2 axis = shoulder.yz;
    mat2 raise = spin(angles.x);
    q.yz = axis + raise*(q.yz-axis);
    n.yz = raise*n.yz;
    if (reach > 0.) {
        vec2 pivot = vec2(side*shoulder.x,shoulder.y);
        float yaw = (standing ? .71 : .77)*pointing.x+.025*side;
        mat2 aim = spin(reach*clamp(yaw,-.92,.92));
        q.xy = pivot + aim*(q.xy-pivot);
        n.xy = aim*n.xy;
    }
}

void spectator() {
    vec3 q = position;
    n = normal;
    shine = .025;
    paint = colour;
    if (colour == vec3(1,0,0)) paint = dye(wardrobe.x);
    if (colour == vec3(0,1,0)) paint = dye(wardrobe.y);
    if (colour == vec3(1,0,1)) paint = dye(wardrobe.z);
    if (colour == vec3(0,0,1)) paint = dye(wardrobe.w);

    uint seed = floatBitsToUint(stance.w);
    float t = storm.w;
    int joint = int(polish), variant = int(look.w) % poses;
    if (variant >= firstBearer && (joint == 2 || joint == 4 || joint == 5 || joint == 6)) {
        vec2 clothDrive;
        vec3 span = vec3(1.,0.,0.);
        moveFlagArm(q,n,span,clothDrive,joint,t,seed);
        if (joint == 5) {
            world = placeFan(q,n,span,joint,seed,t);
            span = normalize(span);
            float handedness = sign(stance.z);
            vec3 pole = handedness*normalize(cross(span,n));
            mat3 frame = mat3(span,cross(pole,span),pole);
            world = deformCloth(world,frame,seat.w*drop*vec2(look.z,1.),colour.xy,
                                clothDrive,31.4*stance.w,n);
            n *= handedness;
            gl_Position = camera * vec4(world,1.);
            return;
        }
    } else if (look.y != -6. && (joint == 2 || joint == 3 || joint == 6 || joint == 7 || joint == 11 || joint == 12)) {
        moveArm(q,n,joint,variant,int(look.w) >= poses,t,seed);
    }
    world = placeFan(q,n,joint,seed,t);
    if (look.y == -1. && look.z < 0.) {
        vec3 rest = position;
        rest.x *= stance.z;
        rest.xy = mat2(stance.xy,-stance.y,stance.x)*rest.xy;
        rest.z += .09;
        world = mix(world, seat.xyz+seat.w*rest,-look.z);
    }
    gl_Position = camera * vec4(world,1.);
}
"""
)
