"""Turf and bark for the 3D circuit renderer."""

import math
import random

import numpy as np
import pygame as pg


def weather_noise():
    """Repeatable grain shared by the weather and the pit materials."""
    return np.random.default_rng(1967).integers(256, size=(256, 256), dtype="u1")


def surface_noise():
    """Keep weather noise in red. Green holds a tile of cut grass seen from above."""
    noise = weather_noise()
    rng = random.Random(1956)
    # Draw at double resolution so even narrow, sunlit tips survive filtering.
    # A blade crossing a seam continues on the opposite side of the tile.
    tile = pg.Surface((512, 512), depth=8)
    tile.fill(102)
    for _ in range(6500):
        x, y = rng.randrange(512), rng.randrange(512)
        angle = rng.gauss(0.45, 0.83)
        length = rng.uniform(8, 38)
        u, v = math.cos(angle), math.sin(angle)
        width = rng.uniform(1.1, 3.1)
        ink = rng.randint(62, 215)
        xs = (x, x + 512) if x < 40 else (x, x - 512) if x > 471 else (x,)
        ys = (y, y + 512) if y < 40 else (y, y - 512) if y > 471 else (y,)
        for a in xs:
            for b in ys:
                tip = a + u * length, b + v * length
                pg.draw.polygon(
                    tile, ink - 40, ((a + v * width, b - u * width), (a, b), tip)
                )
                pg.draw.polygon(
                    tile, ink + 36, ((a, b), (a - v * width, b + u * width), tip)
                )
    grass = pg.surfarray.array2d(tile).T.reshape(256, 2, 256, 2).mean(axis=(1, 3))
    grass = np.clip(grass - grass.mean() + 128, 0, 255).astype("u1")
    return np.stack((noise, grass), axis=-1)


MATERIALS = """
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
    if (width < .24) {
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
"""
