"""Pit lane paint and surface wear for the 3D circuit and service cameras."""

import numpy as np
import pygame as pg

# Virtual floor tags in the gap between ordinary polish (0..1) and driver UVs.
# These are constant across each face. Equipment, kneeling pads and the car
# retain their own finishes, even where they touch the floor.
COMPACT = 1.125
CONCRETE = 1.25
TARMAC = 1.375
PAINT = 1.4375

# (Start station, near edge, length, width), in metres. Leave a border so
# anisotropic filters can follow the tapered paint through both merges.
PIT = (-296, 5, 444, 15)
SERVICE = (-102, -4, 204, 12)


def markings():
    """Red is yellow traffic paint, green is white box and timing paint."""
    from .adelaide import _pit_lines

    x, y, width, depth = PIT
    ppm = 16
    scale = 3 * ppm
    large = pg.Surface((width * scale, depth * scale), depth=24)

    def stroke(colour, *points, width=1):
        path = [(round((s - x) * scale), round((v - y) * scale)) for s, v in points]
        # 125 mm for the faded garage outlines, 208 mm for through traffic.
        pg.draw.lines(large, colour, False, path, 6 if width == 1 else 10)

    _pit_lines(stroke, (255, 0, 0), (0, 255, 0))
    small = pg.transform.smoothscale(large, (width * ppm, depth * ppm))
    return np.ascontiguousarray(pg.surfarray.pixels3d(small).transpose(1, 0, 2)[:, :, :2])


def service_wear():
    """One channel of tyre pressure along the actual line taken by the car."""
    from .pit_approach import FAST_LANE, lane_y
    from .vehicle import Car

    x, y, width, depth = SERVICE
    ppm = 32
    image = np.zeros((depth * ppm, width * ppm), "u1")
    columns = np.arange(width * ppm)
    s = x + (columns + 0.5) / ppm
    samples = np.arange(x, x + width + 0.25, 0.25)
    turn = np.interp(s, samples, [lane_y(i) for i in samples])
    rng = np.random.default_rng(1989)
    # Work in narrow bands around the contact patches. A succession of stops
    # polishes the centre more than the outside edge of either tyre.
    for centre in (FAST_LANE, turn):
        for side in (-1, 1):
            drift = np.interp(s, samples[::16], rng.uniform(-0.035, 0.035, len(samples[::16])))
            load = np.interp(s, samples[::8], rng.uniform(0.62, 1, len(samples[::8])))
            row = (centre + side * Car.HALF_TRACK + drift - y) * ppm
            rows = row.astype(int) + np.arange(-11, 12)[:, None]
            distance = abs(rows + 0.5 - row) / ppm
            core = np.clip((0.205 - distance) / 0.099, 0, 1)
            edge = np.clip((0.328 - distance) / 0.16, 0, 1)
            pressure = load * (152 * core + 43 * edge)
            image[rows, columns] = np.maximum(image[rows, columns], pressure)
    return image


MATERIALS = f"""
const vec4 circuitRect = vec4{PIT};
const vec4 serviceRect = vec4{SERVICE};
const float compactSlab = {COMPACT};
const float serviceTar = {TARMAC}, servicePaint = {PAINT};
""" + """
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
            vec2 size = vec2(4.,2.);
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
"""
