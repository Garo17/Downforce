"""Near-field shadows and surface finishes for the 1989 exterior meshes."""

from .grime_1989 import DEPOSITS
from .tyre_finish import TREAD

# Both tiles share a depth sampler. The left tile is the normal race-wide
# projection. The right one is an orthogonal eight-metre volume following
# the car. Fade between them away from the wings and contact patches.
SHADOWS = """
uniform bool nearShadows;
uniform mat4 nearLight;

float carShadow(vec3 normal, float bias) {
    if (!nearShadows) return shadow(moving,sun_cars,bias);
    vec3 q = .5+.5*(nearLight*vec4(world,1.)).xyz;
    vec3 edge = abs(q-.5);
    float blend = smoothstep(.37,.485,max(max(edge.x,edge.y),edge.z));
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
    q.z -= .24*texel;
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
"""


FINISHES = """
uniform int carFinish;
uniform mat4 model;
in vec3 partPosition;
""" + DEPOSITS + TREAD + """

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
    // Distant parked wheels also carry the support radius in the model.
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
"""
