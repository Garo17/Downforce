#include "export_course.hpp"

namespace df::asset_export {

// Adelaide GLSL transposed from the original downforce shader sources.
// Keep the parser-independent shader text alongside the native asset builder.

std::span<const std::string_view, 8> sceneShaders()
{
    static constexpr std::array<std::string_view, 8> sources{
R"DF_GLSL(
#version 330
uniform mat4 camera, model;
in vec3 position;

uniform mat4 joint_models[32];

uniform bool articulated;
in float joint;

mat4 vertexModel() {
    if (articulated) return joint_models[int(joint)];
    return model;
}

// Use exactly the same contact patch in the colour, reflection and depth passes.
// For a wheel, the last row of the affine model stores the surface normal in
// wheel space, then unloaded radius and spring compression + brake heat.
vec2 flexRamp(float value, float low, float high) {
    float t = clamp((value-low)/(high-low),0.,1.);
    return vec2(t*t*(3.-2.*t),6.*t*(1.-t)/(high-low));
}

void flexSidewall(inout vec3 local, inout vec3 axis, vec3 up,
                  float radius, float drop, float height, vec2 force) {
    float radial = length(local.xz);
    // Start outside the rim lip on both 1989 wheel profiles.
    float beadRadius = max(.173,.565*radius);
    if (radial <= beadRadius || height >= .45*radius) return;
    vec2 bead = flexRamp(radial,beadRadius,.245);
    vec2 shoulder = vec2(1.,0.) - .5*flexRamp(radial,.90*radius,radius);
    vec2 footprint = vec2(1.,0.) - flexRamp(height,.06*radius,.45*radius);
    // Project the axle onto the road. Cross it with the road normal to
    // recover the forward direction independently of spin and camber.
    vec3 lateral = normalize(vec3(0.,1.,0.) - up.y*up);
    vec3 shear = (.018*force.x*lateral + .009*force.y*cross(lateral,up))
               * smoothstep(.002,.031,drop);
    float profile = bead.x*shoulder.x;
    // Transform the normal by the cofactor of I + shear * gradient^T.
    vec3 gradient = (vec3(local.x,0.,local.z)/radial)
                    * ((bead.y*shoulder.x + bead.x*shoulder.y)*footprint.x)
                    + up*(profile*footprint.y);
    axis = (1.+dot(shear,gradient))*axis - gradient*dot(shear,axis);
    local += shear*(profile*footprint.x);
}

vec4 placeVertex(mat4 model, inout vec3 axis) {
    vec3 local = position;
    float support = model[2].w;
    if (support != 0.) {
        vec2 q = vec2(model[0].w,model[1].w);
        vec2 force = vec2(0.);
        if (q.x > 2.) {
            // The 1989 tyre shear occupies multiples of four in both axes.
            vec2 code = round(q*.25);
            q -= 4.*code;
            force = (code-33.)/32.;
        }
        vec3 up = vec3(q.x,0.,q.y);
        if (support < 0.) {
            // Negative support identifies a cambered wheel. Decode the
            // road normal so the tread follows the road under the spindle.
            float r2 = dot(q,q);
            up = vec3(2.*q.x,1.-r2,2.*q.y)/(1.+r2);
        }
        float radius = abs(support), drop = fract(model[3].w);
        float height = dot(local,up) + radius;
        // Spread the shoulder above the patch. The rim stays true and spins
        // inside a stationary footprint, including on gradients and banking.
        float wall = 1.-smoothstep(.15*radius,.39*radius,height);
        local.y *= 1.+1.65*drop/radius*wall;
        if (any(notEqual(force,vec2(0.))))
            flexSidewall(local,axis,up,radius,drop,height,force);
        local += up*max(drop-radius-dot(local,up),0.);
    }
    return vec4((model*vec4(local,1.)).xyz,1.);
}

// Painted circuits store leaves in the unit material range. Expand those
// tags to the same negative indices as the Adelaide scenery buffer.
float leafCode(float value) {
    float code = (value*1024.-6.)*64.;
    return code >= 1. && code <= 32. && code == floor(code) ? -code : value;
}

// Each negative material code packs the layer above two corner bits.
vec3 leafCoords(float material) {
    float code = -1. - material;
    return vec3(mod(code,2.), mod(floor(code*.5),2.), floor(code*.25));
}

out vec4 rotor;
void brakeMaterial(vec3 local, vec3 axis, float finish, float packedDrop) {
    rotor = vec4(0.);
    if (packedDrop < 2.) return;
    float heat = (floor(packedDrop)-1.) / 128.0;
    float r = length(local.xz);
    // Both wheel profiles use a flat, .15-polish annulus behind the spokes.
    // Exclude the similarly finished sidewall and the wet tread.
    bool disc = finish == .15 && abs(axis.y) > .999 && r < .155;
    rotor = vec4(heat,r,local.y,disc ? 1. : 0.);
}

uniform vec4 storm;
uniform vec2 wind;
uniform int surface;
in vec3 normal, colour;
in float polish;
out vec3 world, n, paint;
out vec3 partPosition;
out vec3 leafUV;
out float shine;

const vec3 chin = vec3(0, 0.052, 0.594);
const vec3 knee = vec3(0.11, 0.365, -0.006);
const float carer = -5.0, child = -3.0, lapChild = -4.0;
const int poses = 16, legs = 8;

float fanRandom(uint seed, int step) {
    uint bits = seed + uint(step)*747796405u;
    bits = (bits ^ (bits >> 16u))*0x7feb352du;
    bits = (bits ^ (bits >> 15u))*0x846ca68bu;
    return float(bits >> 8u)/16777216.;
}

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
                vec3 elbow =)DF_GLSL"
R"DF_GLSL( vec3(side*.261,.106,.194);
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
        float distan)DF_GLSL"
R"DF_GLSL(ce = length(vec3(side,1.35*offset.z));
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

const vec3 shoulder = vec3(0.183, 0.035, 0.455), flagElbow = vec3(0.272, 0.155, 0.727), grip = vec3(0.316, 0.246, 1.039);
const vec3 seatedElbow = vec3(0.261, 0.106, 0.194), standingElbow = vec3(0.26, 0.02, 0.189);
const vec3 seatedPalms[3] = vec3[3](vec3(0.146, 0.344, 0.086), vec3(0.087, 0.343, 0.176), vec3(0.055, 0.27, 0.123));
const vec3 standingPalms[3] = vec3[3](vec3(0.228, 0.108, -0.115), vec3(0.095, 0.227, -0.036), vec3(0.098, 0.243, 0.024));
const vec3 palm = vec3(0.143, 0.31, 0.078), lapPalm = vec3(0.13, 0.316, 0.096), clapPalm = vec3(0.079, 0.31, 0.194);
const float drop = 0.61;
const int firstBearer = 14;
const int clapping = 513;
const int foldedArms = 36936;
const int waving = 1184;
const int wavingBoth = 8208;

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
  )DF_GLSL"
R"DF_GLSL(  vec3 hand = elbow + rotateFlagJoint(reach,arm,elbowPitch);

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
    q.yz = axis + raise*(q.yz-axis)DF_GLSL"
R"DF_GLSL();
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

const vec2 flagSize = vec2(2.16,1.11);
const vec2 pennantSize = vec2(4.5,1.91);


void main() {
    partPosition = position;
    leafUV = vec3(-1.);
    if (audience) {
        rotor = vec4(0.);
        spectator();
        return;
    }
    vec3 axis = normal;
    mat4 model = vertexModel();
    vec4 p = placeVertex(model,axis);
    n = mat3(model) * axis;
    paint = colour;
    shine = polish;
    if (polish >= 8. && polish <= 9.) {
        // The inboard disc shares the suspension buffer. Its colour slots
        // hold the rotating local coordinates, and polish carries its heat.
        rotor = vec4(polish-8.,colour.xz,3.+colour.y);
        paint = vec3(.22,.21,.20);
        shine = .15;
    } else {
        brakeMaterial(position, normal, polish, model[3].w);
    }
    // The matte strips in goldstone._Mesh carry a bend weight. Evaluate
    // it in world space for both the main view and the wet road mirror.
    float flex = polish*1024.;
    if ((surface==1 || surface==3) && flex == 5.) shine = -3.; // Bark
    if ((surface==1 || surface==3) && flex > 0. && flex < 1.) {
        // goldstone._Mesh.slab packs the panel coordinates into polish.
        // Recover them here so both triangles interpolate across the face.
        float code = flex*262144.-16.;
        leafUV = vec3(.5*floor(code/8.)-256.,mod(code,2.),floor(mod(code,8.)*.5));
        shine = .08;
    }
    float material = (surface==1 || surface==3) ? leafCode(polish) : polish;
    if (material < 0.) {
        leafUV = leafCoords(material);
        // The tree layers move with their branches. Grass and reeds pivot
        // about roots fixed in the ground, with shorter tips moving less.
        float bend = leafUV.z == 8. ? .12 : (leafUV.z == 9. ? .35 : .035);
        flex = leafUV.z < 8. ? 1.2 + .8*leafUV.y : 1.+bend*leafUV.y;
    }
    if ((surface==1 || surface==3) && flex>=1. && flex<=4.) {
        if (flex>=3.) {
            // The mesh packs the horizontal span and v in the normal slot.
            vec3 horizontal = normalize(mat3(model)*vec3(normal.xy,0.));
            vec3 vertical = normalize(model[2].xyz);
            bool hanging = normal.z < 0.;
            vec3 span = hanging ? -vertical : horizontal;
            vec3 up = hanging ? horizontal : vertical;
            mat3 frame = mat3(span,cross(up,span),up);
            vec2 uv = vec2(flex-3.,hanging ? (-normal.z-.2)/.6 : normal.z/.6);
            p.xyz = deformCloth(p.xyz,frame,hanging ? pennantSize : flagSize,uv,vec2(0.),0.,n);
        } else {
            float phase = dot(p.xy,wind)*.21 - storm.w*2.31;
            float gust = sin(phase) + .36*sin(phase*1.71+p.z*.83);
            float strength = 1.+.65*storm.y;
            // Project each face before it bends. Choose its broadest plane
            // so that vertical faces don't stretch the leaves into streaks.
            vec3 axis = abs(n);
            if (material >= 0.)
                leafUV.xy = axis.z >= max(axis.x,axis.y) ? p.xy : (axis.x > axis.y ? p.yz : p.xz);
            float tip = flex-1.;
            p.xy += wind*strength*tip*(.065+.128*gust);
            n.xy += .08*tip*gust*wind;
        }
        // Both materials sway against a static shadow. Only foliage has leaves.
        shine = flex>=3. ? -1. : -2.;
    }
    world = p.xyz;
    gl_Position = camera * p;
}
)DF_GLSL",
R"DF_GLSL(
#version 330

uniform vec3 direction;
uniform float brightness;

// The dense layer close to the track gives way to clearer air across the
// valley. Use the same optical depth for the last grandstand and the skyline.
vec3 aerial(vec3 colour, vec3 ray, float metres, float grey, float density) {
    if (metres <= 9.) return colour;
    float d = max(metres-22.,0.);
    float path = .000080*d + .54*(1.-exp(-.00185*d));
    float low = 1.-smoothstep(.03,.40,abs(ray.z));
    float forward = pow(max(0.,dot(ray,normalize(direction))),6.)*(1.-grey);
    float dusk = smoothstep(.02,.65,1.-brightness);
    float depth = path*density*(.60+.40*low)*(1.+.32*dusk+.75*forward);
    vec3 air = mix(vec3(.722,.811,.889),vec3(.98,.82,.65),dusk*(.35+forward*.65));
    air += vec3(.25,.16,.085)*forward;
    vec3 haze = mix(air,colour,exp(-depth));
    float rain = .93*grey*(1.-exp(-max(metres-9.,0.)*.012));
    return mix(haze,vec3(.66,.74,.79),rain);
}

uniform sampler2D turbulence;
uniform vec4 storm;  // overcast, local rain, normalised water scale, race clock
uniform vec2 wind;
uniform vec3 eye_position;

// The longer optical path at low elevations warms direct light while
// shadowed surfaces retain the cooler diffuse light of the sky.
vec3 sunlight() {
    return mix(vec3(1.),vec3(1.17,.97,.76),smoothstep(.02,.65,1.-brightness));
}

// A wind-driven layer in world metres. Project along the sun for shade,
// along the view ray for the sky, and along reflected rays for the paint.
vec2 cloudPoint(vec3 origin, vec3 ray) {
    float height = max(180., 520.-origin.z);
    // Bend the layer down to the horizon, avoiding an infinite projection
    // there or a fixed-distance clamp that pulls clouds into vertical lines.
    float z = max(ray.z,0.);
    float elevation = .5*(z+sqrt(z*z+.054));
    return (origin.xy - 11.*wind*storm.w + ray.xy*height/elevation)/395.;
}
float billow(vec2 p) {
    vec2 f = fract(p);
    return textureLod(turbulence,(floor(p)+f*f*(3.-2.*f)+.5)/256.,0.).r;
}
float deck(vec2 p) {
    mat2 turn = mat2(1.72,1.26,-1.26,1.72);
    return .54*billow(p) + .29*billow(turn*p+13.) + .17*billow(turn*turn*p-9.);
}
vec3 skylight(vec3 ray) {
    float facing = max(dot(ray,normalize(direction)),0.);
    vec3 air = mix(vec3(.88,.92,.94),vec3(.055,.365,.735),
                   1.-exp(-4.6*max(0.,ray.z)));
    air += vec3(.44,.28,.095)*pow(facing,5.);
    air *= mix(vec3(1.),sunlight(),.85*exp(-2.5*max(0.,ray.z)));
    return mix(air,mix(vec3(.74,.80,.84),vec3(.29,.36,.45),
                       smoothstep(.0,.62,ray.z)),storm.x);
}

uniform sampler2DArray sprays;
float leafTone(vec3 uv, float facing) {
    // Tone is premultiplied by coverage, including in the mip chain.
    // Taper the corners even when a distant spray covers just one pixel.
    vec2 leaf = texture(sprays,uv).rg;
    if (uv.z > 7.5) {
        // Sedge, reeds and clipped grass meet the soil across the bottom
        // of the card. Preserve that edge in both the view and its shadow.
        float sides = smoothstep(.27,.49,abs(uv.x-.5));
        if (leaf.g*smoothstep(.012,.22,facing) < .32+.53*sides+.22*uv.y) discard;
        return leaf.r/leaf.g;
    }
    float edge = smoothstep(.24,.52,length(uv.xy-.5));
    // Let adjacent sprays show through as a branch turns edge-on.
    if (leaf.g*smoothstep(.025,.34,facing) < .34 + .37*edge) discard;
    return leaf.r/leaf.g;
}

uniform sampler2D grass, coverage, rubber;
uniform vec3 rubberLayout;
uniform sampler2D deposits;
uniform vec2 depositScale;
uniform bool season89;
uniform sampler2D surrounds, paving;
uniform vec4 pavingLayout;
uniform float border;
uniform sampler2DArray posters;
uniform sampler2DArray fan_flags;
uniform bool audience;
uniform sampler2D decals;
uniform bool adelaide;
uniform int circuitRound;
uniform float surveyLength;
uniform bool raceway, open_pipe;
uniform sampler2D film, reflection;
uniform sampler2DShadow permanent, moving;
uniform sampler2D canopy;
uniform bool has_canopy;
uniform mat4 sun_static, sun_cars;
uniform mat4 mirror_camera;
uniform vec4 plane;
uniform bool perspective, has_mirror;
uniform vec3 to_eye;
uniform vec2 extent, focus;
uniform float focus_z;
uniform float body_bias;
uniform int surface;
uniform vec4 chassis[26];
uniform int entries;
in vec3 world, n, paint;
in vec3 leafUV;
in float shine;
out vec4 pixel;

float shadowTaps(sampler2DShadow field, vec3 p, float radius) {
    vec2 d = radius/vec2(textureSize(field,0));
    return 0.25*(texture(field, p+vec3( d.x, d.y,0)) +
        texture(field, p+vec3(-d.x, d.y,0)) +
        texture(field, p+vec3( d.x,-d.y,0)) +
        texture(field, p+vec3(-d.x,-d.y,0)));
}

float shadow(sampler2DShadow field, mat4 light, float bias) {
    vec3 p = (light * vec4(world, 1)).xyz * .5 + .5;
    if (max(abs(p.x-.5),abs(p.y-.5)) > .499) return 1.;
    p.z += bias;
    return shadowTaps(field,p,.47);
}


const float probeScale = 0.9166666666666666;
const float probeColumns = 12.0;
const float probeFace = 48.0;

uniform vec4 probes[3];

vec4 scenerySample(vec4 station, vec3 hit, float blur) {
    vec3 d = hit-station.xyz;
    vec3 a = abs(d);
    vec2 uv;
    float face;
    if (d.z > max(a.x,a.y)) {
        face = 4.;
        uv = d.xy/d.z;
    } else if (a.x > a.y) {
        face = d.x > 0. ? 0. : 1.;
        uv = vec2(d.y/d.x,d.z/a.x);
    } else {
        face = d.y > 0. ? 2. : 3.;
        uv = vec2(d.y > 0. ? -d.x : d.x,d.z)/max(a.y,.0001);
    }
    vec2 cell = vec2(5.*mod(station.w,probeColumns)+face, floor(station.w/probeColumns));
    // Unit 9 holds the district map only until the road has been drawn.
    vec2 pixel = (cell+.5+.5*probeScale*clamp(uv,-1.,1.))*probeFace;
    return textureLod(surrounds, pixel/vec2(textureSize(surrounds,0)), blur);
}

vec3 environmentLight(vec3 skyGround, vec3 ray, float gloss) {
    if (probes[2].y <= 0. || ray.z <= -.16) return skyGround;
    // Approximate parallax at street width, with a lower ceiling for gantries.
    vec3 hit = world + ray * mix(15.,6.,smoothstep(.15,.95,ray.z));
    float blur = 1.-smoothstep(.28,.95,gloss);
    vec4 a = scenerySample(probes[0],hit,blur);
    vec4 b = scenerySample(probes[1],hit,blur);
    vec4 local = mix(a,b,probes[2].x);
    // Premultiplied silhouettes retain sky colour through leaves and railings.
    float strength = probes[2].y*smoothstep(-.16,-.025,ray.z);
    return skyGround + strength*(local.rgb*mix(sunlight(),vec3(.90,.94,1.),storm.x)
                               - skyGround*local.a);
}

uniform bool nearShadows;
uniform bool mirrorAtlas;
uniform mat4 nearLight;

float carShadow(vec3 normal, float bias) {
    if (!nearShadows && !mirrorAtlas) return shadow(moving,sun_cars,bias);
    vec3 q = .5+.5*(nearLight*vec4(world,1.)).xyz;
    vec3 edge = abs(q-.5);
    float blend = mirrorAtlas ? 1. : smoothstep(.37,.485,max(max(edge.x,edge.y),edge.z));
    float wide = 1.;
    if (blend > 0.) {
        vec3 p = .5+.5*(sun_cars*vec4(world,1.)).xyz;
        if (max(abs(p.x-.5),abs(p.y-.5)) < .499) {
            p.x *= .5;
            p.z += bias;
            wide = shadowTaps(moving,p,.47);
        }
        if (blend >= 1.) return wide;
    }
    // The close camera is orthogonal, so its normal also gives the
    // depth gradient across a sloping receiver. Keep cast shadows thin
    // enough to separate the wishbones from the track and sidepods.
    vec3 axis = mat3(nearLight)*normal*4.;
    if (axis.z > 0.) axis = -axis;
    float texel = 1./float(textureSize(moving,0).y);
    q += axis*(.32 + 1.05*length(axis.xy))*texel;
    q.z -= .24*texel)DF_GLSL"
R"DF_GLSL(;
    vec2 slope = axis.xy/max(.22,-axis.z);
    float close = 0.;
    for (int y=-1; y<=1; ++y) {
        for (int x=-1; x<=1; ++x) {
            vec2 delta = vec2(x,y)*texel*1.12;
            vec3 p = q + vec3(delta,dot(delta,slope));
            p.x = .5+.5*p.x;
            close += float((2-abs(x))*(2-abs(y)))*texture(moving,p);
        }
    }
    return mix(close*.0625,wide,blend);
}

uniform int carFinish;
uniform mat4 model;
in vec3 partPosition;

uniform vec4 grime; // Left and right road spray, body rubber and wheel deposits.
uniform float grimeSeed;

// The road has finished with the rubber sampler by the time cars draw.
// Project in part space so the flecks stay put through cornering, tyre
// rotation and replay. Each car uses a different patch of the same tile.
vec4 deposits89(vec3 p, vec3 axis) {
    vec3 w = axis*axis;
    w *= w;
    w /= max(.001,w.x+w.y+w.z);
    vec2 seed = vec2(.618034,.38173)*grimeSeed;
    return texture(rubber,seed+p.yz)*w.x
         + texture(rubber,seed+vec2(-p.x,p.z+.13*p.x))*w.y
         + texture(rubber,seed+vec2(-p.x,p.y-.025*p.x))*w.z;
}

vec3 weathered89(vec3 colour, vec3 light, vec3 p, vec3 axis, bool tyre) {
    bool wheel = carFinish == 2;
    if (wheel) {
        if (grime.w <= 0.) return colour;
        vec4 dirt = deposits89(p*1.5,axis);
        float coat = grime.w*(.13+.43*dirt.r+.28*dirt.b);
        vec3 dust = tyre ? vec3(.28,.249,.216) : vec3(.245,.202,.16);
        colour = mix(colour, dust*light, coat);
        if (tyre) colour *= 1.-.65*grime.w*dirt.a;
        return colour;
    }
    if (carFinish != 3 || max(max(grime.x,grime.y),grime.z) <= 0.) return colour;
    // Keep the open cockpit, driver and visor clear. The intake above
    // the helmet and the shoulders of the tub still catch spray.
    if (p.x > -.24 && p.x < .48 && abs(p.y) < .225 && p.z > .47) return colour;
    float side = abs(p.y);
    float low = 1.-smoothstep(.08,.55,p.z);
    float front = smoothstep(.25,.9,axis.x);
    float nose = smoothstep(.55,1.9,p.x);
    float behind = (1.-smoothstep(.35,1.40,p.x))*smoothstep(.28,.73,side);
    float exposure = clamp(.09+.52*low+.44*front+.34*nose+.42*behind,0.,1.);
    float soil = mix(grime.x,grime.y,smoothstep(-.27,.27,p.y));
    vec4 dirt = deposits89(p,axis);
    vec4 splatter = deposits89(p*.57+vec3(.26,.53,.07),axis);
    float veil = .18+.66*dirt.r+.27*splatter.r+.39*(dirt.g-.5);
    float film = soil*exposure*veil;
    float mud = max(dirt.b,.83*splatter.b);
    vec3 dust = mix(vec3(.21,.17,.129),vec3(.58,.511,.405),dirt.r);
    float opacity = min(.88,.59*film + soil*(.22+.78*exposure)*mud);
    colour = mix(colour,dust*light,opacity);
    // Small marks appear first. Larger torn pieces and their streaks
    // become conspicuous later, especially on leading edges and sidepods.
    float wear = grime.z*(.16+exposure);
    // Vary the onset of each cluster so new chips appear as the car runs.
    float fine = smoothstep(.0,.37,wear-.49*(1.-splatter.r));
    float torn = smoothstep(.0,.45,wear-.81*(1.-dirt.r));
    float flecks = max(dirt.a*fine,splatter.a*torn);
    float smudge = wear*smoothstep(.64,.96,dirt.g)*(.16+.39*behind);
    return mix(colour,vec3(.066,.064,.061)*light,min(.96,flecks+smudge));
}

// One upload per shared wheel. Columns are wear, graining, blisters and
// geometry. The first three run from the inside shoulder to the outside.
uniform mat4 tyreState;

void tread89(inout vec3 base, inout vec3 sheen, vec3 p, float radius, float tread) {
    if (carFinish != 2 || tyreState[3].w == 0.) return;
    float face = smoothstep(.925,.995,radius/tyreState[3].x)*tread;
    // Only the running surface picks up abrasion. Keep rain channels,
    // exposed rims, lettering and collapsed punctures clear.
    if (face <= 0. || shine < .065) return;
    float across = p.y*tyreState[3].y;
    vec2 uv = vec2(atan(p.x,p.z)*.15915494,.43*across);
    uv += vec2(.618034,.3913)*tyreState[3].z;
    // Analytic angular derivatives avoid a blurry stripe at the atan seam.
    vec2 slope = vec2(p.z,-p.x)*(.15915494/(radius*radius));
    vec2 dx = vec2(dot(slope,dFdx(p.xz)),dFdx(uv.y));
    vec2 dy = vec2(dot(slope,dFdy(p.xz)),dFdy(uv.y));
    vec4 marks = textureGrad(coverage,uv,dx,dy)-.5;
    float shoulder = smoothstep(.02,.64,abs(across));
    vec3 weights = vec3(max(-sign(across),0.)*shoulder,1.-shoulder,
                        max(sign(across),0.)*shoulder);
    float wear = dot(tyreState[0].xyz,weights);
    float grain = dot(tyreState[1].xyz,weights);
    float blister = dot(tyreState[2].xyz,weights);
    float spot = tyreState[0].w;
    float pickup = tyreState[1].w;
    // The sim's flat spot pulse peaks at zero spin, with local -Z down.
    // Scuff one sector around that point and let it rotate with the hub.
    float skim = (1.-smoothstep(.068,.155,abs(p.x)/radius+.049*marks.g))
               * step(p.z,0.)*spot;
    float used = sqrt(wear);
    float torn = used*smoothstep(.39,.98,wear+1.21*marks.g+.31*marks.r);
    float rough = min(1.,grain*1.8+.84*torn+pickup*2.);
    // The less-used inner edge retains a narrow dark border. Streaks
    // overlap in the middle, breaking into rolls of rubber at the shoulder.
    float track = 1.-smoothstep(.57,.87,abs(across)+.095*marks.g-.11*used);
    float brush = .029 + .057*track + .28*marks.r + .16*marks.g;
    float relief = rough*marks.b*.35 + blister*marks.a*.42;
    float drag = skim*(.146+.27*marks.r+.09*marks.g);
    vec3 rubber = base + vec3(1.,.965,.90)*(used*brush + drag)
                + relief - .038*torn;
    // Scrubbed rubber loses its factory sheen, with light catching the
    // ragged edges of a rough patch and darkening the pits themselves.
    base = mix(base,max(vec3(.019),rubber),face);
    sheen *= 1.-face*min(.84,.38*used+.25*rough+.32*blister+.5*skim);
}


// The floor and the cars are separate draws. Unit zero holds the cockpit
// material tile for cars. Use the part's rest coordinates even on a spinning
// wheel, and mip-filter fine grain when the camera moves away.
vec4 grain89(vec3 p, vec3 axis) {
    vec3 w = axis*axis;
    w *= w;
    w /= max(.001,w.x+w.y+w.z);
    return texture(grass,p.yz)*w.x + texture(grass,p.zx)*w.y
         + texture(grass,p.xy)*w.z - .5;
}

vec3 reflection89(vec3 ray, float grey) {
    if (surface == 4) {
        // Diffuse walls, dark floor and long overhead lights in the garage.
        vec3 room = mix(vec3(.17,.18,.20),vec3(.57,.62,.70),smoothstep(-.18,.12,ray.z));
        vec2 ceiling = world.xy + ray.xy*(4.5-world.z)/max(.15,ray.z);
        float strip = 1.-smoothstep(.22,.66,abs(abs(ceiling.y)-2.7));
        return room + vec3(.77,.79,.8)*strip*smoothstep(.18,.45,ray.z);
    }
    vec3 sky = mix(skylight(ray),vec3(.98,.96,.92),
                   smoothstep(.45,.67,deck(cloudPoint(world,ray)))*.7*(1.-grey));
    vec3 env = mix(vec3(.135,.145,.15),sky,smoothstep(-.065,.095,ray.z));
    return environmentLight(env,ray,shine);
}

vec3 exterior89(vec3 base, vec3 nrm, vec3 eye, vec3 sun, vec3 tint, float lit, float grey) {
    vec3 local = partPosition;
    vec3 axis = nrm*mat3(model);
    vec3 ray = reflect(-eye,nrm);
    float facing = clamp(abs(dot(nrm,eye)),0.,1.);
    float rim = pow(1.-facing,3.);
    float lambert = max(0.,dot(nrm,sun));
    float glint = clamp(dot(ray,sun),0.,1.);
    float beam = lit*(1.-grey)*smoothstep(0.,.14,lambert);
    float gloss = clamp(shine,0.,1.);
    float radius = length(local.xz);
    // Distant parked wheels also carry the support)DF_GLSL"
R"DF_GLSL( radius in the model.
    bool wheel = carFinish == 2 || model[2].w != 0.;
    bool rubberTyre = wheel && radius > .171 && gloss < .33;
    bool glass = !wheel && gloss > .83;
    bool carbon = !wheel && (distance(base,vec3(20,28,38)/255.) < .004 ||
                             distance(base,vec3(24,33,43)/255.) < .004);
    bool alloy = wheel || (abs(gloss-.65)<.002 || abs(gloss-.41)<.002 || abs(gloss-.74)<.002);
    float up = clamp(.5+.5*nrm.z,0.,1.);
    vec3 fill = mix(vec3(.315,.325,.355),vec3(.705,.752,.825),up);
    vec3 key = vec3(.62,.59,.55)*tint*lambert*lit;
    vec3 sheen = vec3(0.);
    float reflectivity = 0.;
    if (rubberTyre) {
        // Circumferential scuffing, fine stipple, and the raised mould
        // lines on the sidewall. Leave the printed tyre marks on top.
        float tread = 1.-smoothstep(.35,.92,abs(axis.y));
        vec4 grain = grain89(local*5.5,axis);
        float y = local.y;
        // Stretch the brush channel along the running direction. Offset
        // the two projections so the scrubbed centre has no radial seam.
        float scrubbed = texture(grass,vec2(local.x*.85,y*3.7)).b
                       + texture(grass,vec2(local.z*.75,y*2.2+.27)).b - 1.;
        float support = abs(model[2].w);
        float dist = abs(radius/max(support,.001)-.895);
        float bead = 1.-smoothstep(.001,.009+fwidth(dist),dist);
        base *= .94 + .20*grain.r + .14*grain.g + tread*.23*scrubbed + .12*bead;
        float scrub = .5+.5*cos(y*50.);
        float wet = max(storm.y,smoothstep(.17,.29,gloss));
        sheen = vec3(.80,.89,1.)*(.055*rim + .018*up*tread);
        sheen += (.085+.045*scrub+.20*wet)*beam*pow(glint,8.+24.*wet);
        tread89(base,sheen,local,radius,tread);
        reflectivity = .11*wet*up;
    } else if (carbon) {
        vec2 sheet = abs(axis.z) > .6 ? local.xy : (abs(axis.x) > .6 ? local.yz : local.xz);
        vec2 bias = vec2(sheet.x+sheet.y,sheet.x-sheet.y);
        float twill = texture(grass,bias*10.).a-.5;
        base *= .96 + .94*twill;
        reflectivity = .044+.11*rim;
        sheen = vec3(.12)*beam*pow(glint,22.);
    } else if (alloy) {
        // Brushed, turned or painted hardware. Recess the brake bell in
        // the barrel while leaving the centre nut and rim lips polished.
        float grain = grain89(local*8.,axis).b;
        base *= 1.+grain*.17;
        if (wheel) base *= .74+.26*smoothstep(.045,.137,abs(local.y));
        reflectivity = gloss*(.16+.20*rim);
        sheen = vec3(1.,.97,.92)*beam*gloss*(.53*pow(glint,18.)+.92*pow(glint,88.));
    } else if (gloss < .24) {
        vec4 grain = grain89(local*13.,axis);
        base *= 1.+grain.r*.21;
        sheen = vec3(.047,.053,.062)*rim;
    } else {
        // A pigmented base beneath clear lacquer. The broad highlight
        // describes the moulding, the tight one belongs to the clear coat.
        float peel = grain89(local*6.,axis).r;
        base *= .98+.029*peel;
        float coat = smoothstep(.24,.63,gloss);
        reflectivity = glass ? .34+.45*rim : .022 + coat*(.064+.39*rim);
        float band = 1.-smoothstep(.0,.095,abs(ray.z-.085+.012*peel));
        sheen = vec3(.76,.88,1.)*band*(glass ? .19 : .095*coat);
        sheen += tint*beam*gloss*(.23*pow(glint,12.)+.97*pow(glint,103.));
    }
    vec3 result = base*(fill+key);
    if (reflectivity > 0.) result = mix(result,reflection89(ray,grey),reflectivity);
    result += sheen;
    result = weathered89(result,fill+key,local,axis,rubberTyre);
    // Keep the team colour in bright panels, even under white highlights.
    vec3 peak = max(vec3(0.),result-.78);
    return min(result,vec3(.78)) + .22*peak/(.22+peak);
}

in vec4 rotor;
uniform float discSpeed;

// rotor.w selects reflected light (0), the disc seen through the spokes
// (1), or the inboard assembly (3 +/- half the thickness in metres).
vec3 brakeLight(inout vec3 base) {
    float heat = rotor.x;
    bool inside = rotor.w > 2.;
    if (!inside && heat <= 0.) return vec3(0.);
    float r = inside ? length(rotor.yz) : rotor.y;
    // The wheel casting is mirrored about its centre. The inner recess
    // reflects the real vented rotor beside it, it isn't another hot face.
    bool recess = season89 && carFinish == 2 && rotor.z*tyreState[3].y < 0.;
    if (rotor.w < .5 || recess) {
        // Warm reflected light in the barrel and on the backs of the spokes.
        float bounce = smoothstep(.028,.07,r)*(1.-smoothstep(.12,.18,r));
        return vec3(.34,.056,.007)*bounce*heat*heat;
    }
    if (season89) {
        float width = fwidth(r);
        float grain = cos(1180.*r + 1.5*sin(316.*r))*(1.-smoothstep(.001,.004,width));
        float vent = 0.;
        if (inside) {
            // Radial cooling passages open at the perimeter. A pixel that
            // spans several slots sees the mean darkness of the openings.
            float edge = abs(rotor.w-3.);
            float angle = atan(rotor.z,rotor.y);
            float span = length(fwidth(rotor.yz));
            float holes = smoothstep(-.34,.10,cos(40.*angle));
            float blur = max(smoothstep(.004,.013,span),smoothstep(2.,21.,abs(discSpeed)));
            vent = (1.-smoothstep(.006,.010,edge))
                 * mix(holes,.55,blur);
        }
        base *= (.95+.12*grain)*(1.-.83*vent);
        // The carbon face heats most in the pad track, with a cooler bell
        // and two narrow shoulders. Keep the slot walls darker at full heat.
        float swept = smoothstep(.057,.074,r)*(1.-.33*smoothstep(.112,.131,r));
        float streak = .045*sin(495.*r)*(1.-smoothstep(.003,.009,width));
        float t = heat*swept*(.98+.024*grain+streak);
        return vec3(1.52*t,.60*t*t,.082*t*t*t)*(1.-.78*vent);
    }
    // The swept band runs hotter than the bell and the outer edge. Progress
    // through dull red to bright orange, independent of the solar shadows.
    float band = smoothstep(.055,.09,r)*(1.-smoothstep(.114,.148,r));
    float t = heat*(.69+.31*band);
    return vec3(1.48*t, .57*t*t*t, .061*t*t*t*t);
}

// Classify the painted turf, since the road coverage mask also includes
// city footpaths, gravel traps, the lake and paved runoff between the walls.
float turfMask(vec3 base) {
    return smoothstep(.10,.205,base.g-base.b) * smoothstep(-.095,-.025,base.g-base.r)
           * (1.-smoothstep(.68,.80,base.g));
}

// Supply explicit gradients at the turf boundary. Keep the cut grass still
// on the ground and let the mip chain resolve it into colour in the distance.
vec3 cutGrass(vec3 base, float edge, float patch, float tuft, mat2 grad) {
    vec2 p = world.xy;
    float field = textureGrad(turbulence,p*.00051,grad[0]*.00051,grad[1]*.00051).r-.5;
    float tufts = textureGrad(turbulence,p*.011,grad[0]*.011,grad[1]*.011).r-.5;
    float dry = smoothstep(-.31,.42,field*.53+patch*.48+tufts*.32+tuft*.17+base.r-base.g);
    vec3 lawn = base * mix(vec3(.80,.86,.95),vec3(1.12,.96,.97),dry);
    lawn += vec3(.088,.086,.054)*(tufts+.65*patch+.55*tuft);
    // Alternate passes of the mower follow the lateral coordinate of the
    // street mesh. Fade out before the survey ends on the park side.
    if (adelaide) {
        float across = abs(paint.z-8.);
        float mapped = smoothstep(.97,.995,dot(paint.xy,paint.xy));
        float swath = sin(2.68*across+.12*tufts);
        lawn *= 1.+.052*mapped*(1.-smoothstep(9.8,11.8,across))*smoothstep(-.5,.5,swath);
    }
    float width = max(length(grad[0]),length(grad[1]));
    if (width < .24) )DF_GLSL"
R"DF_GLSL({
        mat2 turn = mat2(.48,.65,-.65,.48);
        float blade = textureGrad(turbulence,p,grad[0],grad[1]).g-.5;
        float thatch = textureGrad(turbulence,turn*p,turn*grad[0],turn*grad[1]).g-.5;
        lawn += vec3(1.,1.,.71)*(.43*blade+.30*thatch)*(1.-smoothstep(.05,.24,width));
    }
    // A thin, irregular strip of exposed soil at the edge of the asphalt.
    float wear = smoothstep(.32,.50,edge+.084*tufts+.05*tuft);
    lawn = mix(lawn,vec3(.48,.421,.286)+.14*(patch+tufts+tuft),wear*.74);
    return lawn*(1.-.16*storm.y);
}

vec3 barkColour(vec3 wood) {
    // Continuous grain around each trunk, with broad shedding patches on
    // the paler gums and narrow darker channels in the rough stocking.
    vec2 p = world.xy + vec2(.087,-.095)*world.z;
    p += .074*sin(1.85*world.z+world.xy*.61);
    float peel = texture(turbulence,p*.014).r;
    vec2 grain = p + vec2(.026,-.038)*peel;
    float fibre = texture(turbulence,grain*.084).r;
    float crack = texture(turbulence,grain*.258).r;
    float flake = smoothstep(.49,.67,peel+.18*(fibre-.5));
    wood *= .87+.24*flake+.30*(fibre-.5)+.29*(crack-.5);
    wood -= vec3(.092,.077,.065)*(1.-smoothstep(.11,.32,fibre+.21*(crack-.5)));
    return wood*(1.-.18*storm.y);
}


float leafLight(float lit, float bias) {
    vec3 p = (sun_static * vec4(world,1)).xyz*.5 + .5;
    float leaves = textureLod(canopy,p.xy,0.).r;
    if (leaves < .01) return lit;
    p.z += bias;
    // Stagger the wider penumbra with the inner samples. Light passing
    // through the leaves moves a little with the same breeze as the branches.
    float soft = shadowTaps(permanent,p,1.42);
    vec2 q = world.xy + .08*wind*sin(dot(world.xy,wind)*.21-storm.w*2.31);
    float gaps = textureLod(turbulence,q*.005,0.).r*.63 +
                 textureLod(turbulence,q*.013,0.).r*.37;
    float light = .06 + .56*smoothstep(.42,.82,gaps);
    return mix(lit, mix(mix(lit,soft,.51),1.,light), leaves);
}

float grit(vec2 p) {
    vec3 a = fract(p.xyx * vec3(.1031,.1030,.0973));
    a += dot(a,a.yzx+33.33);
    return fract((a.x+a.y)*a.z);
}

float grain(vec2 p) {
    vec2 q=floor(p), f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(grit(q),grit(q+vec2(1,0)),f.x),
               mix(grit(q+vec2(0,1)),grit(q+1.),f.x),f.y);
}


const vec4 circuitRect = vec4(-296, 5, 444, 15);
const vec4 serviceRect = vec4(-102, -4, 204, 12);
const float compactSlab = 1.125;
const float serviceTar = 1.375, servicePaint = 1.4375;

// Coordinates and gradients are in metres along/across the lane. Use the
// weather noise's red channel and its mip chain even at grazing angles.
float pitNoise(vec2 p, mat2 d, vec2 scale) {
    return textureGrad(turbulence,p*scale,d[0]*scale,d[1]*scale).r-.5;
}

struct PitWear {
    float cloud;
    float grain;
    float fleck;
    float streak;
};

PitWear pitWear(vec2 p, mat2 d) {
    float broad = pitNoise(p,d,vec2(.0024,.0036));
    float fine = pitNoise(p,d,vec2(.013,.020));
    float gravel = pitNoise(p,d,vec2(.061));
    float sand = pitNoise(p,d,vec2(.31));
    float streak = pitNoise(p,d,vec2(.006,.19));
    return PitWear(broad+.56*fine, gravel+.76*sand, fine+.52*gravel, streak);
}

// Integrate the saw cut over the pixel width. Dirty edges give way to
// a chipped pale lip and the recessed seal at the centre.
float slabJoint(float dist, float pixelWidth) {
    float aa = max(.002,pixelWidth);
    float seal = clamp((dist+.012)/aa+.5,0.,1.)-clamp((dist-.012)/aa+.5,0.,1.);
    float edge = 1.-smoothstep(.002,.014+aa,abs(dist-.026));
    return .39*seal + (.085*(1.-smoothstep(.01,.16,dist))-.10*edge)
                      *(1.-smoothstep(.035,.19,aa));
}

vec3 pitSlab(vec3 base, vec2 p, mat2 d, vec2 size, vec2 origin, PitWear w) {
    vec2 cell = (p-origin)/size;
    vec2 nearEdge = abs(fract(cell+.5)-.5)*size;
    vec2 pixelSize = abs(d[0])+abs(d[1]);
    float dist = max(0.,min(nearEdge.x,nearEdge.y)+w.grain*.011);
    float joint = slabJoint(dist,nearEdge.x < nearEdge.y ? pixelSize.x : pixelSize.y);
    float broom = pitNoise(p,d,vec2(.38,.014));
    float tint = grit(floor(cell)+31.)-.5;
    base += tint*vec3(.062,.050,.035);
    base += w.cloud*.082 + w.grain*.103 + broom*.066;
    base -= .067*smoothstep(.31,.65,-w.grain);
    return base*(1.-joint);
}

// Oil wicked into the concrete, darkest around a few old drops. Modulate
// the tide line at two scales and break up the polished tyre paths.
vec3 pitScrub(vec3 base, vec2 p, vec2 local, float rubber, float footprint, PitWear w) {
    vec2 q = local - vec2(-.64,.06);
    float engine = 1.-smoothstep(.18,1.38,length(q*vec2(.87,1.5))+.28*w.cloud);
    float tools = 1.-smoothstep(.15,1.50,length(vec2(q.x*.43,abs(local.y)-1.65)));
    float spots = smoothstep(.16,.47,-w.fleck+.16*w.cloud);
    float stain = engine*(.11+.31*spots) + tools*(.035+.18*spots);
    // Old droplets below the engine and tools. Offset the centres from the
    // tile grid, keeping the entire irregular rim inside the same cell.
    vec2 cell = p*3.2;
    vec2 id = floor(cell);
    vec2 centre = .25+.5*vec2(grit(id+19.),grit(id-37.));
    float radius = .035+.16*grit(id+52.);
    float dist = length(fract(cell)-centre)+.057*w.grain;
    float aa = .018+footprint*1.6;
    float drop = 1.-smoothstep(radius-aa,radius+aa,dist);
    float nearby = max(engine,tools)*smoothstep(.47,.88,grit(id-4.));
    stain += nearby*drop*(.37+.24*smoothstep(.35,.86,dist/radius))
                     *(1.-smoothstep(.026,.11,footprint));
    base *= 1.-vec3(.91,.97,1.)*stain;
    float pressure = clamp(.87+.57*w.streak+.48*w.cloud+.32*w.grain, .25,1.42);
    return mix(base,vec3(.095,.094,.092),rubber*pressure);
}

float pitPaint(PitWear w) {
    return clamp(.92+.12*w.cloud+.15*w.grain-.49*smoothstep(.30,.59,w.grain),.31,1.);
}

// Recessed steel channel in front of the garage sills. Merge the bars to
// their average as they recede instead of flickering along the pit straight.
vec3 pitDrain(vec3 base, vec2 p, mat2 d, PitWear w) {
    float y = abs(p.y-18.62);
    vec2 aa = vec2(.003)+.5*(abs(d[0])+abs(d[1]));
    float rim = 1.-smoothstep(.11-aa.y,.11+aa.y,y);
    float centre = 1.-smoothstep(.084-aa.y,.084+aa.y,y);
    float bar = smoothstep(.012-aa.x,.012+aa.x,abs(mod(p.x,.054)-.027));
    bar = mix(bar,.55,smoothstep(.008,.029,aa.x));
    float gap = abs(fract(p.x+.5)-.5);
    float rail = 1.-smoothstep(.017-aa.x,.017+aa.x,gap);
    float iron = mix(.38,mix(.092,.31,max(bar,rail)),centre)+.09*w.grain;
    base *= .81+.19*smoothstep(.11,.25,y);
    return mix(base,iron*vec3(.97,.98,1.),rim*(1.-smoothstep(.10,.51,aa.y)));
}

// Decal unit 12 is free during the circuit floor pass. A single straight
// frame covers the split, the working lane and the chevrons beyond pit out.
uniform vec4 pitFrame;
uniform vec3 pitBoxes;
void circuitPit(inout vec3 base, inout float marking, inout float roughness,
                mat2 worldGrad, vec2 ground) {
    mat2 frame = mat2(pitFrame.z, -pitFrame.w, pitFrame.w, pitFrame.z);
    vec2 p = frame*(world.xy-pitFrame.xy);
    vec2 scale = 1./circuitRect.zw;
    vec2 uv = (p-circuitRect.xy)*scale;
    if (any(lessThan(uv,vec2(0.))) || any(greaterThan(uv,vec2(1.)))) return;
    mat2 d = frame*worldGrad;
    vec2 ink = textureGrad(decals,uv,d[0]*scale,d[1]*scale).rg;
    bool lane = p.x >= -212. && p.x <= 48. && p.y > 8. && p.y < 19.1;
    if (!lane && max(ink.r,ink.g) < .001) return;
    PitWear w = pitWear(p,d);
    if (lane) {
        if (p.y >= 12.9 && p.x >= -203. && p.x < 26.) {
            )DF_GLSL"
R"DF_GLSL(vec2 size = vec2(4.,2.);
            vec3 slab = pitSlab(vec3(.605,.597,.565),p,d,size,vec2(-202.,12.9),w);
            float centre = pitBoxes[0];
            for (int i=1; i<3; ++i)
                if (abs(p.x-pitBoxes[i]) < abs(p.x-centre)) centre = pitBoxes[i];
            vec2 box = vec2(p.x-centre,p.y-15.5);
            float stop = 1.-smoothstep(1.7,4.8,abs(box.x));
            float scrub = 1.-smoothstep(.08,.28,abs(abs(box.y)-.80)+.06*w.cloud);
            slab = pitScrub(slab,p,box,.23*stop*scrub,max(length(d[0]),length(d[1])),w);
            if (p.y > 18.3) slab = pitDrain(slab,p,d,w);
            base = mix(slab,vec3(.91,.88,.78),ground.y*pitPaint(w));
            roughness = clamp(.58+.21*w.cloud-.12*stop*scrub,.32,.81);
        } else if (p.y < 12.9) {
            float wheel = 1.-smoothstep(.08,.48,abs(abs(p.y-11.)-.80)+.07*w.cloud);
            float blend = smoothstep(8.2,8.8,p.y)*smoothstep(-203.,-193.,p.x)
                        * (1.-smoothstep(16.,26.,p.x));
            vec3 tar = base*.87 + w.cloud*.047 + w.grain*.062;
            base = mix(base,tar*(1.-wheel*(.10+.14*w.streak)),blend*(1.-ground.y));
            if (p.y < 9.3) {
                vec3 gutter = pitSlab(vec3(.45,.442,.424),p,d,vec2(4.,2.),vec2(0.,8.),w);
                gutter *= .56+.44*smoothstep(8.02,8.42,p.y);
                base = mix(base,gutter,ground.x);
            }
        }
    }
    float coverage = pitPaint(w);
    base = mix(base,vec3(.97,.71,.13),coverage*ink.r);
    base = mix(base,vec3(.94,.91,.80),coverage*ink.g*(p.y < 13. || abs(p.x)<.3 ? 1. : .70));
    marking = max(marking,max(ink.r,ink.g)*coverage);
}

// The virtual apron uses local metres. Its static floor batch has explicit
// finish tags, so the crew, equipment and inspection stand stay untouched.
vec3 servicePit(vec3 base, float tag) {
    vec2 p = world.xy;
    mat2 d = mat2(dFdx(p),dFdy(p));
    float footprint = max(length(d[0]),length(d[1]));
    PitWear w = pitWear(p,d);
    if (abs(tag-servicePaint) < .01)
        return base*pitPaint(w) + .035*w.grain;
    bool compact = abs(tag-compactSlab) < .01;
    float rubber;
    if (compact) {
        rubber = .45*(1.-smoothstep(.08,.29,abs(abs(p.y)-.72)+.04*w.cloud))
                    *(1.-smoothstep(2.,6.,abs(p.x)));
    } else {
        vec2 scale = 1./serviceRect.zw;
        vec2 uv = (p-serviceRect.xy)*scale;
        rubber = textureGrad(paving,uv,d[0]*scale,d[1]*scale).r;
    }
    if (abs(tag-serviceTar) < .01) {
        base += w.cloud*.083 + w.grain*.162;
        return pitScrub(base,p,p,rubber*.54,footprint,w);
    }
    vec2 size = compact ? vec2(2.,1.5) : vec2(4.,2.);
    vec2 origin = compact ? .5*size : vec2(2.,0.);
    base = pitSlab(base,p,d,size,origin,w);
    vec2 local = p;
    if (!compact && abs(p.x)>6.)
        local = vec2(mod(p.x+6.,12.)-6.,p.y+1.08);
    float load = .29+.31*(1.-smoothstep(2.,9.,abs(p.x)));
    return pitScrub(base,p,local,rubber*load,footprint,w);
}

// The leaf coordinates are free on cast surfaces. X follows the road in
// metres, Y runs up the block or over the kerb, Z selects the finish.
vec3 wornSlab(vec3 base, vec3 slab, bool printed) {
    vec2 p = slab.xy;
    bool kerb = slab.z < .5;
    bool cap = slab.z > 1.5;
    vec2 pixel = max(fwidth(p),vec2(.0005));
    float detail = 1.-smoothstep(.06,.24,max(pixel.x,pixel.y));
    // A staggered grain on the two sides of the circuit. Anchor it in the
    // material so surface scars stay still through hills and camera cuts.
    vec2 q = p + world.xy*vec2(.055,.018);
    float stain = texture(turbulence,q*vec2(.0023,.008)).r;
    float stone = texture(turbulence,q*.061).r;
    float sand = texture(turbulence,q*.43).r;
    float mottling = .25*(stone-.5)+.27*(sand-.5);
    float width = kerb ? 2. : 4.;
    float joint = mod(p.x+width*.5,width)-width*.5;
    float edge = min(p.y,1.-p.y);
    float distance = min(edge,abs(joint));
    float chips = .62*stone + .38*sand;
    float fade = 1.-smoothstep(.0,.09,distance);
    vec3 aggregate = vec3(.65,.63,.57) * (.91+mottling);
    float wear = .0;
    if (kerb) {
        // The raised shoulder loses paint first. Dark tyre streaks follow
        // the ramp, drifting in and out as the racing line clips the crest.
        float crest = abs(p.y-.34);
        float shoulder = 1.-smoothstep(.01,.19,crest);
        float tread = texture(turbulence,vec2(p.x*.0038,p.y*.27+stain*.014)).r;
        float pass = p.y-.29+.19*(stain-.5)+.09*sin(.78*p.x);
        float rubber = (1.-smoothstep(.045,.27,abs(pass))) * smoothstep(.14,.76,stain);
        wear = smoothstep(.71,.84,chips+.21*fade+.16*shoulder+.08*rubber);
        base = mix(base,aggregate,wear*detail);
        base *= .97 + mottling*.86 + .13*(stain-.5);
        base *= 1.-rubber*(.21+.38*tread) - .11*fade;
        base += vec3(.065,.058,.042)*shoulder*detail;
    } else {
        // Broad water stains and vertical runoff below the concrete cap.
        float runoff = texture(turbulence,q*vec2(.047,.0021)).r;
        float damp = (1.-smoothstep(.0,.33,p.y+.10*(stain-.5)));
        float lip = smoothstep(.68,1.,p.y);
        float dirt = cap ? .07*fade : damp*(.26+.22*runoff)+lip*.21*runoff;
        base *= 1.+.20*(stain-.5)+mottling*.72-.09*fade-dirt;
        wear = smoothstep(.76,.87,chips+.21*fade+.08*damp);
        base = mix(base,aggregate,wear*detail*(printed ? .56 : .50));
        if (!cap) {
            // Localised tyre transfer at axle height. Long black rubs are
            // broken up by the pores of the cast face.
            float scrape = texture(turbulence,vec2(p.x*.003,p.y*.32+.011*stain)).r;
            float centre = .34+.09*sin(.83*p.x)+.08*(stone-.5);
            float band = 1.-smoothstep(.035,.18,abs(p.y-centre));
            float hit = smoothstep(.56,.80,stain+.11*(runoff-.5))*band;
            base = mix(base,vec3(.09,.087,.077),hit*(.17+.67*scrape));
            // Recessed form ties near either end of each precast block.
            vec2 tie = vec2(abs(joint)-.31,p.y-.78);
            float hole = 1.-smoothstep(.012,.022+pixel.x*.45,length(tie));
            base *= 1.-.66*hole*detail*(printed ? .42 : 1.);
        }
    }
    // The narrow joint has a recessed seam and a lighter bevel. Integrate
    // its width at grazing angles rather than drawing a line a pixel wide.
    float radius = kerb ? .009 : .014;
    float aa = pixel.x*.62;
    float seam = (1.-smoothstep(radius-aa,radius+aa,abs(joint))) * min(1.,radius/aa);
    float bevel = 1.-smoothstep(.003,.014+aa,abs(joint-radius-.011));
    return base*(1.-.59*seam) + vec3(.105,.099,.088)*bevel*detail;
}

// The surface model supplies local concentration. Scatter individual rubber
// fragments in world space so they stay put between cameras and through rain.
float looseRubber(vec2 p, float amount, float footprint) {
    float close = 1.-smoothstep(.024,.15,footprint);
    float distant = amount*.15;
    if (close <= 0. || amount <= .002) return distant;
    vec2 tile = floor(p*6.);
    float seed = grit(tile);
    vec2 centre = .22 + .56*vec2(grit(tile+13.7),grit(tile+44.1));
    vec2 q = fract(p*6.)-centre;
    float radius = .09+.16*seed;
    float edge = clamp(footprint*3.,.015,.27);
    float fleck = 1.-smoothstep(radius-edge,radius+edge,length(q));
    float visible = smoothstep(-.06,.06,sqrt(amount)-grit(tile+8.1));
    return mix(distant, .05*amount+.78*fleck*visible, close);
}

// A stationary field of torn rubber. Increasing the local concentration
// reveals more pieces w)DF_GLSL"
R"DF_GLSL(ithout relocating the ones already on the asphalt.
float chips89(vec2 cell, float density, float pixelWidth, vec2 light) {
    vec2 id = floor(cell);
    float presence = smoothstep(-.048,.048,density-grit(id+21.3));
    if (presence <= 0.) return 0.;
    vec2 q = fract(cell)-.26-.48*vec2(grit(id+14.4),grit(id+49.3));
    vec2 axis = normalize(vec2(grit(id+6.1),grit(id+81.9))-.4999);
    float size = .074+.141*grit(id+37.2);
    vec2 narrow = vec2(-axis.y,axis.x);
    // Each piece is a short, kinked strip. A tighter bright edge faces
    // the light and a soft contact shadow falls just beyond the dark lip.
    float u = dot(q,axis);
    float v = dot(q,narrow)+.29*abs(u);
    float r = length(vec2(u, v*(1.28+1.05*grit(id+2.7))));
    float edge = clamp(.56*pixelWidth,.012,.38);
    float chip = 1.-smoothstep(size-edge,size+edge,r);
    float shadow = 1.-smoothstep(.5*size,1.45*size+edge,length(q+.039*light));
    float glint = smoothstep(.02,.16,dot(q,light))*(1.-smoothstep(.03,.41,pixelWidth));
    return presence*(.19*shadow+chip*(.66-.34*glint));
}

float marbles89(vec2 p, float amount, float footprint, vec2 light) {
    if (amount <= .001) return 0.;
    float density = pow(amount,.65);
    // Clumps at two scales, fading to their average coverage when a
    // single pixel spans several pieces in a long or grazing view.
    float clump = grain(p*1.8);
    density *= .54+.93*clump;
    float haze = density*.108;
    float nearWeight = 1.-smoothstep(.025,.20,footprint);
    if (nearWeight <= 0.) return haze;
    mat2 turn = mat2(.8,.6,-.6,.8);
    float torn = chips89(turn*p*5.4,density,footprint*5.4,turn*light);
    float fine = chips89(p*10.2+.17,density*.65,footprint*10.2,light);
    float close = min(.91,max(torn,.72*fine)+density*.018);
    return mix(haze,close,nearWeight);
}

// The simulation's water grid contains tyre displacement, local drainage and
// evaporation. A thin film darkens the road before it becomes reflective.
vec3 puddles(vec3 base, vec3 normal, vec3 eye, float wet, float range,
             float roughness, float marking) {
    float grazing = 1.-clamp(dot(normal,eye),0.,1.);
    float broken = grain(world.xy*.78)+.45*grain(world.xy*3.7);
    // Fresh seal fills sooner than the pores between exposed stones.
    float pool = smoothstep(.26,.92,wet*(1.03-.17*roughness) + .32*(broken-.68));
    vec3 asphalt = base*mix(vec3(1.),vec3(.39,.46,.55),smoothstep(.0,.68,wet));
    vec3 ray = reflect(-eye,normal);
    float clouds = deck(cloudPoint(world,ray));
    vec3 reflected = mix(skylight(ray), vec3(.93,.95,.96),
                         smoothstep(.43,.71,clouds)*(.55-.38*storm.x));
    if (has_mirror && pool>.004) {
        // The mirror pass uses the tangent plane through the followed car.
        // On crests fade back to sky reflection as the road leaves that plane.
        vec4 clip = mirror_camera * vec4(world,1.);
        vec2 uv = .5+.5*clip.xy/max(.01,clip.w);
        float wave = grain(world.xy*vec2(3.4,5.3)+storm.w*.9)-.5;
        float jitter = grain(world.xy*16.)-.5;
        float textureBreakup = mix(.80,1.24,roughness*(1.-.72*pool));
        uv += vec2(.006*jitter,.010*wave+.019*jitter) * (.54+storm.y)*textureBreakup;
        float fade = 1.-smoothstep(.2,2.4,abs(dot(plane,vec4(world,1.))));
        float edge = max(abs(uv.x-.5),abs(uv.y-.5));
        fade *= 1.-smoothstep(.45,.5,edge);
        vec4 obj = texture(reflection,uv);
        vec2 r = vec2(.0018,.006)*textureBreakup;
        obj = .4*obj+.3*(texture(reflection,uv+r)+texture(reflection,uv-r));
        reflected = reflected*(1.-fade*obj.a) + obj.rgb*fade;
    }
    float intensity = pool*(.14+.54*grazing*grazing)+wet*.09*grazing;
    vec3 pavement = mix(asphalt,reflected,intensity);
    if (storm.y>0. && range<30.) {
        // Raindrops momentarily break up the reflected highlights.
        vec2 p=mat2(.94,.34,-.34,.94)*world.xy*3.35;
        vec2 cell=floor(p);
        float seed=grit(cell);
        float phase=fract(seed+storm.w*1.85);
        vec2 centre=.25+.5*vec2(grit(cell+36.),grit(cell-22.));
        float d=length(fract(p)-centre);
        float ring=1.-smoothstep(.009,.064,abs(d-phase*.36));
        pavement += vec3(.17,.21,.24)*ring*(1.-phase)*step(.78,seed)*storm.y*wet;
    }
    // The pale grid boxes and edge paint remain visible under the film.
    return mix(pavement,base,.56*max(marking,smoothstep(.37,.64,base.r)));
}

// Filter both sides of the paint, so a subpixel stripe contributes only
// the fraction of the pixel it covers. The ramp saturates at 0 and 1.
vec2 roadCoverage(float d, float width) {
    float aa = clamp(.60*width,.012,.26);
    float edge = max(.03,aa);
    float lawn = 1.-smoothstep(.5-edge,.5+edge,d);
    float stripe = smoothstep(.62-aa,.62+aa,d)-smoothstep(.74-aa,.74+aa,d);
    return vec2(lawn,stripe);
}

vec2 roadPixel(vec2 uv, float d) {
    vec2 stepUV = dFdy(uv);
    float depth = length(stepUV*extent);
    float across = abs(dFdx(d));
    vec2 result = roadCoverage(d,across+abs(dFdy(d)));
    // Near the horizon a single row can span metres down the road.
    // Integrate along that direction without blurring across the track.
    if (depth > .45) {
        const int steps = 8;
        vec2 sum = vec2(0.);
        float a = textureLod(coverage,uv-.5*stepUV,0.).r;
        for (int i=1; i<=steps; ++i) {
            float b = textureLod(coverage,uv+(float(i)/float(steps)-.5)*stepUV,0.).r;
            sum += roadCoverage(.5*(a+b),across+abs(b-a));
            a = b;
        }
        result = mix(result,sum/float(steps),smoothstep(.45,.75,depth));
    }
    return result;
}

// The first rows of the rubber atlas hold one (x,y) byte pair per world
// tile. Sample inside the duplicated border, including on exact tile seams.
float rubberAt(vec2 p) {
    if (any(lessThan(p,vec2(0.))) || any(greaterThanEqual(p,extent))) return 0.;
    vec2 tile = p/rubberLayout.x;
    ivec2 address = ivec2(tile)*ivec2(2,1);
    vec2 slot = round(255.*vec2(texelFetch(rubber,address,0).r,
                                texelFetch(rubber,address+ivec2(1,0),0).r));
    if (slot.x == 255.) return 0.;
    float pitch = rubberLayout.y;
    vec2 pixel = slot*pitch + vec2(1.,1.+rubberLayout.z) + fract(tile)*(pitch-2.);
    return textureLod(rubber,pixel/vec2(textureSize(rubber,0)),0.).r;
}

float tyreMarks(vec2 p) {
    // In a grazing view one pixel can straddle a whole tyre. Integrate
    // along the longer axis of the pixel before fading into distant wear.
    vec2 dx = dFdx(p), dy = dFdy(p);
    vec2 stepXY = dot(dx,dx) > dot(dy,dy) ? dx : dy;
    float span = length(stepXY);
    if (span > 1.) return 0.;
    float centre = rubberAt(p);
    if (span < .06) return centre;
    vec2 d = stepXY/3.;
    float mean = (rubberAt(p-d) + centre + rubberAt(p+d))/3.;
    return mix(centre,mean,smoothstep(.06,.12,span))*(1.-smoothstep(.38,1.,span));
}

// adelaide_paving stores station as a unit circle across the timing loop.
// Differentiate before folding it into the twelve overlapping atlas rows.
float streetDetail() {
    float lap = pavingLayout.x, span = pavingLayout.y;
    float width = pavingLayout.z, pad = pavingLayout.w;
    float s = fract(atan(paint.y,paint.x)/6.28318530718)*lap;
    float row = floor(s/span);
    vec2 metres = vec2(s-row*span+pad, row*width+paint.z);
    vec2 scale = 1./vec2(span+2.*pad, width*lap/span);
    vec2 tangent = vec2(-paint.y,paint.x)*(lap/6.28318530718);
    vec2 dx = vec2(dot(tangent,dFdx(paint.xy)),dFdx(paint.z))DF_GLSL"
R"DF_GLSL();
    vec2 dy = vec2(dot(tangent,dFdy(paint.xy)),dFdy(paint.z));
    float detail = textureGrad(paving,metres*scale,dx*scale,dy*scale).r-128./255.;
    return detail*(1.-smoothstep(1.0,4.2,max(length(dx),length(dy))));
}

// On a surveyed circuit the floor carries cos/sin of distance along the
// lap and the signed distance across the road in metres. Sealed joins,
// roller marks and old repairs stay anchored to the route under braking.
vec3 localGround(vec2 p) {
    if (circuitRound==3) return vec3(.535,.505,.463);
    if (circuitRound==5) {
        vec2 block = abs(fract((p-vec2(64.,35.))/vec2(104.,121.))-.5);
        return mix(vec3(.54,.507,.465),vec3(.407,.409,.396),smoothstep(.41,.43,max(block.x,block.y)));
    }
    if (circuitRound==14) return vec3(.71,.59,.39);
    if (circuitRound==7 || circuitRound==10 || circuitRound==13) return vec3(.616,.567,.335);
    if (circuitRound==4) return vec3(.56,.552,.321);
    if (circuitRound==9 || circuitRound==11 || circuitRound==12) return vec3(.352,.481,.261);
    return vec3(.434,.54,.29);
}

vec3 roadFinish(vec3 base,float footprint,float chips,float binder,inout float rough) {
    float road = dot(paint.xy,paint.xy);
    if (road<.45 || abs(paint.z)>11.5 || footprint>1.36) return base;
    float s = fract(atan(paint.y,paint.x)*.15915494309)*surveyLength;
    float t = paint.z;
    float fine = 1.-smoothstep(.07,.69,footprint);
    float soft = 1.-smoothstep(.55,1.36,footprint);
    bool street = circuitRound==3 || circuitRound==5;
    // The roller overlaps on a winding line. Long patched strips appear
    // more often along the gutter and on temporary street circuits.
    float period = street ? 18.4 : 49.;
    float drift = sin(s*.029)*.19+sin(s*.069)*.043;
    float seam = abs(fract((t+drift)/3.61+.5)-.5)*3.61;
    float lap = floor((t+drift)/3.61);
    float block = floor((s+lap*8.15)/period);
    float segment = fract((s+lap*8.15)/period);
    float shade = grit(vec2(block,lap+float(circuitRound)));
    float stone = grain(world.xy*2.31)-.5;
    float inside = abs(fract((t+drift)/3.61)-.5);
    float stain = smoothstep(.42,.94,shade);
    float covered = (1.-smoothstep(.35,.39,inside+.046*stone))
                    * (1.-smoothstep(.36,.37,abs(segment-.5)+.009*stone));
    float patch = covered*stain;
    float seal = (1.-smoothstep(.012,.057,seam+.037*stone))*(.57+.42*shade);
    float join = 1.-smoothstep(.009,.058,abs(segment-.127+stone*.001)*period);
    float edge = smoothstep(3.6,5.7,abs(t));
    float roll = -.035*seal-.044*join;
    float mottling = stone*.053 + binder*.083 + chips*.064;
    float repair = (street?.087:.054)*patch;
    base += fine*(roll+mottling)-soft*repair*vec3(1.,.96,.906);
    base += soft*((shade-.5)*.033 + edge*(.02+.018*stone))*vec3(1.,.92,.78);
    rough = clamp(rough + fine*.17*stone - .24*patch - .13*seal*fine,.29,.91);
    return base;
}

void main() {
    vec3 albedo = paint;
    bool flag = audience && shine < 0.;
    if (flag) albedo = texture(fan_flags, leafUV).rgb;
    // Polish 2 selects the driver's atlas. Hair carries the distance
    // across the lock above 4. Fade subpixel fibres to avoid shimmer.
    bool hair = shine > 3.;
    bool driver = shine > 1.5 && !hair;
    if (driver) albedo = texture(decals, paint.xy).rgb;
    if (hair) {
        float u = shine - 4.;
        float width = fwidth(u);
        float fine = sin(6.283185*u + 1.35*sin(2.37*u));
        float streak = sin(2.51*u + .92*sin(.78*u));
        albedo *= 1. + .13*fine*(1.-smoothstep(.12,.46,width))
                     + .10*streak*(1.-smoothstep(.28,1.05,width));
    }
    // Allow for rounding in perspective interpolation, even for a constant tag.
    bool foliage = !audience && shine < -1.5 && shine > -2.5;
    bool spray = foliage && leafUV.z >= 0.;
    bool blades = spray && leafUV.z > 7.5;
    bool bark = !audience && shine < -2.5;
    vec3 eye = perspective ? normalize(eye_position-world) : to_eye;
    if (surface == 6 || surface == 7) {
        // The canopy and visor are convex. Only their near faces reflect
        // the environment, leaving the centre clear.
        vec3 outward = normalize(n);
        float facing = dot(outward, eye);
        if (facing <= 0.) discard;
        float edge = pow(1.-min(facing,1.),3.);
        vec3 r = reflect(-eye,outward);
        vec3 sky = mix(skylight(r),vec3(.98,.96,.92),
                       smoothstep(.45,.67,deck(cloudPoint(world,r)))*.7*(1.-storm.x));
        vec3 env = mix(vec3(.16,.20,.20),sky,smoothstep(-.09,.055,r.z));
        if (surface == 7) env = environmentLight(env,r,.96);
        float glint = pow(max(0.,dot(r,normalize(direction))),150.)*(1.-storm.x);
        vec3 glass = mix(paint,env,.46+.45*edge) + glint*vec3(1.,.91,.72);
        float opacity = min(.97,shine+.65*edge+.5*glint);
        if (surface == 7) {
            // The narrow horizon reflection follows the curved shield.
            float band = 1.-smoothstep(.0,.075,abs(r.z-.065));
            glass += band*vec3(.30,.32,.34) + .33*edge;
            opacity += .08*band+.055*smoothstep(.0,.4,r.z);
            opacity = min(.86,opacity);
        }
        glass *= brightness;
        if (perspective) glass = aerial(glass,-eye,length(world-eye_position),storm.x,1.);
        pixel = vec4(glass,opacity);
        return;
    }
    if (bark) {
        albedo = barkColour(albedo);
    } else if (spray) {
        float facing = surface == 3 ? 1. : abs(dot(normalize(n),eye));
        float tone = leafTone(leafUV,facing);
        if (blades) {
            albedo *= (.49+tone*.89)*(.75+.45*leafUV.y);
        } else {
            float exposed = smoothstep(.23,.86,leafUV.y);
            float warmth = texture(turbulence,world.xy*.0018).r-.5;
            albedo *= vec3(.26,.34,.41) + tone*vec3(1.32,1.22,1.03);
            albedo *= mix(vec3(.76,.81,.87),vec3(1.17,1.11,1.),exposed);
            albedo *= 1.+vec3(.29,.13,-.12)*warmth;
        }
    } else if (foliage) {
        // Reuse the mipmapped noise so fine leaf detail fades at a distance.
        vec2 sprig = mat2(.8,.6,-.6,.8)*leafUV.xy;
        float clump = texture(turbulence,leafUV.xy*.003).r-.5;
        float leaves = texture(turbulence,sprig*.014).r-.5;
        float flecks = texture(turbulence,leafUV.xy*.061).r-.5;
        float light = clump*.35 + leaves*.32 + flecks*.27;
        albedo *= 1. + light*vec3(1.13,1.,.75);
    }
    // Printed scenery uses the same light, reflections and cutaway as painted walls.
    bool printed = surface != 0 && paint.z < 0.;
    if (printed)
        albedo = texture(posters, vec3(paint.xy, -1.-paint.z)).rgb;
    bool slab = !audience && shine >= 0. && leafUV.z >= 0.;
    if (slab) albedo = wornSlab(albedo,leafUV,printed);
    bool pitFloor = surface == 4 && shine > compactSlab-.01 && shine < servicePaint+.01;
    if (pitFloor) albedo = servicePit(albedo,shine);
    vec3 emission = brakeLight(albedo);
    if (surface==3) {
        if (dot(plane,vec4(world,1.)) < -.1) discard;
        pixel = vec4(albedo*(.68+.21*normalize(n).z) + emission,1.);
        return;
    }
    // Cut away foreground scenery only where it would hide the followed car.
    if (surface == 1 && world.z > focus_z + .5) {
        if (open_pipe) {
            vec2 bore = abs(world.xy / extent * 2400. - vec2(849.,1454.));
            vec2 car = abs(focus / extent * 2400. - vec2(849.,1454.));
            if (car.x < 260. && car.y < 85. && bore.x < 190. && bore.y < 85.
                && world.z > extent.y * .0045) discard;
        }
        vec3 ray = world - vec3(focus, focus_z + .55);
        float along = dot(ray, to_eye);
        if (along > 2. && length(ray - to_eye*along) < 2.5) discard;
    }
    vec3 normal = normalize(n);
    // Face both sides of a flag or a thin panel on the grid.
    if ((surface == 5 || ((audience || surface == 1) && shine == -1.))
            && dot(eye,normal) < 0.) normal = -normal;
    // Light both sides of the sprays and soften the join where they cross.
    if (spray) normal = normalize(vec3(normal.xy*.53, .67 + abs(normal.z)*.33));
    vec3 sun = normalize(direction);
    float lambert = max(0.,dot(normal,sun));
    // Low-angle light on vertical walls needs a wider shadow bias than the road.
    float bias = surface == 1 ? mix(.0042,.0016,smoothstep(.18,.80,lambert)) : .0016;
    if ((adelaide || shine<0.) && surface == 1) {
        // The depth comparison is <=. Move the receiver towards the sun by
        // one projected shadow texel to suppress banding on the concrete
        // and allow for the small sway around the baked canopy silhouette.
        bias = -min(.014, .0045 / max(lambert, .1));
    }
    // With a <= depth comparison, move the receiver towards the light
    // to keep the body from shadowing its own paint. On the inspection
    // stand both samplers refer to the car map.
    bool body = body_bias > 0. && (surface == 2 || surface == 4 || surface == 5);
    float lit = body && surface == 4 ? 1. : shadow(permanent, sun_static, bias);
    if (has_canopy && (surface == 0 || foliage || bark) && lit < .999)
        lit = leafLight(lit,bias);
    // The same texel spans more depth on a panel facing away from the sun.
    float offset = min(.0014, body_bias / max(lambert, .2));
    // Adelaide's broadcast cameras and crew also cast into the moving map.
    // Bias their receivers towards the light, like the bodywork above.
    float movingBias = adelaide && surface == 1 ? -min(.0014,.00042/max(lambert,.2)) : .00053;
    lit *= carShadow(normal, body ? -offset : movingBias);
    float grey = storm.x;
    if (surface != 4 && !raceway) {
        float shade = smoothstep(.43,.66,deck(cloudPoint(world,sun)));
        lit *= 1.-.48*shade;
    }
    lit = mix(lit*(.74+.26*brightness),.54,grey);
    vec3 tint = mix(vec3(1.),sunlight(),1.-grey);
    vec3 result;
    float range = length(world.xy-focus);
    if (surface == 0) {
        vec2 uv = world.xy / extent;
        vec3 base = texture(grass,uv).rgb;
        float distanceToEdge = texture(coverage,uv).r;
        vec2 ground = roadPixel(uv,distanceToEdge);
        if (max(abs(uv.x-.5),abs(uv.y-.5)) > .5) {
            base = a)DF_GLSL"
R"DF_GLSL(delaide ? texture(surrounds,(world.xy+border)/textureSize(surrounds,0)).rgb
                            : (circuitRound==0 ? vec3(.36,.48,.27) : localGround(world.xy));
            distanceToEdge = 0.;
            ground = vec2(1.,0.);
        }
        float lawn = ground.x;
        vec3 asphalt = base * vec3(.84,.885,.95);
        vec3 verge = base * vec3(.98,1.06,.94);
        // Filter the chips as they recede. Bright fractured faces are sparser
        // than the binder between them, with slower shifts in aggregate tone.
        float chips = texture(turbulence,world.xy*.124).r-.5;
        float patch = texture(turbulence,world.xy*.0017).r-.5;
        float faces = smoothstep(.025,.43,chips)-.27;
        float pores = smoothstep(.13,.47,-chips)-.18;
        float marking = ground.y;
        // Once the grain is subpixel the filtered noise approaches mid-grey.
        // Fade out the nonlinear contrast so it cannot darken distant asphalt
        // or bias the coverage-filtered edge of a painted line.
        mat2 grad = mat2(dFdx(world.xy),dFdy(world.xy));
        float footprint = max(length(grad[0]),length(grad[1]));
        float gritCoverage = (1.-smoothstep(.12,.85,footprint)) *
                             smoothstep(.77,.88,distanceToEdge)*(1.-smoothstep(.02,.12,marking));
        float roughness = clamp(.67+patch*.23,.48,.81);
        float deposit = 0.;
        if (adelaide) {
            float detail = streetDetail();
            float stone = texture(turbulence,world.xy*.026).r-.5;
            float binder = texture(turbulence,world.xy*.0053).r-.5;
            float bare = 1.-smoothstep(.48,.69,base.r);
            float paintMask = bare*smoothstep(.155,.25,detail);
            float sealed = bare*smoothstep(.022,.115,-detail);
            float exposed = bare*smoothstep(.012,.087,detail)*(1.-paintMask);
            vec3 pigment = mix(vec3(.82,.83,.86),vec3(1.12,1.06,.88),paintMask);
            asphalt += bare*(detail*pigment + stone*.068 + binder*.049);
            asphalt += exposed*vec3(.015,.009,.002);
            roughness = clamp(roughness - .34*sealed + .20*exposed + stone*.10,.27,.90);
            marking = max(marking,paintMask);
        }
        if (circuitRound>0 && lawn<1.)
            asphalt=roadFinish(asphalt,footprint,chips,patch,roughness);
        float gritContrast = mix(.77,1.24,roughness);
        asphalt += gritCoverage*(1.-.76*marking)*((faces*.098-pores*.067)*gritContrast+patch*.048);
        asphalt = mix(vec3(.327,.341,.350),asphalt,smoothstep(.60,.81,distanceToEdge));
        if (circuitRound==0 && !adelaide)
            verge = mix(verge,vec3(.43,.52,.261),smoothstep(.19,.43,distanceToEdge));
        albedo = mix(asphalt,verge,lawn);
        albedo = mix(albedo,vec3(.919,.895,.774),.92*ground.y);
        float tuft = texture(turbulence,world.xy*vec2(.085,.032)).r-.5;
        float material = gritCoverage*(1.-lawn);
        albedo += (1.-material)*(chips*.145 + patch*.036);
        albedo += lawn*(tuft*.086+patch*.068)*vec3(.96,1.,.58);
        float turf = lawn*turfMask(base)*(1.-ground.y);
        if (turf > .001)
            albedo = mix(albedo,cutGrass(verge,distanceToEdge,patch,tuft,grad),turf);
        if (circuitRound>0) {
            // Pebbles in the traps, dark drainage strips beside Armco
            // and sawn slab joints on the paved streets and pit aprons.
            bool street = circuitRound==3 || circuitRound==5;
            if (lawn>.01) {
                if(street || (abs(base.r-base.g)<.065 && base.b>.4 && abs(base.r-base.b)<.139)) {
                    vec2 seams=abs(fract(world.xy/vec2(3.26,2.31)+.5)-.5)*vec2(3.26,2.31);
                    float gap=1.-smoothstep(.01,.06,min(seams.x,seams.y));
                    albedo-=lawn*gap*.077*(1.-smoothstep(.027,.42,footprint));
                } else if (base.r-base.g>.045) {
                    float stones=texture(turbulence,world.xy*.039).r-.5;
                    float sand=(1.-smoothstep(.052,.44,footprint))*(chips*.103+stones*.076);
                    albedo+=lawn*vec3(1.,.97,.87)*(sand+.09*patch);
                }
            }
        }
        if (adelaide) circuitPit(albedo,marking,roughness,grad,ground);
        float skid = tyreMarks(world.xy) * (1.-lawn);
        if (depositScale.x > 0.) {
            vec3 used = texture(deposits,world.xy*depositScale).rgb;
            // Ordinary passes leave a broad charcoal line. Heavy braking
            // deepens the tracks without double painting the sharp skid layer.
            float road = smoothstep(.65,.87,distanceToEdge);
            float line = used.r*(.46+.18*grain(world.xy*4.));
            float brake = .90*pow(used.b,1.35);
            skid = max(skid, road*(line + (1.-line)*brake));
            float loose = season89 ? marbles89(world.xy,used.g,footprint,sun.xy)
                                   : looseRubber(world.xy,used.g,footprint);
            albedo *= 1.-road*loose;
            if (season89) deposit = max(deposit,road*loose);
        }
        albedo *= 1.-skid*(.48+.14*grain(world.xy*23.));
        float occlusion = 1.;
        for(int j=0;j<entries;j++){
            vec4 car = chassis[j];
            vec2 q = world.xy-car.xy;
            if (dot(q,q) > 9.) continue;
            vec2 local = vec2(dot(q,car.zw),dot(q,vec2(-car.w,car.z)));
            vec2 b = max(abs(local-vec2(.22,0))-vec2(1.42,.36),vec2(0.));
            occlusion *= .52+.48*smoothstep(0.,.76,length(b));
        }
        result = albedo * mix(vec3(.53,.61,.70),vec3(1.11,1.07,1.00)*tint,lit);
        // Rough asphalt picks up the sky at grazing angles. Rubber tracks
        // break the broad sheen and painted lines keep their own colour.
        float grazing = 1.-clamp(dot(normal,eye),0.,1.);
        float sheen = (1.-lawn)*(1.-skid)*grazing*grazing*lit*(1.-grey);
        sheen *= (1.-.68*deposit)*mix(1.,mix(1.30,.86,roughness)*(1.-.67*marking),material);
        float glint = pow(max(0.,dot(reflect(-eye,normal),sun)),mix(8.,mix(16.,7.,roughness),material));
        result += (vec3(.055,.088,.135) + glint*vec3(.18,.14,.09))*sheen;
        if (storm.z>0. && lawn<1.) {
            float wet = texture(film,world.xy*storm.z).r;
            result = mix(puddles(result,normal,eye,wet,range,roughness,marking),result,lawn);
        }
        result *= occlusion;
        result *= clamp(.40 + mix(lambert,.68,grey)*.886, .50, 1.25);
    } else if (carFinish != 0 && !hair && !driver) {
        result = exterior89(albedo,normal,eye,sun,tint,lit,grey) + emission;
    } else {
        float ambient = .53+.17*normal.z;
        vec3 fill = vec3(.92,.98,1.09)*ambient;
        vec3 key = mix(vec3(.72,.665,.575)*tint,vec3(.53,.64,.75),grey) * lambert * lit;
        vec3 halfway = normalize(sun+eye);
        float gloss = hair ? .036 : driver ? .04 : max(0.,shine);
        if (pitFloor) gloss = abs(shine-servicePaint) < .01 ? .085 : .045;
        float spec = pow(max(0.,dot(normal,halfway)),mix(6.,58.,gloss));
        float edge = pow(1.-min(1.,abs(dot(normal,eye))),3.);
        result = albedo * (fill+key) + vec3(1.,.95,.83)*lit*gloss*spec*.67;
        result += vec3(.74,.87,1.) * gloss * (.2*edge + .04);
        result += vec3(.13,.17,.21)*gloss*grey*max(0.,normal.z);
        if (surface == 2 && gloss>.18) {
            // Clear coat catches a moving band of sky along rounded panels.
            vec3 ray = reflect(-eye,normal);
            vec3 sky = mix(skylight(ray),vec3(.98,.96,.92),
                           smoothstep(.45,.67,deck(cloudPoint(world,ray)))*.7*(1.-grey));
            vec3 env = mix(vec3(.16,.19,.15),sky,smoothstep(-.10,.045,ray.z));
            result = mix(result,environmentLight(env,ray,gloss),gloss*gloss*(.11+.46*edge));
        }
        if (printed) result = mix(result,albedo,.30);
        if (slab && storm.z > 0.) {
            // The same film feeds the neighbouring road. Raised paint sheds
            // water faster than asphalt and catches a broad grazing highlight.
            float water = texture(film,world.xy*storm.z).r;
            float wet = smoothstep(.015,.55,water);
            float up = max(normal.z,0.);
            result *= 1.-wet*(.12+.11*up);
            if (up > .5) {
                vec3 sky = skylight(reflect(-eye,normal));
                result = mix(result,sky,wet*(.025+.34*edge));
            }
        }
        if (audience) result = mix(result,albedo,flag ? .44 : .22);
        if (driver) result = mix(result,albedo,.55);
        if (surface == 5) result = mix(result,albedo,.33);
        if (foliage) {
            // Thin foliage transmits warm sunl)DF_GLSL"
R"DF_GLSL(ight. At grazing angles wet
            // leaves also catch a small, cooler highlight from the sky.
            float backlit = pow(max(0.,dot(-eye,sun)),3.)*lit*(1.-grey);
            result = mix(result,albedo,.12) + albedo*vec3(.44,.33,.095)*backlit;
            result = result*(1.-.12*storm.y) + vec3(.10,.14,.16)*storm.y*edge*lit;
        }
        if (surface == 2) result *= mix(.65,1.,smoothstep(.0,.34,world.z));
        else result *= mix(.79,1.,smoothstep(.0,.66,world.z));
        result += emission;
    }
    if (circuitRound>0 && surface==1 && !slab && !printed && !foliage && !bark && !audience) {
        // Broken cast concrete, dusty retaining walls and the larger
        // areas of natural earth. The noise follows the local face.
        vec2 axis=world.xy+world.z*vec2(.71,.53);
        float grainy=texture(turbulence,axis*.044).r-.5;
        float light=texture(turbulence,axis*.0027).r-.5;
        float scale=1.-smoothstep(70.,425.,length(world-eye_position));
        result*=1.+(.071*grainy+.118*light)*(.66+.34*scale);
        if(shine>.23 && shine<.59 && abs(normal.z)<.22) {
            float glint=pow(1.-abs(dot(normal,eye)),3.);
            result+=vec3(.088,.133,.147)*glint*lit;
        }
    }
    if (raceway && surface == 1) result = mix(result,albedo,.38);
    result *= mix(vec3(1.),vec3(.84,.92,1.),grey);
    if (perspective && !raceway) {
        // The focus can be a moving car well away from a fixed TV lens.
        result = aerial(result,-eye,length(world-eye_position),grey,adelaide ? 1. : circuitRound>0 ? 1.48 : 2.6);
    } else {
        // Orthographic maps have no finite eye. Keep their focus-relative
        // falloff and the stylised raceway's original turquoise palette.
        if (raceway)
            result = mix(result,vec3(.74,.92,1.),.55*smoothstep(65.,440.,range));
        else if (adelaide)
            result = mix(result, vec3(.69,.76,.79), .45*smoothstep(65.,920.,range));
        else
            result = mix(result, vec3(.86,.88,.81), .70*smoothstep(50.,360.,range));
        result = mix(result,vec3(.66,.74,.79),grey*.93*(1.-exp(-max(range-9.,0.)*.012)));
    }
    // The scene is read back as RGBX. Carry half the reciprocal clip depth
    // in the spare channel, leaving cars and sky at 1 (no camera motion).
    float motionDepth = surface <= 1 ? min(.5 * gl_FragCoord.w, 1.) : 0.;
    pixel = vec4(result, 1. - motionDepth);
}
)DF_GLSL",
R"DF_GLSL(
#version 330
out vec2 uv;
void main() {
    uv = vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));
    gl_Position = vec4(uv*2.-1.,0.,1.);
}
)DF_GLSL",
R"DF_GLSL(
#version 330
uniform bool adelaide;
uniform bool raceway;
uniform mat3 rays;
in vec2 uv;
out vec4 pixel;

uniform vec3 direction;
uniform float brightness;

// The dense layer close to the track gives way to clearer air across the
// valley. Use the same optical depth for the last grandstand and the skyline.
vec3 aerial(vec3 colour, vec3 ray, float metres, float grey, float density) {
    if (metres <= 9.) return colour;
    float d = max(metres-22.,0.);
    float path = .000080*d + .54*(1.-exp(-.00185*d));
    float low = 1.-smoothstep(.03,.40,abs(ray.z));
    float forward = pow(max(0.,dot(ray,normalize(direction))),6.)*(1.-grey);
    float dusk = smoothstep(.02,.65,1.-brightness);
    float depth = path*density*(.60+.40*low)*(1.+.32*dusk+.75*forward);
    vec3 air = mix(vec3(.722,.811,.889),vec3(.98,.82,.65),dusk*(.35+forward*.65));
    air += vec3(.25,.16,.085)*forward;
    vec3 haze = mix(air,colour,exp(-depth));
    float rain = .93*grey*(1.-exp(-max(metres-9.,0.)*.012));
    return mix(haze,vec3(.66,.74,.79),rain);
}

uniform sampler2D turbulence;
uniform vec4 storm;  // overcast, local rain, normalised water scale, race clock
uniform vec2 wind;
uniform vec3 eye_position;

// The longer optical path at low elevations warms direct light while
// shadowed surfaces retain the cooler diffuse light of the sky.
vec3 sunlight() {
    return mix(vec3(1.),vec3(1.17,.97,.76),smoothstep(.02,.65,1.-brightness));
}

// A wind-driven layer in world metres. Project along the sun for shade,
// along the view ray for the sky, and along reflected rays for the paint.
vec2 cloudPoint(vec3 origin, vec3 ray) {
    float height = max(180., 520.-origin.z);
    // Bend the layer down to the horizon, avoiding an infinite projection
    // there or a fixed-distance clamp that pulls clouds into vertical lines.
    float z = max(ray.z,0.);
    float elevation = .5*(z+sqrt(z*z+.054));
    return (origin.xy - 11.*wind*storm.w + ray.xy*height/elevation)/395.;
}
float billow(vec2 p) {
    vec2 f = fract(p);
    return textureLod(turbulence,(floor(p)+f*f*(3.-2.*f)+.5)/256.,0.).r;
}
float deck(vec2 p) {
    mat2 turn = mat2(1.72,1.26,-1.26,1.72);
    return .54*billow(p) + .29*billow(turn*p+13.) + .17*billow(turn*turn*p-9.);
}
vec3 skylight(vec3 ray) {
    float facing = max(dot(ray,normalize(direction)),0.);
    vec3 air = mix(vec3(.88,.92,.94),vec3(.055,.365,.735),
                   1.-exp(-4.6*max(0.,ray.z)));
    air += vec3(.44,.28,.095)*pow(facing,5.);
    air *= mix(vec3(1.),sunlight(),.85*exp(-2.5*max(0.,ray.z)));
    return mix(air,mix(vec3(.74,.80,.84),vec3(.29,.36,.45),
                       smoothstep(.0,.62,ray.z)),storm.x);
}

float noise(vec2 xy) {
    vec2 p=floor(xy), k=fract(xy);
    k=k*k*(3.-2.*k);
    vec4 b = fract(sin(dot(p,vec2(41.,73.))+vec4(0.,41.,73.,114.))*12973.);
    return mix(mix(b.x,b.y,k.x),mix(b.z,b.w,k.x),k.y);
}


vec3 weatherSky(vec3 ray) {
    vec3 clear = skylight(ray);
    if (ray.z<=0.) return clear;
    vec2 p = cloudPoint(eye_position,ray);
    vec3 sun = normalize(direction);
    float light = max(0.,dot(ray,sun));
    float grey = storm.x;
    // Thin streaks above a lower bank of sunlit cumulus.
    float veil = deck(p*vec2(.68,2.9)+storm.w*wind*.012);
    clear = mix(clear,vec3(1.,.98,.94),.19*smoothstep(.44,.74,veil)*(1.-grey));
    clear += (1.-grey)*vec3(1.,.85,.62)*(.46*pow(light,35.)+smoothstep(.9998,.99996,light));

    // Disturb the column as a whole before tracing its thickness, so the
    // small wisps do not repeat at each sample along a shallow ray.
    vec2 curl = vec2(billow(p*3.7),billow(p*3.7+49.))-.5;
    p += curl*.14;
    float fine = billow(p*8.3)+.54*billow(p*17.)+.26*billow(p*35.)-.90;
    float detail = .137*fine+.235*grey;
    float sunward = deck(p+sun.xy*.21);
    vec3 base = mix(vec3(.55,.655,.79),vec3(.215,.28,.37),grey);
    vec3 top = mix(vec3(1.11,1.075,1.01)*sunlight(),vec3(.72,.78,.82),grey);
    vec3 rim = vec3(.28,.21,.13)*pow(light,4.)*(1.-grey);
    vec3 col = clear;
    for (int i=2; i>=-2; --i) {
        float h = float(i)*.5;
        float cover = deck(p+ray.xy*h*.19);
        float density = cover+detail-.17*h*h;
        float opacity = smoothstep(.51,.685,density);
        float direct = clamp(.58+.42*h+1.55*(cover-sunward),0.,1.);
        vec3 cloud = mix(base,top,direct);
        cloud += rim*(1.-opacity);
        col = mix(col,cloud,opacity);
    }
    return mix(clear,col,smoothstep(.01,.16,ray.z));
}

void main(){
    vec3 ray = normalize(rays*vec3(uv*2.-1.,1.));
    vec2 q = normalize(ray.xy);
    float y = ray.z;
    vec3 col;
    if (raceway) {
        col = mix(vec3(.63,.92,1.),vec3(.07,.42,1.),smoothstep(-.12,.52,y));
        // Bright, scalloped cloud banks above the grass hills.
        vec2 p = vec2(q.x+q.y*.7,q.y-q.x*.7)*4.-storm.w*wind*.014;
        float billows = noise(p+vec2(0.,y*8.)) + .32*noise(p*3.+vec2(y*14.,0.));
        float bank = billows - abs(y-.155)*3.5;
        col = mix(col,vec3(.81,.93,1.),smoothstep(.43,.48,bank));
        col = mix(col,vec3(1.,1.,.99),smoothstep(.49,.52,bank+y*.32));
        if (storm.x>0.) col = mix(col,weatherSky(ray),storm.x);
    } else {
        col = weatherSky(ray);
        if (!adelaide) {
            // Several overlapping ridges, progressively veiled by rain.
            float hills = .075*noise(q*7.)+.024*noise(q*27.)+.009*noise(q*67.);
            float trees = .044*noise(q*18.)+.012*noise(q*112.);
            vec3 air = skylight(vec3(q,0.));
            if (y<hills) col=mix(vec3(.38,.51,.57)+.07*noise(q*20.),air,.39+.48*storm.x);
            if (y<trees) col=mix(vec3(.23,.38,.33)+.06*noise(q*79.),air,.31+.54*storm.x);
            col = mix(col, vec3(.69,.76,.69), 1.-smoothstep(-.05,.012,y));
        }
    }
    pixel=vec4(col,1.);
}
)DF_GLSL",
R"DF_GLSL(
#version 330
uniform mat4 camera;
uniform bool hills;
in vec3 position;
in vec3 normal;
in vec3 colour;
in float spacing;
out vec3 world;
out vec3 slope;
out vec3 wall;
out float pitch;
void main(){
    world = position;
    slope = normal;
    wall = colour;
    pitch = spacing;
    gl_Position = camera * vec4(position,1.);
    // Only the hills have their own depth pass. Roofs must share the
    // street depth buffer when seen from above the terrain.
    if (hills) gl_Position.z = gl_Position.w - 100.;
}
)DF_GLSL",
R"DF_GLSL(
#version 330

uniform vec3 direction;
uniform float brightness;

// The dense layer close to the track gives way to clearer air across the
// valley. Use the same optical depth for the last grandstand and the skyline.
vec3 aerial(vec3 colour, vec3 ray, float metres, float grey, float density) {
    if (metres <= 9.) return colour;
    float d = max(metres-22.,0.);
    float path = .000080*d + .54*(1.-exp(-.00185*d));
    float low = 1.-smoothstep(.03,.40,abs(ray.z));
    float forward = pow(max(0.,dot(ray,normalize(direction))),6.)*(1.-grey);
    float dusk = smoothstep(.02,.65,1.-brightness);
    float depth = path*density*(.60+.40*low)*(1.+.32*dusk+.75*forward);
    vec3 air = mix(vec3(.722,.811,.889),vec3(.98,.82,.65),dusk*(.35+forward*.65));
    air += vec3(.25,.16,.085)*forward;
    vec3 haze = mix(air,colour,exp(-depth));
    float rain = .93*grey*(1.-exp(-max(metres-9.,0.)*.012));
    return mix(haze,vec3(.66,.74,.79),rain);
}

uniform vec3 eye;
uniform float clouds;
in vec3 world;
in vec3 slope;
out vec4 pixel;

float noise(vec2 xy) {
    vec2 p=floor(xy), k=fract(xy);
    k=k*k*(3.-2.*k);
    vec4 b = fract(sin(dot(p,vec2(41.,73.))+vec4(0.,41.,73.,114.))*12973.);
    return mix(mix(b.x,b.y,k.x),mix(b.z,b.w,k.x),k.y);
}

void main(){
    vec3 n = normalize(slope);
    vec3 sun = normalize(direction);
    float light = max(0.,dot(n,sun));
    // Drier north-facing slopes, cooler wooded gullies. Use the surveyed
    // gradients for the folds in the range and distance for aerial perspective.
    float trees = noise(world.xy/65.) + .45*noise(world.xy/145.) - .725;
    float dry = smoothstep(-.12,.48,-slope.y-.28*length(slope.xy)+.32*trees);
    vec3 land = mix(vec3(.16,.255,.21),vec3(.45,.435,.275),dry);
    land *= mix(.36+light, .77, clouds) + .18*trees;
    if (slope.z==0.) land = vec3(.15,.165,.18);
    float density = mix(1.30,.72,smoothstep(50.,310.,world.z));
    pixel=vec4(aerial(land,normalize(world-eye),length(world-eye),clouds,density),1.);
}
)DF_GLSL",
R"DF_GLSL(
#version 330

uniform vec3 direction;
uniform float brightness;

// The dense layer close to the track gives way to clearer air across the
// valley. Use the same optical depth for the last grandstand and the skyline.
vec3 aerial(vec3 colour, vec3 ray, float metres, float grey, float density) {
    if (metres <= 9.) return colour;
    float d = max(metres-22.,0.);
    float path = .000080*d + .54*(1.-exp(-.00185*d));
    float low = 1.-smoothstep(.03,.40,abs(ray.z));
    float forward = pow(max(0.,dot(ray,normalize(direction))),6.)*(1.-grey);
    float dusk = smoothstep(.02,.65,1.-brightness);
    float depth = path*density*(.60+.40*low)*(1.+.32*dusk+.75*forward);
    vec3 air = mix(vec3(.722,.811,.889),vec3(.98,.82,.65),dusk*(.35+forward*.65));
    air += vec3(.25,.16,.085)*forward;
    vec3 haze = mix(air,colour,exp(-depth));
    float rain = .93*grey*(1.-exp(-max(metres-9.,0.)*.012));
    return mix(haze,vec3(.66,.74,.79),rain);
}

uniform vec3 eye;
uniform float clouds;
uniform bool perspective;
in vec3 world, slope, wall;
in float pitch;
out vec4 pixel;

// Average each row of windows over a screen pixel. Individual storeys can
// be smaller than a pixel in the mirrors or at the far end of the circuit.
float integral(float x, float width) {
    return floor(x)*width + min(fract(x),width);
}
float panes(float x, float width) {
    float dx = max(.001,fwidth(x));
    return (integral(x+.5*dx,width)-integral(x-.5*dx,width))/dx;
}
void main(){
    vec3 n = normalize(slope);
    vec3 ray = normalize(eye-world);
    float sun = max(0.,dot(n,normalize(direction)));
    vec3 facing = wall*(.76 + sun*.36*(1.-clouds));
    if (pitch!=0. && abs(n.z)<.1) {
        float across = dot(world.xy,vec2(n.y,-n.x));
        float pane = panes(world.z/abs(pitch),pitch<0.?.83:.57)
                   * panes(across/2.85,pitch<0.?.54:.90);
        float glint = pow(1.-abs(dot(n,ray)),3.);
        vec3 glass = mix(.30*wall,vec3(.42,.61,.70),.25+.57*glint);
        facing = mix(facing,glass,pane);
    }
    if (perspective) {
        pixel=vec4(aerial(facing,-ray,length(world-eye),clouds,1.),1.);
    } else {
        vec3 air = mix(vec3(.73,.79,.83),vec3(.75,.80,.84),clouds);
        float clarity = exp(-.001*length(world-eye)*(.21+1.40*clouds));
        pixel=vec4(mix(air,facing,clarity),1.);
    }
}
)DF_GLSL",
R"DF_GLSL(
#version 330
uniform mat4 camera, model;
in vec3 position;

uniform mat4 joint_models[32];

uniform bool articulated;
in float joint;

mat4 vertexModel() {
    if (articulated) return joint_models[int(joint)];
    return model;
}

// Use exactly the same contact patch in the colour, reflection and depth passes.
// For a wheel, the last row of the affine model stores the surface normal in
// wheel space, then unloaded radius and spring compression + brake heat.
vec2 flexRamp(float value, float low, float high) {
    float t = clamp((value-low)/(high-low),0.,1.);
    return vec2(t*t*(3.-2.*t),6.*t*(1.-t)/(high-low));
}

void flexSidewall(inout vec3 local, inout vec3 axis, vec3 up,
                  float radius, float drop, float height, vec2 force) {
    float radial = length(local.xz);
    // Start outside the rim lip on both 1989 wheel profiles.
    float beadRadius = max(.173,.565*radius);
    if (radial <= beadRadius || height >= .45*radius) return;
    vec2 bead = flexRamp(radial,beadRadius,.245);
    vec2 shoulder = vec2(1.,0.) - .5*flexRamp(radial,.90*radius,radius);
    vec2 footprint = vec2(1.,0.) - flexRamp(height,.06*radius,.45*radius);
    // Project the axle onto the road. Cross it with the road normal to
    // recover the forward direction independently of spin and camber.
    vec3 lateral = normalize(vec3(0.,1.,0.) - up.y*up);
    vec3 shear = (.018*force.x*lateral + .009*force.y*cross(lateral,up))
               * smoothstep(.002,.031,drop);
    float profile = bead.x*shoulder.x;
    // Transform the normal by the cofactor of I + shear * gradient^T.
    vec3 gradient = (vec3(local.x,0.,local.z)/radial)
                    * ((bead.y*shoulder.x + bead.x*shoulder.y)*footprint.x)
                    + up*(profile*footprint.y);
    axis = (1.+dot(shear,gradient))*axis - gradient*dot(shear,axis);
    local += shear*(profile*footprint.x);
}

vec4 placeVertex(mat4 model, inout vec3 axis) {
    vec3 local = position;
    float support = model[2].w;
    if (support != 0.) {
        vec2 q = vec2(model[0].w,model[1].w);
        vec2 force = vec2(0.);
        if (q.x > 2.) {
            // The 1989 tyre shear occupies multiples of four in both axes.
            vec2 code = round(q*.25);
            q -= 4.*code;
            force = (code-33.)/32.;
        }
        vec3 up = vec3(q.x,0.,q.y);
        if (support < 0.) {
            // Negative support identifies a cambered wheel. Decode the
            // road normal so the tread follows the road under the spindle.
            float r2 = dot(q,q);
            up = vec3(2.*q.x,1.-r2,2.*q.y)/(1.+r2);
        }
        float radius = abs(support), drop = fract(model[3].w);
        float height = dot(local,up) + radius;
        // Spread the shoulder above the patch. The rim stays true and spins
        // inside a stationary footprint, including on gradients and banking.
        float wall = 1.-smoothstep(.15*radius,.39*radius,height);
        local.y *= 1.+1.65*drop/radius*wall;
        if (any(notEqual(force,vec2(0.))))
            flexSidewall(local,axis,up,radius,drop,height,force);
        local += up*max(drop-radius-dot(local,up),0.);
    }
    return vec4((model*vec4(local,1.)).xyz,1.);
}

void main() {
    vec3 axis = vec3(0.);
    gl_Position = camera * placeVertex(vertexModel(),axis);
}
)DF_GLSL",
    };
    return sources;
}

std::span<const std::string_view, 2> dashboardShaders()
{
    static constexpr std::array<std::string_view, 2> sources{
R"DF_GLSL(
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
)DF_GLSL",
R"DF_GLSL(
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

uniform sampler2DShadow cockpitDepth, sceneryDepth;
uniform sampler2D materialDetail;
uniform mat4 cockpitLight, sceneryLight;
uniform float directSun;
uniform bool scenery;

// Blend projections by the sewn surface's local normal. This keeps the
// material scale consistent as it rounds a thumb, wrist or wheel rim.
vec4 fibres(vec3 p, vec3 axis) {
    vec3 weights = axis*axis;
    weights *= weights;
    weights /= dot(weights,vec3(1.));
    return texture(materialDetail,p.yz)*weights.x +
           texture(materialDetail,p.zx)*weights.y +
           texture(materialDetail,p.xy)*weights.z;
}

// The entire depth range spans one metre. Bias by the size of a texel
// so fine contacts survive at High and Ultra as well as Standard.
float visibility(vec3 n, vec3 l) {
    if (footwell) return 1.;
    if (directSun <= 0. || dot(n,l) <= 0.) return 0.;
    float texel = 1. / float(textureSize(cockpitDepth,0).x);
    vec3 normal = mat3(cockpitLight)*n*.5;
    vec3 receiver = point + (.3 + 1.15*length(normal.xy))*texel*n + .00022*l;
    vec3 p = (cockpitLight*vec4(receiver,1.)).xyz*.5+.5;
    if (any(greaterThan(abs(p-.5),vec3(.496)))) return 1.;
    float lit = 0.;
    // Follow the receiver plane across the filter. Using a single depth
    // for all nine comparisons creates moving bands on angled LCDs.
    vec2 slope = normal.xy / max(-normal.z, .2);
    for (int x=-1; x<=1; ++x) {
        for (int y=-1; y<=1; ++y) {
            float weight = float((2-abs(x))*(2-abs(y)));
            vec2 offset = vec2(x,y)*(1.25*texel);
            lit += weight*texture(cockpitDepth,p+vec3(offset,dot(offset,slope)));
        }
    }
    lit *= .0625;
    if (scenery) {
        vec3 q = (sceneryLight*vec4(point,1.)).xyz*.5+.5;
        if (all(lessThan(abs(q-.5),vec3(.499)))) {
            q.z -= .0006;
            lit *= texture(sceneryDepth,q);
        }
    }
    return lit;
}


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
        float side = pow(abs(tint.z), )DF_GLSL"
R"DF_GLSL(4.);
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
)DF_GLSL",
    };
    return sources;
}


std::span<const std::string_view, 2> treeShaders()
{
    static constexpr std::array<std::string_view, 2> sources{
R"DF_GLSL(#version 330
uniform mat4 camera;
in vec3 position;
in float polish;
out vec3 leafUV;

// Painted circuits store leaves in the unit material range. Expand those
// tags to the same negative indices as the Adelaide scenery buffer.
float leafCode(float value) {
    float code = (value*1024.-6.)*64.;
    return code >= 1. && code <= 32. && code == floor(code) ? -code : value;
}

// Each negative material code packs the layer above two corner bits.
vec3 leafCoords(float material) {
    float code = -1. - material;
    return vec3(mod(code,2.), mod(floor(code*.5),2.), floor(code*.25));
}

void main() {
    float material = leafCode(polish);
    leafUV = material < 0. ? leafCoords(material) : vec3(-1.);
    gl_Position = camera * vec4(position,1.);
}
)DF_GLSL",
R"DF_GLSL(#version 330
in vec3 leafUV;
out float transmission;

uniform sampler2DArray sprays;
float leafTone(vec3 uv, float facing) {
    // Tone is premultiplied by coverage, including in the mip chain.
    // Taper the corners even when a distant spray covers just one pixel.
    vec2 leaf = texture(sprays,uv).rg;
    if (uv.z > 7.5) {
        // Sedge, reeds and clipped grass meet the soil across the bottom
        // of the card. Preserve that edge in both the view and its shadow.
        float sides = smoothstep(.27,.49,abs(uv.x-.5));
        if (leaf.g*smoothstep(.012,.22,facing) < .32+.53*sides+.22*uv.y) discard;
        return leaf.r/leaf.g;
    }
    float edge = smoothstep(.24,.52,length(uv.xy-.5));
    // Let adjacent sprays show through as a branch turns edge-on.
    if (leaf.g*smoothstep(.025,.34,facing) < .34 + .37*edge) discard;
    return leaf.r/leaf.g;
}

void main() {
    transmission = 0.;
    if (leafUV.z >= 0.) transmission = .45 + .55*leafTone(leafUV,1.);
}
)DF_GLSL"
    };
    return sources;
}

} // namespace df::asset_export
