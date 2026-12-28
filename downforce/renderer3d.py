"""Optional, offscreen depth-buffered renderer for GP1 circuits."""

import multiprocessing as mp
import os
import sys
from contextlib import suppress
from itertools import chain
from math import cos, sin
from pathlib import Path
from struct import unpack_from
from time import perf_counter

import numpy as np
import pygame as pg

from . import graphics, pit_surface, shaders, vegetation
from .cockpit_lighting import light_camera, material_texture
from .driver_1989_mesh import SIGMA_NUMBER
from .environment import NO_PROBES, Environment
from .grime_1989 import deposit_texture
from .pack import grid
from .scene3d import Projection, tyre_half_width
from .scenery import landscape
from .terrain import Terrain
from .tyre_1989 import FRESH
from .tyre_finish import tread_texture
from .visibility import render_visible, static_vao, tiled_indices


def _uniform(m):
    return np.ascontiguousarray(m.T, dtype="f4").tobytes()


def _tyre_uniform(car, corner):
    """Mirror the strip order on the left and keep each wheel's marks distinct."""
    tyre = car.tyres[corner]
    front = corner < 2
    across = (1 if corner % 2 else -1) / tyre_half_width(front, car.vintage)
    return (
        *tyre.wear, tyre.spot,
        *tyre.grain, tyre.pickup,
        *tyre.blister, 0.0,
        0.306 if front else 0.344, across, 4 * car.number + corner, float(tyre != FRESH[corner]),
    )


def _focus_depths(view, near_clip):
    """Depth buffer values for the start and end of the far focus falloff."""
    # The infinite projection gives depth = 1 - near_clip / W. Some lenses
    # scale W to one at the subject. Keep that subject sharp even from the air.
    w = view.matrix[3]
    per_metre = np.linalg.norm(w[:3])
    subject = w @ (*view.origin, view.altitude, 1)
    start = max(80 * per_metre, subject + 15 * per_metre)
    end = start + 200 * per_metre
    return 1 - near_clip / start, 1 - near_clip / end


def _motion(view, poses):
    """Project forward travel into clip space for the two driving cameras."""
    if view.mode in (1, 3) and not getattr(view, "rear", False) and poses:
        car = next(p for p in poses if (p.x, p.y) == view.origin)
        # Ease in above 54 km/h. Use a fixed exposure independent of frame rate.
        t = min(1.0, max(0.0, (abs(car.speed) - 15) / 60))
        if t:
            c = cos(car.pitch)
            forward = (c * cos(car.heading), c * sin(car.heading), sin(car.pitch))
            x, y, _, w = view.matrix[:, :3] @ forward
            return x, y, w, t * t * (3 - 2 * t)
    return 0.0, 0.0, 0.0, 0.0


def _sun(x, y, w, h, altitude=0, depth=40, direction=shaders.DEFAULT_SUN):
    # Parallel projection along the same light direction as the material shader.
    sx, sy = direction[0] / direction[2], direction[1] / direction[2]
    return np.array(
        [
            [2 / w, 0, -2 * sx / w, -2 * (x - sx * altitude) / w],
            [0, 2 / h, -2 * sy / h, -2 * (y - sy * altitude) / h],
            [0, 0, -1 / depth, altitude / depth],
            [0, 0, 0, 1],
        ],
        dtype="f4",
    )


def _blur_road(road, step, passes):
    """Apply a separable 1:4:6:4:1 filter in place, with clamped ends."""
    for axis in (0, 1) * passes:
        rows = np.swapaxes(road, 0, axis)
        p = np.pad(rows, ((2 * step, 2 * step), (0, 0)), mode="edge")
        rows[:] = (
            p[: -4 * step]
            + p[4 * step :]
            + 4 * (p[step : -3 * step] + p[3 * step : -step])
            + 6 * rows
        ) / 16


def _painted_edges(road):
    # Smooth the half-metre steps on shallow diagonals. Doubling the blur
    # radius from 1 to 2 m also halves the slope, so restore it before
    # locating the paint. Keep the finer outline where the wider filter
    # would fill a narrow gap or cut across a tight corner.
    fine = road.astype("f4")
    _blur_road(fine, 1, 4)
    wide = fine.copy()
    _blur_road(wide, 2, 3)
    fine = 2 * fine - 0.5
    shift = 4 * wide - 1.5 - fine
    # Fade back to the fine ramp for differences between 1/8 and 1/4
    # of its range. This limits the adjustment to 1/8 of the ramp.
    weight = np.clip(2 - 8 * np.abs(shift), 0, 1)
    return (np.clip(fine + weight * shift, 0, 1) * 255).astype("u1")


def _road_mask(track):
    """Filter the painted edge stripe independently of the collision grid."""
    if getattr(track, "wall_gap", None) is not None:
        from .designed_track import street_coverage

        return street_coverage(track)
    cells = getattr(track, "ground_cells", track.cells)
    mask = np.zeros(cells.shape, dtype="u1")
    # Bound scratch space on large maps. Include the full filter radius
    # (4 passes of 2 cells and 3 of 4) so adjoining tiles agree exactly.
    size, margin = 256, 20
    for y in range(0, cells.shape[0], size):
        for x in range(0, cells.shape[1], size):
            top, left = max(0, y - margin), max(0, x - margin)
            road = cells[top : y + size + margin, left : x + size + margin] == 1
            if road.any():
                dy, dx = y - top, x - left
                tile = _painted_edges(road)
                mask[y : y + size, x : x + size] = tile[dy : dy + size, dx : dx + size]
    return mask


class _GPU:
    def __init__(self, track, pixels, grid_size=6, quality=graphics.STANDARD):
        # Import here so simulations, startup, and software-only builds work without GL.
        import moderngl as gl

        self.gl = gl
        self.grandstands = []
        self.spectators = []
        self.crowd = None
        self.pixels = pixels
        self.ctx = None
        self.resources = []
        self.track = track
        self.billboards = None
        self.targets = {}
        self.scenes = {}
        self.depth_scenes = {}
        self.bodies = {}
        self.body_numbers = {}
        self.media_models = {}
        self.emergency_models = {}
        self.helicopter = None
        self.mirror_parts = {}
        self.dashboard = self.rear_image = None
        self.films = None
        self.timings = {}
        try:
            settings = (
                {"backend": "egl"}
                if sys.platform.startswith("linux") and not os.getenv("DISPLAY")
                else {}
            )
            self.ctx = gl.create_standalone_context(require=330, **settings)
            # Transparent effects fade out the underlying motion mask without
            # introducing motion on a stationary surface (e.g. rain over a car).
            self.ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA
            self.device = self.ctx.info["GL_RENDERER"]
            self.quality = quality
            self.samples = min(quality.samples, self.ctx.max_samples)
            self.anisotropy = min(quality.anisotropy, self.ctx.max_anisotropy)
            self._load(track, grid_size)
        except Exception:
            self.close()
            raise

    def _keep(self, obj):
        self.resources.append(obj)
        return obj

    def close(self):
        if self.ctx is not None:
            try:
                for obj in reversed(self.resources):
                    obj.release()
            finally:
                self.resources.clear()
                self.ctx.release()
                self.ctx = None

    def _surface_map(self, data):
        """Filter a single road or pit strip without tiling past its edges."""
        channels = 1 if data.ndim == 2 else data.shape[2]
        texture = self._keep(self.ctx.texture(data.shape[1::-1], channels, data))
        texture.build_mipmaps()
        texture.anisotropy = self.anisotropy
        texture.repeat_x = texture.repeat_y = False
        return texture

    def _mesh(self, vertices, indices=None, *, dynamic=False, foliage=False):
        buf = self._keep(self.ctx.buffer(vertices, dynamic=dynamic))
        mesh = self._mesh_views(buf, indices, foliage=foliage)
        return (*mesh, buf) if dynamic else mesh

    def _mesh_views(self, buf, indices, *, foliage=False):
        """Build colour and depth draws over the same vertex buffer."""
        index = self._keep(self.ctx.buffer(indices)) if indices is not None else None
        normal = self._keep(
            self.ctx.vertex_array(
                self.main, [(buf, "3f 3f 3f 1f", "position", "normal", "colour", "polish")], index
            )
        )
        if foliage:
            # Only the static scenery pass needs alpha-tested leaf silhouettes.
            depth = self._keep(
                self.ctx.program(vertex_shader=shaders.TREE_SHADOW, fragment_shader=shaders.TREE_DEPTH)
            )
            depth["sprays"].value = 11
            shadow = self._keep(self.ctx.vertex_array(depth, [(buf, "3f 24x 1f", "position", "polish")], index))
        else:
            shadow = self._keep(self.ctx.vertex_array(self.depth, [(buf, "3f 28x", "position")], index))
        return normal, shadow

    def sigma_driver(
        self, angle, speed, elapsed, helmet=False, *, shift_reach=0.0, shift_throw=0.0,
        tearoff=0.0, tearoff_grip=None, gesture=None,
    ):
        """Upload the seated driver once, only for scenes with the #07 DF-89."""
        if self.sigma is None:
            from .driver_1989_mesh import sigma_helmet
            from .skinning import Sigma

            # Cut the Wren paint once during driver load, outside the first H toggle.
            sigma_helmet()
            with np.load(Path(__file__).with_name("data") / "sigma_1989.npz") as model:
                rgb = model["rgb"]
                atlas = self._keep(self.ctx.texture(rgb.shape[1::-1], 3, rgb))
                atlas.build_mipmaps()
                atlas.anisotropy = self.anisotropy
                self.driver_atlas = atlas
                atlas.use(12)
                # Keep the common mesh layout for shadows and wet reflections.
                # UV replaces red and green, polish 2 selects the driver's atlas.
                vertices = np.pad(model["vertices"], ((0, 0), (0, 2)))
                vertices[:, 9] = 2
                self.sigma = Sigma(self, model, vertices)
        return self.sigma.pose(
            angle, speed, elapsed, helmet, shift_reach=shift_reach, shift_throw=shift_throw,
            tearoff=tearoff, tearoff_grip=tearoff_grip, gesture=gesture,
        )

    def _map(self, size, colour=None):
        tex = self._keep(self.ctx.depth_texture(size))
        tex.compare_func = "<="
        tex.repeat_x = tex.repeat_y = False
        attachments = [] if colour is None else [colour]
        target = self._keep(self.ctx.framebuffer(attachments, depth_attachment=tex))
        return tex, target

    def _load(self, track, grid_size):
        from . import damage3d, storm
        from .car_mesh import wheel_mesh
        from .goldstone import scenery_mesh
        from .raceway_map import layout

        c = self.ctx
        reduce = self._keep(
            c.program(vertex_shader=shaders.FULLSCREEN, fragment_shader=shaders.DOWNSAMPLE)
        )
        reduce["scale"].value = self.quality.scale
        reduce["depth_map"].value = 1
        self.downsample = self._keep(c.vertex_array(reduce, []))
        self.main = self._keep(
            c.program(vertex_shader=shaders.VERTEX, fragment_shader=shaders.LIGHTING)
        )
        self.depth = self._keep(
            c.program(vertex_shader=shaders.SHADOW, fragment_shader="#version 330\nvoid main(){}")
        )
        self.sky = self._keep(c.program(vertex_shader=shaders.FULLSCREEN, fragment_shader=shaders.SKY))
        self.sky_vao = self._keep(c.vertex_array(self.sky, []))
        self.wheels = [self._mesh(wheel_mesh(front)) for front in (True, False)]
        # Cached wheel draws stay alive for the lifetime of this worker.
        # Damage can turn off deflection, so the packed support radius
        # alone cannot identify a wheel in the material shader.
        self.wheel_draws = {id(mesh) for mesh in self.wheels}
        self.dynamic, self.car_fb = self._map((1536, 1536))
        self.car_atlas = None
        self.identity = _uniform(np.eye(4))
        for i, name in enumerate(("grass", "permanent", "moving", "coverage")):
            self.main[name].value = i
        self.main["posters"].value = 7
        self.main["rubber"].value = 6
        self.main["sprays"].value = 11
        self.main["decals"].value = 12
        self.driver_atlas = None
        self.main["paving"].value = 10
        self.service_wear = None
        self.main["fan_flags"].value = 15
        self.wake_cars = np.empty((26, 4), "f4")
        self.wake_velocity = np.empty((26, 2), "f4")
        self.main["canopy"].value = 13
        self.sigma = None
        self.grid_cast = None
        self.grid_crews = None
        self.wheel_pickup_crew = None
        self.grid_cache = None
        self.sprays = None
        self.posters = None
        self.positions = np.zeros((self.main["chassis"].array_length, 4), dtype="f4")
        self.pit_box = None
        self.storm = None
        self.exhaust = None
        self.furniture = None
        self.environment = None
        self.raceway_props = None
        self.race_control = None
        self.hills = self.city = None
        # The standalone service view only needs the repeating red channel.
        noise = vegetation.weather_noise() if track is None else vegetation.surface_noise()
        self.noise = self._keep(c.texture(noise.shape[1::-1], 1 if track is None else 2, noise))
        self.noise.build_mipmaps()
        self.sky["turbulence"].value = self.main["turbulence"].value = 8
        if track is None:
            return
        self.main["surrounds"].value = 9
        self.sky["adelaide"].value = track.adelaide
        self.main["adelaide"].value = track.adelaide
        plan = layout(track)
        self.raceway = plan is not None
        self.sky["raceway"].value = self.raceway
        self.main["raceway"].value = self.raceway
        border = 700
        if track.adelaide:
            from .adelaide import hills_mesh
            from .adelaide_ads import print_boards
            from .adelaide_city import city_mesh
            from .adelaide_surrounds import BORDER, district
            from .grid_cache import GridCache, rgb

            if grid_size == 26:
                self.grid_cache = GridCache.for_track(track)

            border = BORDER
            cache = self.grid_cache
            if cache:
                outer = cache.array("district", lambda: rgb(district(track).ground))
            else:
                outer = rgb(district(track).ground)
            self.surrounds = self._keep(c.texture(outer.shape[1::-1], 3, outer))
            del outer
            self.surrounds.build_mipmaps()
            self.main["border"].value = border
            self.posters = self._keep(
                print_boards(c, self.anisotropy, cache=cache, parody=track.adelaide_parody)
            )

            def background(lighting, data, attributes, faces=None):
                program = self._keep(
                    c.program(vertex_shader=shaders.DISTANT, fragment_shader=lighting)
                )
                program["hills"].value = lighting == shaders.HILLS_LIGHTING
                buf = self._keep(c.buffer(data))
                index = self._keep(c.buffer(faces)) if faces is not None else None
                vao = self._keep(c.vertex_array(program, [(buf, *attributes)], index))
                return program, static_vao(vao, data, faces, hills=lighting == shaders.HILLS_LIGHTING)

            vertices, indices = hills_mesh()
            indices = tiled_indices(indices)
            self.hills = background(
                shaders.HILLS_LIGHTING, vertices, ("3f 3f", "position", "normal"), indices
            )
            self.city = background(
                shaders.CITY_LIGHTING, city_mesh(),
                ("3f 3f 3f 1f", "position", "normal", "colour", "spacing"),
            )
        self.terrain = terrain = Terrain(track)
        levels = terrain.field if terrain.field is not None else [[terrain.low]]
        heights = np.ascontiguousarray(levels, dtype="f4")
        self.ground_height = self._keep(c.texture(heights.shape[::-1], 1, heights, dtype="f4"))
        self.ground_height.repeat_x = self.ground_height.repeat_y = False
        reduce["ground_height"].value = 2
        reduce["coverage"].value = 3
        reduce["film"].value = 4
        reduce["turbulence"].value = 8
        reduce["extent"].value = track.width, track.height
        if track.adelaide:
            from .adelaide_event import RaceControl
            from .rescue_effects import Effects

            self.race_control = RaceControl(self, track, terrain, grid_size)
            self.fire_effects = Effects(self)
            if grid_size == 26:
                # The full Adelaide field always uses the 13 DF-89 liveries.
                self.race_control.boards.prepare(True, 0)
        if plan is not None:
            from .raceway_props import RacewayProps

            self.raceway_props = RacewayProps(self, plan)
        from .trails import RubberAtlas

        atlas = RubberAtlas(track)
        self.rubber = self._keep(c.texture(atlas.size, 1, bytes(atlas.size[0] * atlas.size[1])))
        rows, cols = atlas.lookup.shape[:2]
        self.rubber.write(atlas.lookup, viewport=(0, 0, cols * 2, rows), alignment=1)
        self.rubber.repeat_x = self.rubber.repeat_y = False
        self.main["rubberLayout"].value = atlas.metres, atlas.pitch, rows
        # Match the actual boxes to the session, even on an imported loop
        # too short or narrow for a six-car GP.
        if track.adelaide and grid_size == 26:
            from .adelaide_grid import grid as adelaide_grid

            slots = adelaide_grid(track)
        else:
            slots = grid(track) if grid_size == 6 else grid_size == 2
        vertices, indices = terrain.mesh(border)
        if track.adelaide:
            from . import adelaide_paving

            adelaide_paving.coordinates(track, terrain, vertices)
            if cache:
                paving = cache.array("paving", lambda: adelaide_paving.atlas(track, slots))
            else:
                paving = adelaide_paving.atlas(track, slots)
            self.paving = self._surface_map(paving)
            self.main["pavingLayout"].value = (
                adelaide_paving.LAP, adelaide_paving.ROW, adelaide_paving.WIDTH, adelaide_paving.PAD
            )
            del paving
            # Like the circuit paint, the pit frame is tied to the original
            # timing line, even after moving or reversing a practice start.
            road = track._base
            forward = road[1] - road[-1]
            self.main["pitFrame"].value = (*road[0], *(forward / np.linalg.norm(forward)))
            self.main["pitBoxes"].value = adelaide_paving.BOXES
            self.pit_ink = self._surface_map(pit_surface.markings())
            indices = tiled_indices(indices)
        self.floor = self._mesh(vertices, indices)
        if track.adelaide:
            self.floor = static_vao(self.floor[0], vertices, indices), self.floor[1]
        del vertices, indices
        furniture, ground = self._scenery(track, terrain, slots, scenery_mesh)
        if len(self.spectators):
            from .spectator_draw import Crowd

            self.crowd = Crowd(self, self.spectators)
            if track.adelaide:
                self.crowd.open_stands(track, terrain)
            self.spectators = self.crowd.seats
        # Calendar circuits store their leaf indices in a small positive
        # band. Skip the leaf array and shadow attachment on unplanted maps.
        foliage = track.adelaide or np.any(
            (furniture[:, 9] > 6 / 1024) & (furniture[:, 9] <= 6.5 / 1024)
        )
        if foliage:
            from .adelaide_trees import leaf_texture

            self.sprays = self._keep(leaf_texture(c))
        self.main["has_canopy"].value = bool(foliage)
        self.furniture = (
            self._mesh(furniture, foliage=foliage) if len(furniture) else None
        )
        if self.furniture:
            self.furniture = static_vao(self.furniture[0], furniture), self.furniture[1]
        self.grass = self._keep(c.texture(ground.shape[1::-1], 3, ground))
        del furniture, ground
        self.grass.build_mipmaps()
        self.grass.anisotropy = self.anisotropy
        self.grass.repeat_x = self.grass.repeat_y = False
        mask = _road_mask(track)
        self.coverage = self._keep(c.texture(mask.shape[::-1], 1, mask))
        # The shader locates contours on the original ramp. Coarse mip
        # averages move those contours in a grazing view.
        self.coverage.repeat_x = self.coverage.repeat_y = False
        size = (4096, 2560)
        self.canopy = None
        if self.sprays is not None:
            # Record leaf transmission alongside the nearest static caster.
            self.canopy = self._keep(c.texture(size, 1))
            self.canopy.repeat_x = self.canopy.repeat_y = False
        self.static, self.static_fb = self._map(size, self.canopy)
        self.static_sun = None
        self.main["extent"].value = track.width, track.height
        self.storm = storm.Storm(self)
        self.damage = damage3d.Effects(self)
        if self.furniture and len(track.route) >= 2:
            self.environment = Environment(self)

    def _static_shadows(self, direction):
        """Reproject scenery once per solar step, shared by every camera."""
        if direction == self.static_sun:
            return
        terrain = self.terrain
        relief = terrain.high - terrain.low
        static = _uniform(
            _sun(
                terrain.width / 2,
                terrain.height / 2,
                terrain.width + relief * abs(direction[0] / direction[2]),
                terrain.height + relief * abs(direction[1] / direction[2]),
                (terrain.low + terrain.high) / 2,
                max(40, relief / 2 + 24),
                direction,
            )
        )
        self.static_fb.use()
        self.static_fb.clear(depth=1)
        self.ctx.enable_only(self.gl.DEPTH_TEST)
        self.depth["camera"].write(static)
        self.depth["model"].write(self.identity)
        if self.furniture:
            if self.sprays is not None:
                self.sprays.use(11)
                self.furniture[1].program["camera"].write(static)
            self.furniture[1].render()
        self.static_light = static
        self.static_sun = direction

    def _scenery(self, track, terrain, slots, scenery_mesh):
        from .grid_cache import rgb

        tv = self.race_control.tv if self.race_control else None
        cache = self.grid_cache
        if cache:
            hit = cache.load("scenery", 5)
            if hit is not None:
                furniture, ground, stands, locations, spectators = hit
                try:
                    tv.restore(locations)
                except ValueError:
                    pass
                else:
                    self.grandstands.extend(map(tuple, stands.tolist()))
                    self.spectators = spectators
                    return furniture, ground
        park_trees = []
        furniture = scenery_mesh(
            track, terrain, grandstands=self.grandstands, television=tv, park_trees=park_trees,
            spectators=self.spectators,
        )
        image, _ = landscape(track, slots, flat=True, park_trees=park_trees)
        ground = rgb(image)
        if cache:
            cache.save("scenery", furniture, ground, np.asarray(self.grandstands), tv.locations(),
                       np.asarray(self.spectators, "f4"))
        return furniture, ground

    def _target(self, size, blur=False, with_depth=False, rear=False):
        c = self.ctx
        if size not in self.targets:
            internal = self.quality.size(size)
            colour = self._keep(c.renderbuffer(internal, components=4, samples=self.samples))
            depth = self._keep(c.depth_renderbuffer(internal, samples=self.samples))
            ms = self._keep(c.framebuffer([colour], depth))
            # Keep the finished rear image available for the DF-89 mirror glass.
            output = self._keep(c.texture(size, 4) if rear else c.renderbuffer(size, components=4))
            target = self._keep(c.framebuffer([output]))
            raw = np.frombuffer(self.pixels, dtype="u1", count=size[0] * size[1] * 4)
            self.targets[size] = ms, target, raw
        ms, target, raw = self.targets[size]
        # Standard resolves directly when no screen-space effects are needed.
        if ms.size == size and not (blur or with_depth):
            return ms, target, target, raw
        if size not in self.scenes:
            scene = self._keep(c.texture(ms.size, 4))
            scene.repeat_x = scene.repeat_y = False
            self.scenes[size] = self._keep(c.framebuffer([scene]))
        resolved = self.scenes[size]
        if with_depth:
            # Share the colour texture between colour-only and depth resolves.
            if size not in self.depth_scenes:
                depth = self._keep(c.depth_texture(ms.size))
                depth.compare_func = ""
                depth.repeat_x = depth.repeat_y = False
                depth.filter = self.gl.NEAREST, self.gl.NEAREST
                self.depth_scenes[size] = self._keep(c.framebuffer(resolved.color_attachments, depth))
            resolved = self.depth_scenes[size]
        return ms, resolved, target, raw

    def _cars(self, poses, paint, rear, view=None):
        from . import damage3d

        # The mirror pass immediately precedes the driver's view. Share the
        # articulated suspension buffers and transforms for that frame only.
        previous, self.mirror_parts = self.mirror_parts, {}
        for j, p in enumerate(poses):
            self.positions[j] = p.x, p.y, cos(p.heading), sin(p.heading)
        if getattr(view, "grid_time", None) is not None:
            from .grid_cars import parked_parts

            return parked_parts(self, view, poses, paint)
        self.parked = None
        parts = []
        for p in poses:
            cached = previous.get(p.number)
            if cached and cached[:2] == (p, paint):
                model = cached[2]
            else:
                model = [(mesh, _uniform(m)) for mesh, m in damage3d.parts(self, p, paint)]
            if rear:
                self.mirror_parts[p.number] = p, paint, model
            parts.extend(model)
        return parts

    def _near_shadows(self, view, direction, casters):
        """Reserve the right half of the moving map for the followed car."""
        side = self.dynamic.width
        if self.car_atlas is None:
            self.car_atlas = self._map((side * 2, side))
            self.car_atlas[0].filter = self.gl.LINEAR, self.gl.LINEAR
        atlas, target = self.car_atlas
        target.use()
        target.clear(depth=1, viewport=(0, 0, side * 2, side))
        # The depth and colour draws share deformed tyres, damaged panels,
        # moving linkages and the skinned driver. Include nearby cars and
        # people, even when they are just outside the colour camera.
        x, y = view.origin
        camera = light_camera(direction, (x, y, view.altitude + 0.5), span=8.0)
        light = _uniform(camera)
        self.main["nearLight"].write(light)
        self.depth["camera"].write(light)
        model = self.depth["model"]
        target.viewport = (side, 0, side, side)
        for mesh, transform in casters:
            # Translation column of the packed model. A 2.8 m bounding
            # sphere encloses the complete car, including both wings.
            px, py = unpack_from("ff", transform, 48)
            if (px - x) ** 2 + (py - y) ** 2 < 100:
                model.write(transform)
                mesh[1].render()
        target.viewport = (0, 0, side, side)
        return atlas

    def photos(self):
        if self.race_control is None:
            return ()
        return tuple(shot.info for shot in self.race_control.tv.press.roll)

    def photo(self, index):
        """Develop one exposure into the shared buffer without advancing the race."""
        press = self.race_control.tv.press
        shot = press.roll[index]
        with press.road_at(shot):
            self.draw(shot, shot.poses, shot.paint, shot.conditions)
        return shot.size

    def draw(self, view, poses, paint, conditions=None):
        from . import damage3d, exhaust
        from .storm import heat_shimmer, scene_elapsed

        start = perf_counter()
        motion = _motion(view, poses)
        in_box = poses is None
        aircraft = None if in_box else getattr(view, "aircraft", None)
        field = getattr(view, "poses", ()) if in_box else poses
        if in_box and getattr(view, "work", None):
            field = [job.car for job in view.work]
        # Both gear animations are specific to 1989, including the original
        # six-car championship which uses the player's chassis and paint.
        # A solo mirror excludes the driver's own car, but still sees the
        # same loose rubber as the forward view.
        entry = field[0] if field else getattr(view, "driver", None)
        df89 = bool(entry and (entry.vintage or entry.manual_lever or entry.paddles))
        if getattr(view, "inspection", False):
            from .inspection import Showroom

            if self.pit_box is None:
                self.pit_box = Showroom(self)
        elif in_box:
            from .pit3d import PitBox

            if self.pit_box is None:
                self.pit_box = PitBox(self)
            if view.crew89:
                if self.service_wear is None:
                    self.service_wear = self._surface_map(pit_surface.service_wear())
                # The circuit paving sampler is idle in the service camera.
                self.service_wear.use(10)
        if in_box:
            parts = [(mesh, _uniform(m)) for mesh, m in self.pit_box.parts(view, paint)]
            car_end = getattr(self.pit_box, "car_end", len(parts))
            poses = ()
        else:
            parts = self._cars(poses, paint, getattr(view, "rear", False), view)
            car_end = len(parts)
        # The mirror hides the driver's chassis, but loose wheels and
        # trackside actors still see all of the entrants.
        subjects = (*poses, view.driver) if hasattr(view, "driver") else poses
        scene_time = scene_elapsed(view, subjects, conditions)
        loose = {}
        figures = []
        if not in_box:
            carried = ()
            pickups = getattr(conditions, "wheel_pickups", ())
            hits = getattr(conditions, "npc_hits", ())
            if pickups or hits:
                from .wheel_marshal import WheelPickupCrew

                if self.wheel_pickup_crew is None:
                    self.wheel_pickup_crew = WheelPickupCrew(self, self.terrain)
                crew, carried = self.wheel_pickup_crew.frame(pickups, scene_time, hits)
                crew.extend(self.wheel_pickup_crew.reaction_parts(hits, scene_time))
                figures.extend((mesh, _uniform(model)) for mesh, model in crew)
            grounded = damage3d.loose_wheels(
                self, subjects, conditions, scene_time,
            )
            # A carried wheel uses the same material and tread state as a loose one.
            for mesh, model, number, vintage, corner in chain(grounded, carried):
                if vintage:
                    df89 = True
                    loose[len(parts)] = number, corner
                parts.append((mesh, _uniform(model)))
            if aircraft is not None:
                if self.helicopter is None:
                    from . import helicopter_mesh as heli

                    builds = heli.fuselage, heli.main_rotor, heli.tail_rotor, heli.camera, heli.yoke
                    self.helicopter = tuple(self._mesh(build()) for build in builds)
                    self.canopy_glass = self._mesh(heli.glazing())[0]
                transforms = (*aircraft.transforms(), aircraft.yoke())
                parts.extend(
                    (mesh, _uniform(model))
                    for mesh, model in zip(self.helicopter, transforms, strict=True)
                )
            if self.raceway_props:
                elapsed = poses[0].elapsed if poses else 0.0
                props = self.raceway_props
                parts.append((props.board, _uniform(props.rotation(elapsed))))
        direction = conditions.sun if conditions else shaders.DEFAULT_SUN
        actors = getattr(view, "actors", None)
        if actors:
            from .skinning import GridCast

            if self.grid_cast is None:
                self.grid_cast = GridCast(self)
            posed = self.grid_cast.pose(actors, view.eye, direction)
            figures.extend((mesh, _uniform(model)) for mesh, model in posed)
        if getattr(view, "grid_time", None) is not None and df89:
            from .grid_crew import GridCrews

            if self.grid_crews is None:
                self.grid_crews = GridCrews(self)
            figures.extend((mesh, _uniform(model)) for mesh, model in self.grid_crews.parts(view, poses))
        if getattr(view, "media", None) is not None:
            from .media_view import parts as media_parts

            figures.extend((mesh, _uniform(model)) for mesh, model in media_parts(self, view))
        if getattr(view, "emergency", None) is not None:
            from .emergency import parts as emergency_parts

            figures.extend((mesh, _uniform(model)) for mesh, model in emergency_parts(self, view))
        effects = getattr(self.pit_box, "effects", ()) if in_box else ()
        perspective = view.mode in (1, 3, 4, 5)
        dof = perspective and not in_box and not getattr(view, "rear", False)
        heat = heat_shimmer(conditions) if dof and view.mode != 5 else 0.0
        jets = exhaust.sources(view, poses, conditions)
        ms, resolved, target, raw = self._target(
            view.size, blur=bool(motion[3] or effects), with_depth=bool(dof or jets),
            rear=getattr(view, "rear", False),
        )
        brightness = conditions.brightness if conditions else 1.0
        if not in_box:
            self._static_shadows(direction)
        for program in (self.main, self.sky):
            program["direction"].value = direction
            program["brightness"].value = brightness
        self.ctx.enable_only(self.gl.DEPTH_TEST)
        span = 13 if in_box else 46 if view.mode in (1, 3, 4) else 88
        if in_box and getattr(view, "crew89", False) and view.mode == 4:
            span = max(span, 1.22 * view.size[0] / view.ppm)
        x, y = view.origin
        if view.mode == 5 or (len(poses) > 6 and view.mode in (0, 2)):
            # A wide shot centres the field even when following the tail car.
            # Project the centre of the screen onto the road at the focus height.
            m = view.matrix
            x, y = np.linalg.solve(m[:2, :2], -m[:2, 3] - m[:2, 2] * view.altitude)
            span = max(span, min(320, 1.5 * view.size[0] / view.ppm))
        sun_camera = _sun(round(x), round(y), span, span, view.altitude, direction=direction)
        light = _uniform(sun_camera)
        # Leave the workshop backdrop and the DF-89 apron out of the depth
        # pass so the workers and tools cast their own shadows on the floor.
        backdrop = getattr(view, "inspection", False) or getattr(view, "crew89", False)
        casters = parts[1:] if backdrop else parts
        # Use a single shadow sampler for both scales. The circuit shader
        # already uses all sixteen texture units on minimum-spec GL 3.3.
        near = df89 and view.mode != 5 and not getattr(view, "rear", False)
        self.main["nearShadows"].value = near
        if near:
            moving = self._near_shadows(view, direction, chain(casters, figures))
        else:
            moving = self.dynamic
            self.car_fb.use()
            self.car_fb.clear(depth=1)
        self.depth["camera"].write(light)
        matrix = self.depth["model"]
        for mesh, transform in chain(casters, figures):
            matrix.write(transform)
            mesh[1].render()
        from .flag_cloth import traffic

        wakes = traffic(subjects, conditions)
        self.main["wakeCount"].value = len(wakes)
        if wakes:
            for i, car in enumerate(wakes):
                self.wake_cars[i] = car[:4]
                self.wake_velocity[i] = car[4:]
            self.main["wakeCars"].write(self.wake_cars)
            self.main["wakeVelocity"].write(self.wake_velocity)
        if self.crowd and not in_box:
            self.crowd.prepare(scene_time, conditions)
            self.crowd.attention.prepare(scene_time, subjects, conditions)
            self.crowd.shadow(light, sun_camera, scene_time)
        signals = None
        if self.race_control and not in_box:
            if hasattr(view, "exposed_scene"):
                signals = view.exposed_scene
            else:
                signals = self.race_control.frame(
                    getattr(view, "signals", None), conditions, df89, paint, subjects,
                    now=scene_time, wakes=wakes,
                )
                self.race_control.tv.press.capture(subjects, paint, conditions, signals, view)
            self.race_control.draw(matrix, sun_camera, signals, shadow=True)
        if self.posters is not None:
            self.posters.use(7)
        if self.sprays is not None:
            self.sprays.use(11)
            self.canopy.use(13)
        self.main["season89"].value = df89
        self.noise.use(8)
        if self.storm:
            self.storm.prepare(view, poses, conditions, parts + figures if figures else parts, signals)
        ms.use()
        ms.clear(0.45, 0.63, 0.72, 1, depth=1)
        self.main["perspective"].value = perspective
        if perspective:
            self.ctx.disable(self.gl.DEPTH_TEST)
            # Clip x, y and w determine the actual rays and eye, including
            # the rolled cockpit, rear view and off-centre TV camera.
            projection = view.matrix[[0, 1, 3]]
            rays = np.linalg.inv(projection[:, :3])
            self.sky["rays"].write(_uniform(rays))
            eye = tuple(-rays @ projection[:, 3])
            self.sky["eye_position"].value = self.main["eye_position"].value = eye
            self.sky_vao.render(vertices=3)
            self.ctx.enable(self.gl.DEPTH_TEST)
            if self.hills:
                # Keep the long-range depth adjustment local to the hills.
                program, vao = self.hills
                program["direction"].value = direction
                program["brightness"].value = brightness
                program["eye"].value = eye
                program["camera"].write(_uniform(view.matrix))
                program["clouds"].value = conditions.clouds if conditions else 0
                render_visible(vao, view.matrix)
                ms.color_mask = (False, False, False, False)
                ms.clear(depth=1)
                ms.color_mask = (True, True, True, True)
                ms.use()  # Rebind the restored colour mask before drawing the road.
        if not in_box:
            if self.city:
                self.surrounds.use(9)
                self.paving.use(10)
                if not perspective:
                    eye = np.array((*view.origin, view.altitude)) + np.asarray(view.eye) * 1000
                program, vao = self.city
                program["perspective"].value = perspective
                program["direction"].value = direction
                program["brightness"].value = brightness
                program["eye"].value = tuple(eye)
                program["camera"].write(_uniform(view.matrix))
                program["clouds"].value = conditions.clouds if conditions else 0
                render_visible(vao, view.matrix)
            self.grass.use(0)
            self.coverage.use(3)
            for rect, data in getattr(view, "patches", ()):
                self.rubber.write(data, viewport=rect, alignment=1)
            self.rubber.use(6)
        (moving if in_box else self.static).use(1)
        moving.use(2)
        program = self.main
        program["sun_static"].write(light if in_box else self.static_light)
        program["camera"].write(_uniform(view.matrix))
        program["sun_cars"].write(light)
        # Allow for one shadow texel on the curved DF-89 panels. The sun
        # projection maps 80 metres into the shadow texture's depth range.
        program["body_bias"].value = min(0.0012, span / (self.dynamic.width * 80)) if df89 else 0
        program["to_eye"].value = view.eye
        program["focus"].value = view.origin
        program["focus_z"].value = view.altitude
        program["entries"].value = len(poses)
        program["chassis"].write(self.positions)
        matrix = program["model"]
        matrix.write(self.identity)
        if not in_box:
            program["surface"].value = 0
            # The floor and the driver never draw together. Share one sampler
            # so the full scene still fits a sixteen-unit graphics device.
            if self.city:
                self.pit_ink.use(12)
            render_visible(self.floor[0], view.matrix)
            if self.city and self.driver_atlas is not None:
                self.driver_atlas.use(12)
        if self.furniture and not in_box:
            if self.raceway:
                # Open the bore for the overhead and roadside cameras. The
                # cockpit and the chase camera both travel through the arch.
                program["open_pipe"].value = view.mode in (0, 2, 4, 5) and not getattr(view, "pursuit", False)
            program["surface"].value = 1
            render_visible(self.furniture[0], view.matrix)
            if self.crowd:
                self.crowd.draw(view.matrix, view.size[1])
            if self.race_control:
                # In the aerial view, let the scenery cutaway also clear
                # the Race Control cabin when it crosses the sight line.
                surface = None if view.mode == 5 else program["surface"]
                self.race_control.draw(matrix, view.matrix, signals, surface=surface)
        billboards = getattr(conditions, "billboards", ())
        if not in_box and billboards:
            from .paddock.billboards import Billboards

            if self.billboards is None:
                self.billboards = Billboards(self, self.track)
            program["surface"].value = 1
            matrix.write(self.identity)
            self.billboards.draw(billboards)
        program["surface"].value = 4 if in_box else 2
        # The road's district sampler is free until the next camera pass.
        # Each assembly starts with a unique chassis, even on the parked grid.
        probes = {}
        if self.environment and poses and perspective:
            self.environment.texture.use(9)
            probes = self.environment.pairs(poses)
        probe_uniform = program["probes"]
        if df89:
            # The next road pass rebinds grass, coverage and track rubber.
            material_texture(self).use(0)
            tread_texture(self).use(3)
            deposit_texture(self).use(6)
            entrants = {p.number: p for p in (subjects if loose else field)}
        helmet = self.bodies.get("sigma helmet")
        visor = None
        films = []
        car_start = 1 if in_box else 0
        finish = 0
        for index, (mesh, transform) in enumerate(parts):
            number = self.body_numbers.get(id(mesh))
            if probes and number is not None:
                probe_uniform.write(probes[number])
            if probes and index == car_end:
                probe_uniform.write(NO_PROBES)
            if df89:
                kind = 0
                if car_start <= index < car_end:
                    # Each assembly begins with its unique chassis, followed by
                    # the fitted wheels, whose meshes may be shared.
                    if number is not None:
                        car = entrants[number]
                        first_wheel = index + 1
                        missing_wheel = car.missing_wheel
                        program["grime"].value = car.grime
                        program["grimeSeed"].value = number
                        program["discSpeed"].value = car.speed
                        kind = 3
                    elif id(mesh) in self.wheel_draws:
                        corner = index - first_wheel
                        program["tyreState"].value = _tyre_uniform(car, corner + (corner >= missing_wheel))
                        kind = 2
                    else:
                        if car.visor.visible and mesh is self.bodies.get(("helmet", car.vintage, car.number)):
                            films.append((car, transform))
                        kind = 1
                elif loose and index in loose:
                    owner, corner = loose[index]
                    tyre_car = entrants.get(owner)
                    program["tyreState"].value = _tyre_uniform(tyre_car, corner) if tyre_car else (0.0,) * 16
                    kind = 2
                if finish != kind:
                    program["carFinish"].value = finish = kind
            if mesh is helmet:
                visor = transform
                sigma = entrants[SIGMA_NUMBER]
                if sigma.visor.visible:
                    films.append((sigma, transform))
            if self.raceway_props and mesh is self.raceway_props.board:
                program["surface"].value = 1
            matrix.write(transform)
            mesh[0].render()
        if finish:
            program["carFinish"].value = 0
        if figures:
            program["surface"].value = 5
            for mesh, transform in figures:
                matrix.write(transform)
                mesh[0].render()
        if visor is not None or aircraft is not None or films:
            # Use the opaque draws' depth for the face, visor frame and
            # windscreen trim. Neither clear shell casts a solid shadow.
            self.ctx.enable(self.gl.BLEND)
            if visor is not None:
                program["surface"].value = 7
                if probes:
                    probe_uniform.write(probes[SIGMA_NUMBER])
                matrix.write(visor)
                ms.depth_mask = False
                self.bodies["sigma visor"].render()
                ms.depth_mask = True
            if aircraft is not None:
                program["surface"].value = 6
                matrix.write(_uniform(aircraft.body))
                self.canopy_glass.render()
            if films:
                ms.depth_mask = False
                self._visor_films().draw(_uniform(view.matrix), films, brightness)
                ms.depth_mask = True
            self.ctx.disable(self.gl.BLEND)
        if probes:
            probe_uniform.write(NO_PROBES)
        if self.raceway_props and not in_box:
            props.draw(self, _uniform(view.matrix), self.positions[:len(poses)], elapsed)
        if effects or jets:
            self.ctx.copy_framebuffer(resolved, ms)
            ms.use()
            resolved.color_attachments[0].use(0)
            if jets:
                if self.exhaust is None:
                    self.exhaust = exhaust.Exhaust(self)
                resolved.depth_attachment.use(1)
                clock = conditions or getattr(view, "signals", None) or poses[0]
                self.exhaust.draw(view, jets, clock.elapsed)
                # The transparent passes leave depth intact. Resolve only
                # colour below, into the same texture as the first copy.
                resolved = self.scenes[view.size]
            else:
                from .pit_effects import Effects

                if not hasattr(self, "pit_effects"):
                    self.pit_effects = Effects(self)
                self.pit_effects.draw(view, effects)
        if self.storm:
            self.storm.draw(view, poses, conditions)
        if not in_box:
            self.damage.draw(view, poses, conditions)
            if signals and signals.plumes:
                self.fire_effects.draw(view, signals.plumes)
        if getattr(view, "rear", False):
            self.rear_image = target.color_attachments[0]
        elif getattr(view, "panel", None) is not None:
            if self.dashboard is None:
                from .dashboard_1989 import Dashboard

                self.dashboard = Dashboard(self)
            self.dashboard.draw(view, direction, brightness, conditions.clouds if conditions else 0.)
        self.ctx.copy_framebuffer(resolved, ms)
        if resolved is not target:
            target.use()
            self.ctx.enable_only(0)
            resolved.color_attachments[0].use(0)
            reduce = self.downsample.program
            reduce["motion"].value = motion
            reduce["heat"].value = heat
            ao = dof and not getattr(view, "pedal_camera", False)
            cabin = 2.1 if getattr(view, "panel", None) is not None else 0.0
            reduce["ambient_occlusion"].value = (0.30, cabin) if ao else (0.0, 0.0)
            if dof:
                self.depth_scenes[view.size].depth_attachment.use(1)
                near_clip = (view.matrix[3, 3] - view.matrix[2, 3]) * .5
                reduce["focus_depth"].value = _focus_depths(view, near_clip)
                if heat:
                    self.ground_height.use(2)
                    reduce["eye_position"].value = eye
                if heat or ao:
                    reduce["rays"].write(_uniform(rays))
                    reduce["near_clip"].value = near_clip
            else:
                reduce["focus_depth"].value = (0.0, 0.0)
            self.downsample.render(vertices=3)
        # Keep near-eye deposits out of both the mirror and the road's
        # speed blur. The pedal camera is mounted below the driver's eyes.
        lens = getattr(view, "visor", None)
        if lens and lens.visible and not view.pedal_camera:
            target.use()
            self.ctx.enable_only(self.gl.BLEND)
            self._visor_films().cockpit(view, brightness)
            self.ctx.disable(self.gl.BLEND)
        submitted = perf_counter()
        # This includes waiting for the GPU. Avoid an additional whole-window copy.
        target.read_into(raw, components=4)
        return {
            "scene": (submitted - start) * 1000,
            "transfer": (perf_counter() - submitted) * 1000,
        }

    def _visor_films(self):
        if self.films is None:
            from .visor_film import Films

            self.films = Films(self)
        return self.films


def _worker(pipe, track, pixels, grid_size, quality):
    """The driver and all GL resources live here. No access to a live race or save."""
    renderer = None
    try:
        renderer = _GPU(track, pixels, grid_size, quality)
        # Send only the centres of occupied stands once, after placement.
        pipe.send((
            renderer.device, renderer.ctx.info["GL_VERSION"], tuple(renderer.grandstands),
            renderer.samples, renderer.anisotropy,
        ))
        while (request := pipe.recv()) is not None:
            if request[0] == "photos":
                pipe.send(renderer.photos())
            elif request[0] == "photo":
                pipe.send(renderer.photo(request[1]))
            else:
                pipe.send(renderer.draw(*request))
    except (EOFError, BrokenPipeError):
        pass
    except Exception as exc:  # noqa: BLE001 - transmit GL and platform errors to the pit wall
        with suppress(OSError):
            pipe.send(str(exc) or type(exc).__name__)
    finally:
        if renderer is not None:
            renderer.close()
        pipe.close()


class CircuitRenderer:
    """Synchronise a single shared colour buffer with an isolated graphics process.

    A WGL driver can terminate the calling process inside context creation, before
    Python can raise an exception. Only the renderer should ever be lost.
    """

    def __init__(self, track, grid_size=6, *, quality=None):
        from .draw import H, W
        from .helicopter import Flight

        ctx = mp.get_context("spawn")
        self.quality = quality or graphics.selected
        self.terrain = Terrain(track) if track is not None else None
        self.flight = Flight()
        self.mirror = None
        self.trails = None
        self.marbles = None
        self.pixels = ctx.RawArray("B", W * H * 4)
        self.frames = {}
        self.timings = {}
        self.pipe = self.process = None
        # Even a solo cockpit loads the full circuit before the worker replies.
        # A full Adelaide grid also builds all liveries on its first frame.
        full_grid = grid_size == 26 and track is not None and track.adelaide
        self.first_timeout = 60 if full_grid else 8
        self.loaded_units = set()
        for attempt in range(2):
            self.pipe, child = ctx.Pipe()
            self.process = ctx.Process(
                target=_worker,
                args=(child, track, self.pixels, grid_size, self.quality),
                name="Circuit graphics",
                daemon=True,
            )
            try:
                try:
                    self.process.start()
                finally:
                    child.close()
                self.device, self.version, self.grandstands, self.samples, self.anisotropy = (
                    self._receive(180 if track is not None else 60)
                )
                return
            except (EOFError, BrokenPipeError, ConnectionResetError) as exc:
                self.close()
                if attempt:
                    raise RuntimeError("Graphics driver stopped during startup") from exc
            except Exception:
                self.close()
                raise

    def _receive(self, seconds):
        if not self.pipe.poll(seconds):
            raise TimeoutError("Graphics driver timed out")
        reply = self.pipe.recv()
        if isinstance(reply, str):
            raise RuntimeError(reply)  # noqa: TRY004 - strings carry worker error messages
        return reply

    def draw(self, surface, cam, poses, focus, mode, wide, paint, conditions=None):
        size = surface.get_size()
        trails = getattr(cam, "trails", None)
        patches = trails.patches(self.trails is not trails) if trails else ()
        self.trails = trails
        car = next(p for p in poses if p.number == focus + 7)
        layer = trails.marbles if trails else None
        marbles = layer.snapshot(self.marbles is not layer) if layer else None
        self.marbles = layer
        fragments = trails.flight.snapshot(car.elapsed) if trails and trails.flight else ()
        lock_smoke = trails.lockups.snapshot(car.elapsed) if trails and trails.lockups else ()
        aircraft = self.flight.frame(car, self.terrain, getattr(cam, "flight_time", None))
        if getattr(cam, "grid_time", None) is not None:
            from .grid_walk import GridWalk

            view = GridWalk(poses, size, self.terrain, cam.grid_time, cam.start_delay)
            # The parked cars have a frozen pose. Keep the audience on the
            # same pre-start timeline as the aircraft through the cut to lights.
            view.prestart = getattr(cam, "flight_time", None)
            cam.tv_mic = view.mic
        elif getattr(cam, "media", None) is not None:
            from .media_view import MediaCamera

            view = MediaCamera(size, cam.media.feed, (*cam.incident_path, self.terrain))
            cam.tv_mic = view.mic
        elif getattr(cam, "wall_number", None) is not None:
            from .wall_view import TeamCamera

            view = TeamCamera(
                size, cam.signals, (*cam.incident_path, self.terrain),
                cam.wall_number, cam.wall_since, cam.wall_timing,
            )
            cam.tv_mic = view.mic
        elif getattr(cam, "control_feed", False) is True:
            from .incident_camera import ControlCamera

            view = ControlCamera(size, cam.signals.neutral, (*cam.incident_path, self.terrain))
            cam.tv_mic = view.mic
        elif getattr(cam, "incident", None) is not None and conditions:
            from .incident_camera import IncidentCamera

            pose = next(p for p in poses if p.number == cam.incident + 7)
            view = IncidentCamera(pose, size, conditions, (*cam.incident_path, self.terrain))
            cam.tv_mic = view.mic
        elif mode == 3:
            from .cockpit import Cockpit

            if self.mirror is None:
                self.mirror = pg.Surface((768, 160))
            rear = Cockpit(cam, poses, focus, self.mirror.get_size(), self.terrain, rear=True)
            rear.aircraft = aircraft
            rear.signals = getattr(cam, "signals", None)
            rear.patches = patches
            patches = ()
            rear.fragments = fragments
            rear.lock_smoke = lock_smoke
            rear.marbles = marbles
            if marbles:
                # Both passes use the same worker and road texture.
                marbles = marbles._replace(clear=False, patches=())
            if trails:
                rear.emissions = trails.emissions
            field = tuple(p for p in poses if p.number != focus + 7)
            self._submit(self.mirror, rear, field, paint, conditions)
            view = Cockpit(cam, poses, focus, size, self.terrain)
        elif mode == 1 and getattr(cam, "driver_closeup", False):
            from .trackside import DriverCloseup

            view = DriverCloseup(poses[0], size)
        elif mode == 4:
            from .trackside import Trackside

            view = Trackside(cam, poses, focus, size, self.terrain)
        elif mode == 5:
            from .helicopter import HelicopterView

            view = HelicopterView(cam, poses, focus, size, self.terrain, aircraft)
        else:
            view = Projection(cam, poses, focus, mode, wide, size, self.terrain)
        # Keep the aircraft out of its own shot and the orthographic maps.
        if view.mode in (1, 3, 4):
            view.aircraft = aircraft
        view.patches = patches
        view.marbles = marbles
        view.fragments = fragments
        view.lock_smoke = lock_smoke
        view.signals = getattr(cam, "signals", None)
        if trails:
            view.emissions = trails.emissions
        self._submit(surface, view, poses, paint, conditions)
        return view

    def photos(self):
        """Metadata only, in chronological order. The film stays on the GPU worker."""
        self.pipe.send(("photos",))
        return self._receive(8)

    def photo(self, index):
        self.pipe.send(("photo", index))
        size = self._receive(8)
        pixels = np.frombuffer(self.pixels, dtype="u1", count=size[0] * size[1] * 4)
        return pg.image.frombuffer(pixels, size, "RGBX").copy()

    def inspect(self, surface, view, paint):
        self._submit(surface, view, None, paint, None)

    def pit(self, surface, gp, focus, paint):
        from .pit3d import PitView
        from .storm import Conditions

        view = PitView(gp, focus, paint, surface.get_size())
        self._submit(surface, view, None, paint, Conditions.sample(gp, focus))

    def _submit(self, surface, view, poses, paint, conditions):
        size = surface.get_size()
        if size not in self.frames:
            raw = np.frombuffer(self.pixels, dtype="u1", count=size[0] * size[1] * 4)
            self.frames[size] = pg.image.frombuffer(raw, size, "RGBX")
        self.pipe.send((view, poses, paint, conditions))
        # A unit's first live cut builds the room, uniforms and vehicle on
        # the graphics worker. Give that cold load the same allowance as
        # starting the grid, keeping the normal watchdog for later frames.
        link = getattr(view, "emergency", None)
        cold = link is not None and link.unit not in self.loaded_units
        self.timings = self._receive(self.first_timeout if cold or not self.timings else 8)
        if cold:
            self.loaded_units.add(link.unit)
        start = perf_counter()
        surface.blit(self.frames[size], (0, 0))
        self.timings["transfer"] += (perf_counter() - start) * 1000

    def close(self):
        if self.pipe is not None:
            with suppress(OSError):
                self.pipe.send(None)
            self.pipe.close()
            self.pipe = None
        if self.process is not None:
            if self.process.pid is not None:
                self.process.join(timeout=1)
                if self.process.is_alive():
                    self.process.terminate()
                    self.process.join(timeout=1)
            # A busy driver may still be releasing a terminated worker.
            # Preserve the original error so callers can switch to software.
            with suppress(ValueError):
                self.process.close()
            self.process = None
        self.frames.clear()
