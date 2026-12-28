"""Local sunlight and material detail shared by the DF-89 cameras."""

import numpy as np


def light_camera(sun, centre=(0.37, 0, 0.59), span=1.0):
    """Orthographic volume about the steering column or a world-space car."""
    # Rotate the XY basis onto the plane normal to the sun. Unlike a
    # projection onto the road this stays well conditioned at low sun.
    x, y, z = sun / np.linalg.norm(sun)
    # Use the opposite pole if the car rolls beyond vertical.
    pole = -1 if z < -0.5 else 1
    a = 1 / (1 + pole * z)
    camera = np.eye(4, dtype="f4")
    camera[:3, :3] = (
        (1 - a * x * x, -a * x * y, -pole * x),
        (-a * x * y, 1 - a * y * y, -pole * y),
        (-x, -y, -z),
    )
    camera[:3, :3] *= 2 / span
    camera[:3, 3] = -camera[:3, :3] @ centre
    return camera


def material_tile():
    """Repeatable nap, leather grain, brush marks and a two-over-two carbon twill."""
    rng = np.random.default_rng(89)
    size = 256

    def blur(field, axis):
        return 0.5 * field + 0.25 * (np.roll(field, -1, axis) + np.roll(field, 1, axis))

    def channel(field):
        return np.clip(127 + (field - field.mean()) * (48 / field.std()), 0, 255).astype("u1")

    # Filter across the tile boundary so the texture also repeats at grazing
    # angles and on the smaller mip levels.
    noise = rng.standard_normal((size, size))
    fleece = noise + 1.5 * blur(blur(noise, 0), 1)
    pores = rng.standard_normal(noise.shape)
    for _ in range(3):
        pores = blur(blur(pores, 0), 1)
    leather = np.minimum(abs(pores) * 4, 1) + 0.15 * noise
    brush = rng.standard_normal(noise.shape)
    for _ in range(9):
        brush = blur(brush, 1)
    y, x = np.indices(noise.shape) / 8
    warp = (np.floor(x) - np.floor(y)) % 4 < 2
    cross = np.where(warp, x, y) % 1
    strand = np.sin(np.pi * cross) ** 0.45
    twill = strand * np.where(warp, 1.0, 0.58) + 0.055 * noise
    return np.stack([channel(f) for f in (fleece, leather, brush, twill)], axis=2)


def material_texture(gpu):
    """Both passes use the same mip chain, owned by this graphics worker."""
    if getattr(gpu, "detail_1989", None) is None:
        tile = material_tile()
        texture = gpu._keep(gpu.ctx.texture(tile.shape[:2], 4, tile))
        texture.build_mipmaps()
        texture.anisotropy = min(gpu.anisotropy, 4)
        gpu.detail_1989 = texture
    return gpu.detail_1989


LIGHTING = """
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
"""
