"""A single repeating tread texture shared by all the 1989 wheels."""

import numpy as np


def tread_tile():
    """Roll direction runs along X. Wrap all four channels around the tyre."""
    rng = np.random.default_rng(89)
    height, width = 256, 1024

    def field(rows, columns):
        noise = rng.random((rows, columns), dtype="f4")
        for axis, size in enumerate((height, width)):
            count = noise.shape[axis]
            x = np.arange(size, dtype="f4") * (count / size)
            i = x.astype(int)
            t = (x - i).astype("f4").reshape((-1, 1) if not axis else (1, -1))
            t = t * t * (3 - 2 * t)
            noise = noise.take(i, axis) * (1 - t) + noise.take((i + 1) % count, axis) * t
        return noise

    speck = rng.random((height, width), dtype="f4")
    # Fine rolling lines, broader patches of abraded rubber and little
    # clumps of rolled-up grain. Store relief around neutral grey so that
    # the shadows and lips soften together through the mip chain.
    lines = 0.53 * field(215, 19) + 0.31 * field(118, 74) + 0.16 * speck
    scuffs = 0.42 * field(23, 13) + 0.36 * field(61, 58) + 0.22 * field(92, 165)
    roll = field(119, 185) * 0.64 + speck * 0.20 + scuffs * 0.16
    clumps = np.clip((roll - 0.66) * 9, 0, 1)
    grain = 0.5 + 0.37 * np.roll(clumps, 1, axis=0) - 0.49 * clumps
    heat = field(47, 195) * 0.68 + field(55, 77) * 0.24 + speck * 0.08
    lip = np.clip(1 - abs(heat - 0.735) * 22, 0, 1)
    pits = 0.5 + 0.31 * lip - 0.5 * np.clip((heat - 0.755) * 16, 0, 1)
    return np.rint(np.stack((lines, scuffs, grain, pits), axis=2) * 255).astype("u1")


def tread_texture(gpu):
    if getattr(gpu, "tread_1989", None) is None:
        pixels = tread_tile()
        tile = gpu._keep(gpu.ctx.texture(pixels.shape[1::-1], 4, pixels))
        tile.build_mipmaps()
        tile.anisotropy = min(4, gpu.anisotropy)
        gpu.tread_1989 = tile
    return gpu.tread_1989


TREAD = """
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
"""
