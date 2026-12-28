"""Trackside reflections from five-sided probes along the circuit."""

import numpy as np

from .visibility import render_visible

# Two texels of overscan keep bilinear taps on the same face through mip 1.
FACE = 48
COLUMNS = 12
MAX_STATIONS = COLUMNS * 32
SCALE = (FACE - 4) / FACE
NO_PROBES = bytes(3 * 4 * 4)  # Two vec4 origins and the blend parameters.


def stations(track, terrain):
    """Use road height, including the upper level of a crossover."""
    n = len(track.route)
    count = min(n, MAX_STATIONS, max(4, round(track.length / 10)))
    indices = np.arange(count) * n // count
    xy = np.asarray(track.route)[indices]
    if track.decks:
        z = [terrain.road_sample(x, y, track.route_elevations[i])
             for i, (x, y) in zip(indices, xy, strict=True)]
    else:
        z = terrain.sample(*xy.T)
    return np.column_stack((xy, z)).astype("f4")


def cameras(centres):
    """World-aligned ±X, ±Y and overhead views. The road supplies the nadir."""
    x, y, z = np.eye(3, dtype="f4")
    near, far = .35, 100.
    for forward, right, up in ((x, y, z), (-x, -y, z), (y, -x, z), (-y, x, z), (z, x, y)):
        m = np.empty((len(centres), 4, 4), dtype="f4")
        m[:, :, :3] = (right * SCALE, up * SCALE, forward * ((far + near) / (far - near)), forward)
        m[:, :, 3] = -centres @ m[0, :, :3].T
        m[:, 2, 3] -= 2 * near * far / (far - near)
        yield m


class Environment:
    def __init__(self, gpu):
        self.points = stations(gpu.track, gpu.terrain)
        self.steps = np.roll(self.points, -1, axis=0) - self.points
        self.project = self.steps / np.maximum((self.steps**2).sum(axis=1, keepdims=True), .001)
        self.origins = self.points + np.array([0, 0, .73], dtype="f4")
        rows = (len(self.points) + COLUMNS - 1) // COLUMNS
        size = (5 * COLUMNS * FACE, rows * FACE)
        self.texture = gpu._keep(gpu.ctx.texture(size, 4))
        # The full Adelaide grid already fingerprints the course, geometry
        # and sign artwork. Share its discardable cache across quality levels.
        cache = gpu.grid_cache
        key = "environment-v1"
        hit = cache.load(key, 1) if cache else None
        shape = (size[1], size[0], 4)
        if hit and hit[0].shape == shape and hit[0].dtype == np.uint8:
            self.texture.write(hit[0])
        else:
            self._bake(gpu)
            if cache and cache.folder is not None:
                cache.save(key, np.frombuffer(self.texture.read(), "u1").reshape(shape))
        self.texture.build_mipmaps(max_level=1)

    def _bake(self, gpu):
        depth = gpu.ctx.depth_renderbuffer(self.texture.size)
        target = gpu.ctx.framebuffer([self.texture], depth)
        try:
            self._capture(gpu, target)
        finally:
            target.release()
            depth.release()

    def _capture(self, gpu, target):
        # Reuse the wet mirror's unlit scenery pass, including leaf cutouts
        # and printed artwork. Empty texels let the live cloud deck through.
        target.use()
        target.clear(0, 0, 0, 0, depth=1)
        gpu.ctx.enable_only(gpu.gl.DEPTH_TEST)
        program = gpu.main
        program["plane"].value = (0, 0, 0, 1)
        program["surface"].value = 3
        program["model"].write(gpu.identity)
        if gpu.posters is not None:
            gpu.posters.use(7)
        if gpu.sprays is not None:
            gpu.sprays.use(11)
        gpu.noise.use(8)
        camera = program["camera"]
        for face, views in enumerate(cameras(self.origins)):
            for index, view in enumerate(views):
                row, column = divmod(index, COLUMNS)
                target.viewport = ((column * 5 + face) * FACE, row * FACE, FACE, FACE)
                camera.write(view.T.copy())
                render_visible(gpu.furniture[0], view)

    def pairs(self, poses):
        """Nearest segment and continuous weights, including across the start line."""
        cars = np.array([(p.x, p.y, p.z) for p in poses], dtype="f4")
        delta = cars[:, None] - self.points
        t = np.einsum("ijk,jk->ij", delta, self.project).clip(0, 1)
        delta -= t[:, :, None] * self.steps
        d2 = np.einsum("ijk,ijk->ij", delta, delta)
        first = d2.argmin(axis=1)
        second = (first + 1) % len(self.points)
        rows = np.arange(len(poses))
        result = np.zeros((len(poses), 3, 4), dtype="f4")
        result[:, 0, :3] = self.origins[first]
        result[:, 1, :3] = self.origins[second]
        result[:, 0, 3] = first
        result[:, 1, 3] = second
        result[:, 2, 0] = t[rows, first]
        # Fall back to open sky if a car leaves the circuit.
        result[:, 2, 1] = np.clip((24 - np.sqrt(d2[rows, first])) / 12, 0, 1)
        return {p.number: data for p, data in zip(poses, result, strict=True)}


REFLECTIONS = f"""
const float probeScale = {SCALE};
const float probeColumns = {float(COLUMNS)};
const float probeFace = {float(FACE)};
""" + """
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
"""
