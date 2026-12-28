"""Circuit lighting, water, shadows and airborne spray. World distances are metres."""

from . import (
    brake_glow,
    environment,
    exterior_lighting,
    pit_surface,
    spectator_shader,
    vegetation,
)
from .goldstone import FLAG_HEIGHT, FLAG_WIDTH, PENNANT_DROP, PENNANT_WIDTH

DEFAULT_SUN = (-0.62, -0.88, 1.0)

_CONTACT = """
#version 330
uniform mat4 camera, model;
in vec3 position;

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

vec4 placeVertex(inout vec3 axis) {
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
"""

_LEAF_COORDS = """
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
"""

_LEAF_SAMPLE = """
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
"""

TREE_SHADOW = """#version 330
uniform mat4 camera;
in vec3 position;
in float polish;
out vec3 leafUV;
""" + _LEAF_COORDS + """
void main() {
    float material = leafCode(polish);
    leafUV = material < 0. ? leafCoords(material) : vec3(-1.);
    gl_Position = camera * vec4(position,1.);
}
"""

TREE_DEPTH = """#version 330
in vec3 leafUV;
out float transmission;
""" + _LEAF_SAMPLE + """
void main() {
    transmission = 0.;
    if (leafUV.z >= 0.) transmission = .45 + .55*leafTone(leafUV,1.);
}
"""

VERTEX = _CONTACT + _LEAF_COORDS + brake_glow.VERTEX + """
uniform vec4 storm;
uniform vec2 wind;
uniform int surface;
in vec3 normal, colour;
in float polish;
out vec3 world, n, paint;
out vec3 partPosition;
out vec3 leafUV;
out float shine;
""" + spectator_shader.VERTEX + f"""
const vec2 flagSize = vec2({FLAG_WIDTH},{FLAG_HEIGHT});
const vec2 pennantSize = vec2({PENNANT_DROP},{PENNANT_WIDTH});
""" + """

void main() {
    partPosition = position;
    leafUV = vec3(-1.);
    if (audience) {
        rotor = vec4(0.);
        spectator();
        return;
    }
    vec3 axis = normal;
    vec4 p = placeVertex(axis);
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
"""

SHADOW = _CONTACT + """
void main() {
    vec3 axis = vec3(0.);
    gl_Position = camera * placeVertex(axis);
}
"""

_AIR = """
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
"""

_ATMOSPHERE = _AIR + """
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
"""

LIGHTING = """
#version 330
""" + _ATMOSPHERE + _LEAF_SAMPLE + """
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

""" + environment.REFLECTIONS + exterior_lighting.SHADOWS + exterior_lighting.FINISHES + brake_glow.LIGHTING + vegetation.MATERIALS + """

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

""" + pit_surface.MATERIALS + """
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
// reveals more pieces without relocating the ones already on the asphalt.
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
    vec2 dx = vec2(dot(tangent,dFdx(paint.xy)),dFdx(paint.z));
    vec2 dy = vec2(dot(tangent,dFdy(paint.xy)),dFdy(paint.z));
    float detail = textureGrad(paving,metres*scale,dx*scale,dy*scale).r-128./255.;
    return detail*(1.-smoothstep(1.0,4.2,max(length(dx),length(dy))));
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
            base = adelaide ? texture(surrounds,(world.xy+border)/textureSize(surrounds,0)).rgb
                            : vec3(.36,.48,.27);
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
        float gritContrast = mix(.77,1.24,roughness);
        asphalt += gritCoverage*(1.-.76*marking)*((faces*.098-pores*.067)*gritContrast+patch*.048);
        asphalt = mix(vec3(.327,.341,.350),asphalt,smoothstep(.60,.81,distanceToEdge));
        if (!adelaide)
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
            // Thin foliage transmits warm sunlight. At grazing angles wet
            // leaves also catch a small, cooler highlight from the sky.
            float backlit = pow(max(0.,dot(-eye,sun)),3.)*lit*(1.-grey);
            result = mix(result,albedo,.12) + albedo*vec3(.44,.33,.095)*backlit;
            result = result*(1.-.12*storm.y) + vec3(.10,.14,.16)*storm.y*edge*lit;
        }
        if (surface == 2) result *= mix(.65,1.,smoothstep(.0,.34,world.z));
        else result *= mix(.79,1.,smoothstep(.0,.66,world.z));
        result += emission;
    }
    if (raceway && surface == 1) result = mix(result,albedo,.38);
    result *= mix(vec3(1.),vec3(.84,.92,1.),grey);
    if (perspective && !raceway) {
        // The focus can be a moving car well away from a fixed TV lens.
        result = aerial(result,-eye,length(world-eye_position),grey,adelaide ? 1. : 2.6);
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
"""

FULLSCREEN = """
#version 330
out vec2 uv;
void main() {
    uv = vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));
    gl_Position = vec4(uv*2.-1.,0.,1.);
}
"""

DOWNSAMPLE = """
#version 330
uniform sampler2D scene;
uniform float scale;
uniform vec4 motion;
uniform sampler2D depth_map, ground_height, coverage, turbulence, film;
uniform vec2 extent, wind;
uniform mat3 rays;
uniform vec3 eye_position;
uniform vec4 storm;
uniform float heat, near_clip;
uniform vec2 focus_depth;
uniform vec2 ambient_occlusion;  // strength and protected near-camera distance in metres
in vec2 uv;
out vec4 pixel;

// Sample the air column above the actual road, including crests and dips.
// Terrain samples sit on the mesh vertices, half a texel in from each end.
float hotAir(vec3 point) {
    vec2 at = point.xy/extent;
    if (max(abs(at.x-.5),abs(at.y-.5)) > .5) return 0.;
    vec2 grid = vec2(textureSize(ground_height,0));
    float z = textureLod(ground_height,(at*(grid-1.)+.5)/grid,0.).r;
    float height = point.z-z;
    float layer = smoothstep(-.16,.12,height)*(1.-smoothstep(.45,1.85,height));
    float paved = smoothstep(.45,.64,textureLod(coverage,at,0.).r);
    if (storm.z > 0.)
        paved *= 1.-smoothstep(.01,.10,textureLod(film,point.xy*storm.z,0.).r);
    return paved*layer;
}

vec2 refractRoad(float depth) {
    vec3 ray = rays*vec3(uv*2.-1.,1.);
    // Infinite far projection. The length converts clip W to metres even
    // for chase and TV lenses whose W is one at the camera's focus.
    float nearMetres = near_clip*length(ray);
    float metres = nearMetres/max(1.-depth,.000001);
    ray = normalize(ray);
    if (metres < 28. || abs(ray.z) > .25) return uv;
    vec3 path = ray*min(metres,230.);
    float layer = .22*hotAir(eye_position+.35*path)
                + .34*hotAir(eye_position+.65*path)
                + .44*hotAir(eye_position+.90*path);
    float strength = heat*layer*smoothstep(28.,105.,metres);
    if (strength <= .001) return uv;

    // Two rising currents, mostly vertical refraction. Angular coordinates
    // follow a panning lens and wrap an integer number of noise tiles.
    vec2 p = vec2(atan(ray.y,ray.x)*(2./6.2831853),ray.z*.82);
    vec2 drift = storm.w*vec2(.009*wind.x,.029);
    vec2 gust = storm.w*vec2(.013*wind.y,.043);
    float a = textureLod(turbulence,p-drift,0.).r-.5;
    float b = textureLod(turbulence,p*vec2(2.,1.73)-gust,0.).r-.5;
    vec2 offset = vec2((a-b)*.0011,(a+.65*b)*.0038)*strength;
    // Do not pull a foreground silhouette into a distant patch.
    float other = textureLod(depth_map,uv+offset,0.).r;
    float clearance = nearMetres/max(1.-other,.000001);
    return uv + offset*smoothstep(20.,45.,clearance);
}

const vec2 contact_taps[8] = vec2[8](
    vec2(.44, 0.), vec2(-.44, 0.), vec2(0., .44), vec2(0., -.44),
    vec2(.59, .59), vec2(-.59, .59), vec2(-.59, -.59), vec2(.59, -.59)
);

float clipDistance(ivec2 at) {
    return near_clip / max(1. - texelFetch(depth_map, at, 0).r, .000001);
}

float contactOcclusion(vec2 at, ivec2 size) {
    ivec2 last = size - 1;
    ivec2 centre = clamp(ivec2(at * vec2(size)), ivec2(0), last);
    float z = clipDistance(centre);
    // Reconstruct positions from the same off-centre lens as the scene. The
    // rays convert clip W to metres, including cameras with scaled clip W.
    vec3 ray = rays * vec3((vec2(centre) + .5) * 2. / vec2(size) - 1., 1.);
    float rayLength = length(ray);
    float distance = z * rayLength;
    float nearGuard = ambient_occlusion.y;
    if (distance <= nearGuard || distance >= 68.) return 0.;

    vec3 stepX = rays[0] * (2. / float(size.x));
    vec3 stepY = rays[1] * (2. / float(size.y));
    vec2 metresPerPixel = z * vec2(length(stepX), length(stepY));
    float radius = min(.85, 36. * scale * min(metresPerPixel.x, metresPerPixel.y));
    vec2 reach = radius / metresPerPixel;
    float coverage = smoothstep(1.5, 3., min(reach.x, reach.y));
    if (coverage == 0. || min(centre.x, centre.y) == 0 || any(equal(centre, last))) return 0.;

    float left = clipDistance(centre - ivec2(1, 0));
    float right = clipDistance(centre + ivec2(1, 0));
    float top = clipDistance(centre - ivec2(0, 1));
    float bottom = clipDistance(centre + ivec2(0, 1));
    if (min(min(left, right), min(top, bottom)) * rayLength <= nearGuard) return 0.;
    // Use the lower depth gradient on each axis to keep the normal on its
    // own surface at silhouettes. Offset positions use exact texel centres.
    vec3 dx = abs(z-left) < abs(right-z) ? stepX*left + ray*(z-left)
                                        : stepX*right + ray*(right-z);
    vec3 dy = abs(z-top) < abs(bottom-z) ? stepY*top + ray*(z-top)
                                         : stepY*bottom + ray*(bottom-z);
    vec3 normal = normalize(cross(dx, dy));
    if (dot(normal, ray) > 0.) normal = -normal;

    float obscured = 0.;
    for (int i = 0; i < 8; ++i) {
        ivec2 tap = clamp(centre + ivec2(round(contact_taps[i] * reach)), ivec2(0), last);
        vec2 offset = vec2(tap - centre);
        float sampleZ = clipDistance(tap);
        if (sampleZ * rayLength <= nearGuard || abs(sampleZ-z) * rayLength > 2. * radius) continue;
        vec3 delta = (stepX*offset.x + stepY*offset.y)*sampleZ + ray*(sampleZ-z);
        float distance2 = dot(delta, delta);
        float height = dot(normal, delta);
        // Ignore coplanar surfaces and depth jumps beyond the contact radius.
        float weight = max(0., 1. - distance2/(radius*radius));
        obscured += max(0., height - .018) * inversesqrt(max(distance2, .0001)) * weight;
    }
    return min(.5 * obscured, 1.) * coverage * (1. - smoothstep(34., 68., distance));
}

void blurMotion(vec2 centre, vec2 size) {
    if (motion.w == 0. || pixel.a == 1.) return;

    // Differentiate clip.xy / clip.w along the car's travel. Sample up to
    // 32 mm either side of the current position, capped at 1.5 output pixels.
    vec2 flow = (motion.xy - (2.*uv - 1.) * motion.z) * (1. - pixel.a);
    vec2 offset = .032 * flow * size / scale;
    offset *= motion.w / max(1., length(offset) / 1.5);
    float weight = .16 * smoothstep(.1, .7, length(offset));
    if (weight == 0.) return;
    vec2 stepUV = offset * scale / size;
    vec4 a = texture(scene, centre - stepUV);
    vec4 b = texture(scene, centre + stepUV);
    // Reject taps on the car to avoid pulling its silhouette onto the road.
    vec2 keep = min(vec2(1.), (1. - vec2(a.a, b.a)) / (1. - pixel.a));
    pixel.rgb += weight * (keep.x * (a.rgb - pixel.rgb) + keep.y * (b.rgb - pixel.rgb));
}

void main() {
    vec2 centre = uv;
    float depth = 0.;
    if (focus_depth.y > 0.) {
        depth = textureLod(depth_map,uv,0.).r;
        if (heat > 0.) centre = refractRoad(depth);
    }
    // At 2x a single bilinear lookup averages the four source pixels.
    // At 1.5x each pair of output pixels spans three source texels.
    // Offset the taps to give weights (2/3, 1/3) then (1/3, 2/3) on each axis.
    vec2 size = vec2(textureSize(scene, 0));
    if (scale == 1.5) {
        vec2 d = (5./12.) / size;
        pixel = .25 * (texture(scene, centre + d) + texture(scene, centre - d)
                     + texture(scene, centre + vec2(d.x, -d.y))
                     + texture(scene, centre + vec2(-d.x, d.y)));
    } else {
        pixel = texture(scene, centre);
    }
    if (depth > focus_depth.x) {
        // The nearest depth within one output pixel protects the entire
        // antialiased silhouette of a car or fence against the background.
        vec2 dx = vec2(scale/size.x, 0.);
        vec2 dy = vec2(0., scale/size.y);
        float x = min(textureLod(depth_map,centre-dx,0.).r, textureLod(depth_map,centre+dx,0.).r);
        float y = min(textureLod(depth_map,centre-dy,0.).r, textureLod(depth_map,centre+dy,0.).r);
        float amount = smoothstep(focus_depth.x, focus_depth.y, min(depth, min(x,y)));
        vec3 soft = .25 * (textureLod(scene,centre-dx,0.).rgb + textureLod(scene,centre+dx,0.).rgb
                         + textureLod(scene,centre-dy,0.).rgb + textureLod(scene,centre+dy,0.).rgb);
        // Preserve the motion mask in alpha and most of the original detail.
        pixel.rgb = mix(pixel.rgb, soft, .40 * amount);
    }
    blurMotion(centre, size);
    if (ambient_occlusion.x > 0.) {
        float contact = contactOcclusion(centre, ivec2(size));
        pixel.rgb *= 1. - ambient_occlusion.x * contact;
    }
}
"""

DISTANT = """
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
"""

CITY_LIGHTING = """
#version 330
""" + _AIR + """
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
"""

_NOISE = """
float noise(vec2 xy) {
    vec2 p=floor(xy), k=fract(xy);
    k=k*k*(3.-2.*k);
    vec4 b = fract(sin(dot(p,vec2(41.,73.))+vec4(0.,41.,73.,114.))*12973.);
    return mix(mix(b.x,b.y,k.x),mix(b.z,b.w,k.x),k.y);
}
"""

HILLS_LIGHTING = """
#version 330
""" + _AIR + """
uniform vec3 eye;
uniform float clouds;
in vec3 world;
in vec3 slope;
out vec4 pixel;
""" + _NOISE + """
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
"""

SKY = """
#version 330
uniform bool adelaide;
uniform bool raceway;
uniform mat3 rays;
in vec2 uv;
out vec4 pixel;
""" + _ATMOSPHERE + _NOISE + """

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
"""

# Quads are generated from the race clock. No history buffer or random state is
# needed, so pausing, switching cameras and resuming a save reproduce the plume.
MIST = """
#version 330
uniform mat4 camera;
uniform vec4 source[52];       // two rear contacts per car: x,y,z, water
uniform vec4 motion[52];       // heading x,y, speed, yaw rate
uniform vec2 slope[52];        // local road grade and banking
uniform vec2 viewport;
uniform vec2 centre;
uniform vec2 wind;
uniform float seconds, rain, ppm;
uniform int drops;
out vec2 coord;
out float alpha;

const vec2 quad[6]=vec2[6](vec2(-1,-1),vec2(1,-1),vec2(-1,1),
                           vec2(-1,1),vec2(1,-1),vec2(1,1));
float rand(float p) {
    vec3 a=fract(vec3(p)*vec3(.1031,.103,.0973));
    a+=dot(a,a.yzx+33.33);
    return fract((a.x+a.y)*a.z);
}
void main(){
    coord = quad[gl_VertexID];
    int i = gl_InstanceID;
    float seed = float(i);
    float u=rand(seed+.25), v=rand(seed+.76), w=rand(seed+1.13);
    if (drops==1) {
        // Nearby shutter streaks, with the storm's bearing in camera space.
        float y=fract(u+seconds*(.75+w*.81));
        float x=fract(v+(y-.5)*wind.x);
        vec2 span=vec2(.53 + .36*w, 3. + 8.*w);
        span *= max(.75,viewport.y/768.);
        vec2 offset=coord*span;
        offset.x += offset.y*(wind.x + .075*(u-.5));
        vec2 p=vec2(x,y)*(viewport+32.)-16.+offset;
        gl_Position=vec4(2.*p/viewport-1.,0.,1.);
        alpha=(.13+.23*w)*rain;
        return;
    }
    int j=i/80;
    float side=(j%2==0)?-1.:1.;
    vec4 jet=source[j];
    vec2 axis=motion[j].xy;
    float speed=motion[j].z, yaw=motion[j].w;
    float life=.44+.25*u;
    float t=fract(seconds/life+w);
    float distance=(.13+t*speed*life*.81)*(.8+.38*v);
    float spread=(.10+u*.53)*distance;
    float turn=.5*distance*distance*yaw/max(speed,1.);
    float drift=side*spread*(.83-v)+turn;
    float rise=(.16 + t*(.96+1.28*u))*(1.-.51*t);
    vec3 p=jet.xyz+vec3(-distance*axis+drift*vec2(-axis.y,axis.x),
                         rise-distance*slope[j].x+drift*slope[j].y);
    vec4 clip=camera*vec4(p,1.);
    float radius=.12+t*(.53+u*1.03)+distance*.057;
    float focus=length(jet.xy-centre);
    float strength=jet.w*smoothstep(1.5,25.,speed);
    alpha=(.08+.17*v)*strength*(1.-smoothstep(.10,1.,t));
    if (i%80>=65) {
        // Fine droplets thrown higher than the bulk of the water.
        radius=min(.055,.010+u*.024);
        clip=camera*vec4(p+vec3(0,0,.3*sin(t*3.14159)),1.);
        alpha*=3.7;
    }
    // Do not let a camera inside a cloud occlude the entire field.
    alpha*=smoothstep(.24,.88,clip.w);
    alpha*=mix(.52,1.,smoothstep(1.35,3.,focus));
    clip.xy+=coord*radius*ppm*2./viewport;
    gl_Position=clip;
}
"""

MIST_LIGHT = """
#version 330
uniform int drops;
in vec2 coord;
in float alpha;
out vec4 pixel;
void main(){
    float attenuation=max(0.,1.-dot(coord,coord));
    if (drops==0) attenuation*=attenuation;
    pixel=vec4(.85,.91,.94,alpha*attenuation);
}
"""
