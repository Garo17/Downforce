"""Tileable road spray, chipped rubber and directional streaks for DF-89 paint."""

import numpy as np


def deposit_tile():
    """One metre of repeatable deposits. Store coverage so mips retain distant flecks."""
    rng = np.random.default_rng(1989)
    size = 512

    def field(rows, columns):
        # Smoothly interpolate across the tile boundary as well as inside it.
        samples = rng.random((rows, columns), dtype="f4")
        for axis, count in enumerate((rows, columns)):
            t = np.arange(size, dtype="f4") * (count / size)
            i = t.astype(int)
            f = (t - i).astype("f4").reshape((-1, 1) if axis == 0 else (1, -1))
            f = f * f * (3 - 2 * f)
            samples = samples.take(i, axis) * (1 - f) + samples.take((i + 1) % count, axis) * f
        return samples

    grain = rng.random((size, size), dtype="f4")
    haze = 0.47 * field(8, 8) + 0.31 * field(32, 32) + 0.22 * grain
    trails = 0.54 * field(90, 7) + 0.46 * field(225, 26)
    grit = np.clip((grain + haze * 0.3 - 1.05) * 11, 0, 1)
    # An impact leaves an uneven dark chip with a short, fading smear in
    # the direction of the airflow. Add a second population of tiny specks.
    seed = rng.random(grain.shape, dtype="f4")
    chips = np.clip((seed + 0.015 * trails - 1.001) * 220, 0, 1)
    large = np.clip((seed - 0.9982) * 900, 0, 1)
    for y, x, strength in (
        (0, 1, 0.98),
        (0, 2, 0.83),
        (0, 3, 0.55),
        (0, 4, 0.33),
        (0, 5, 0.16),
        (-1, 1, 0.91),
        (-1, 2, 0.76),
        (-1, 3, 0.5),
        (1, 0, 0.66),
        (1, 1, 0.71),
    ):
        chips = np.maximum(chips, np.roll(large, (y, x), axis=(0, 1)) * strength)
    layers = np.stack((haze, trails, grit, chips), axis=2)
    return np.rint(layers * 255).astype("u1")


def deposit_texture(gpu):
    if getattr(gpu, "deposits_1989", None) is None:
        pixels = deposit_tile()
        texture = gpu._keep(gpu.ctx.texture(pixels.shape[:2], 4, pixels))
        texture.build_mipmaps()
        texture.anisotropy = min(4, gpu.anisotropy)
        gpu.deposits_1989 = texture
    return gpu.deposits_1989


DEPOSITS = """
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
"""
