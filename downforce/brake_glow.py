"""Per-corner incandescence through the spokes and on the inboard discs."""

_LEVELS = 128


def pack_glow(wheels, glow):
    """Keep compression in the fraction of the GPU wheel's last component.

    Cold wheels retain their original value (0..0.038 m, or 1 on a rigid
    axle). Integers 2..129 encode heat, so even a bent or punctured wheel
    can glow. At peak heat a float32 still resolves 0.016 mm of deflection.
    """
    for wheel, heat in zip(wheels, glow, strict=True):
        level = round(_LEVELS * min(1.0, max(0.0, heat)))
        if level:
            drop = wheel[3, 3] if wheel[3, 2] != 0 else 0.0
            wheel[3, 3] = 1 + level + drop


VERTEX = f"""
out vec4 rotor;
void brakeMaterial(vec3 local, vec3 axis, float finish, float packedDrop) {{
    rotor = vec4(0.);
    if (packedDrop < 2.) return;
    float heat = (floor(packedDrop)-1.) / {_LEVELS}.0;
    float r = length(local.xz);
    // Both wheel profiles use a flat, .15-polish annulus behind the spokes.
    // Exclude the similarly finished sidewall and the wet tread.
    bool disc = finish == .15 && abs(axis.y) > .999 && r < .155;
    rotor = vec4(heat,r,local.y,disc ? 1. : 0.);
}}
"""

LIGHTING = """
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
"""
