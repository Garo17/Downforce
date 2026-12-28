"""Build a painted, metre-aligned circuit once, then sample the visible section."""

import math
import random
from functools import cached_property

import numpy as np
import pygame as pg

from . import kerbs
from .trails import Trails

Vec = pg.Vector2
TURF = (108, 134, 73)
CREAM = (238, 225, 182)


def _edge(mask):
    sides = np.zeros_like(mask)
    sides[1:] |= mask[:-1]
    sides[:-1] |= mask[1:]
    sides[:, 1:] |= mask[:, :-1]
    sides[:, :-1] |= mask[:, 1:]
    return sides & ~mask


def _tree(rng, image, x, y, r):
    # Small, distinct canopies and offset shadows. All trees are decorative,
    # placed behind hard barriers or well back from the racing surface.
    pg.draw.circle(image, (69, 88, 53), (x + r * 0.48, y + r * 0.65), r * 1.03)
    t = rng.randrange(3)
    dark, mid, edge = [
        ((39, 65, 44), (58, 90, 47), (90, 120, 56)),
        ((36, 64, 46), (52, 86, 59), (76, 112, 70)),
        ((58, 75, 40), (86, 107, 48), (124, 137, 67)),
    ][t]
    pg.draw.circle(image, dark, (x, y), r * 0.82)
    for a in range(11):
        dx, dy = math.cos(a * 2.4) * r * 0.62, math.sin(a * 2.4) * r * 0.62
        rad = r * rng.uniform(0.30, 0.49)
        pg.draw.circle(image, dark, (x + dx, y + dy), rad)
        pg.draw.circle(image, mid, (x + dx - r * 0.07, y + dy - r * 0.10), rad * 0.85)
        if dx + dy < r * 0.3:
            pg.draw.circle(image, edge, (x + dx - r * 0.14, y + dy - r * 0.14), rad * 0.56)
    pg.draw.circle(image, mid, (x - r * 0.06, y - r * 0.08), r * 0.42)
    for j in range(13):
        pg.draw.circle(
            image,
            edge if j % 4 else dark,
            (x + r * rng.uniform(-0.68, 0.27), y + r * rng.uniform(-0.62, 0.27)),
            r * 0.095,
        )


def _paint_kerbs(image, track, ppm):
    for patch in kerbs.painted(track):
        pg.draw.polygon(
            image,
            patch.colour,
            [(x * ppm, y * ppm) for x, y in patch.corners()],
        )


def _grid_shapes(track, two_cars):
    """Yield the finish tiles and open starting boxes in world metres."""
    gate = track.gates[0]
    v = Vec(gate.forward)
    normal = v.rotate(90)
    center = Vec(gate.center)
    left = right = 0
    for side in (-1, 1):
        t = 0
        while t < 40 and track.surface_at(*(center + side * normal * t)) == 1:
            t += 0.2
        if side == -1:
            left = t
        else:
            right = t
    # Painted check pattern visible at the default driving zoom.
    n = max(2, round((left + right) / 0.66))
    width = (left + right) / n
    for i in range(n):
        p = center + normal * (i * width - left)
        for j in range(2):
            yield (
                (33, 38, 36) if (i + j) % 2 else (249, 243, 212),
                [
                    p + normal * k * width + v * (j - 1 + l) * 0.65
                    for k, l in [(0, 0), (1, 0), (1, 1), (0, 1)]
                ],
                True,
            )
    if two_cars:
        from .duel import grid

        for car in grid(track) if two_cars is True else two_cars:
            axis = Vec(math.cos(car.heading), math.sin(car.heading))
            side = axis.rotate(90)
            loc = Vec(car.x, car.y)
            points = [
                loc + side * k + axis * forward
                for k, forward in [(-1.12, 0.92), (-1.12, 2.48), (1.12, 2.48), (1.12, 0.92)]
            ]
            if all(track.surface_at(*p) == 1 for p in points):
                yield (223, 217, 193), points, False
    if isinstance(two_cars, (tuple, list)):
        return
    for i in range(2 if two_cars else 1, 10):
        sign = -1 if i % 2 else 1
        loc = center - v * (6.7 * i) + normal * min(3.6, 0.4 * min(left, right)) * sign
        corners = [
            loc + normal * k + v * l
            for k, l in [(-1.34, -1.5), (-1.34, 0.65), (1.34, 0.65), (1.34, -1.5)]
        ]
        if all(track.surface_at(*p) == 1 for p in corners):
            yield (196, 192, 167), corners, False


def _grid_paint(track, slots):
    """Short end tabs on the Adelaide grid. Launch marks still use the car footprint."""
    from .adelaide_driver import supports

    if not supports(track):
        yield from _grid_shapes(track, slots)
        return
    gate = track.gates[0]
    forward = Vec(gate.forward)
    right = forward.rotate(90)
    yield (242, 239, 221), [
        Vec(gate.center) + forward * ds + right * y
        for ds, y in ((-0.13, -6), (0.13, -6), (0.13, 7.2), (-0.13, 7.2))
    ], True
    if slots is False:
        # The last empty slot is numbered 26 in the pit-straight photograph.
        from .adelaide_grid import grid

        slots = grid(track)
    for colour, corners, filled in _grid_shapes(track, slots):
        if not filled:
            a, b, c, d = corners
            yield colour, [b.lerp(a, 0.15), b, c, c.lerp(d, 0.15)], False


def _grid(image, track, ppm, two_cars):
    for colour, points, filled in _grid_paint(track, two_cars):
        path = [p * ppm for p in points]
        if filled:
            pg.draw.polygon(image, colour, path)
        else:
            pg.draw.lines(image, colour, False, path, max(1, round(0.16 * ppm)))


def _stands(image, track, ppm, rng, grandstands):
    """Use an authored seating plan where available, otherwise try the straights."""
    if track.adelaide:
        from .adelaide_stand_map import paint_stands

        return paint_stands(image, track, ppm, grandstands)

    coat = [
        (155, 56, 38),
        (38, 62, 75),
        (232, 212, 163),
        (238, 236, 216),
        (177, 135, 65),
        (94, 109, 113),
        (60, 78, 51),
        (47, 49, 48),
    ]
    for gate in track.gates:
        t = Vec(gate.forward)
        n = t.rotate(90)
        start = Vec(gate.center)
        if not all(track.surface_at(*(start + t * ds)) == 1 for ds in (-22, 22)):
            continue
        for side in (-1, 1):
            # Additional corner stands are sparser than those near the grid.
            if gate != track.gates[0] and rng.random() > 0.29:
                continue
            along = t * side
            behind = n * side
            for d in range(3, 39):
                if track.surface_at(*(start + behind * d)) == 2:
                    break
            else:
                continue
            d += 4

            def at(x, y, start=start, along=along, behind=behind, d=d):
                return (start + along * x + behind * (y + d)) * ppm

            def quad(x, y, w, h, col):
                pg.draw.polygon(image, col, [at(x, y), at(x + w, y), at(x + w, y + h), at(x, y + h)])

            if any(
                track.surface_at(*(at(x, y) / ppm)) != 0
                for x in range(-24, 25, 2)
                for y in range(0, 11, 2)
            ):
                continue
            if grandstands is not None:
                grandstands.append(tuple(start + behind * (d + 5)))
            quad(-23, 1, 48, 10, (69, 83, 53))
            quad(-24, 0, 48, 10, (161, 151, 119))
            quad(-23.8, 0.1, 47.6, 8.8, (84, 77, 63))
            for i in range(8):
                quad(-23.7, i + 0.5, 47.4, 0.34, (162, 147, 116))
                for j in range(51):
                    if j % 13 == 0 or rng.random() < 0.19:
                        continue
                    x = -23.4 + j * 0.91 + rng.random() * 0.13
                    y = i + 0.65 + rng.random() * 0.2
                    pg.draw.circle(image, (48, 50, 41), at(x + 0.14, y + 0.16), ppm * 0.44)
                    pg.draw.circle(image, rng.choice(coat), at(x, y), ppm * 0.40)
                    pg.draw.circle(image, rng.choice(coat[2:]), at(x, y - 0.07), ppm * 0.23)
            # Canvas awnings and alternating sponsor panels.
            for i in range(4):
                col = (166, 55, 32) if i % 2 == 0 else (28, 72, 74)
                x = -23.8 + i * 12
                quad(x, 8, 11.55, 1.55, col)
                quad(x, -1.4, 11.55, 1.65, col)
                quad(x, -1.4, 0.32, 1.65, CREAM)
                for j in range(5):
                    quad(x + 1.2 + j * 0.65, 8, 0.25, 1.55, CREAM)
                size = max(10, int(ppm * 1.7))
                font = pg.font.Font(None, size)
                label = font.render("GP1" if i % 2 == 0 else "DOWNFORCE", True, CREAM)
                label = pg.transform.rotate(label, -math.degrees(math.atan2(along.y, along.x)))
                image.blit(label, label.get_rect(center=at(x + 5.7, -0.54)))


def landscape(track, two_cars=False, *, flat=False, grandstands=None, park_trees=()):
    from .raceway_map import layout

    plan = layout(track)
    if plan:
        from .raceway_scenery import ground

        if grandstands is not None and not flat:
            grandstands.append(plan.world(136, 900))
        image, ppm = ground(track, plan, flat)
        if not flat and track._kerbs is not None:
            _paint_kerbs(image, track, ppm)
        _grid(image, track, ppm, two_cars)
        return image, ppm

    rng = random.Random(1967)
    rand = np.random.default_rng(1967)
    cells = getattr(track, "ground_cells", track.cells) if flat else track.cells
    h, w = cells.shape
    surface = pg.Surface((w, h), depth=32)
    road = cells == 1
    barrier = np.zeros_like(road) if flat else cells == 2
    # Broad mown stripes and muted, sandy verges.
    if track.adelaide:
        from .adelaide_surrounds import base_image

        rgb = pg.surfarray.array3d(base_image(track, (w, h))).transpose(1, 0, 2)
    else:
        yy, xx = np.ogrid[:h, :w]
        turf = ((((yy + xx // 3) // 24) % 2) * 5).astype(np.uint8)
        rgb = np.empty((h, w, 3), np.uint8)
        for k, base in enumerate(TURF):
            rgb[:, :, k] = base + turf
        del turf
    pavement = None
    if track.wall_gap is not None:
        # Paved shoulders up to the concrete. Stop at the wall even on the
        # inside of a hairpin. The runoff keeps its normal reduced grip.
        pavement = road
        for _ in range(math.ceil((track.wall_gap + 0.5) * 2 * math.sqrt(2))):
            pavement = pavement | (_edge(pavement) & (cells != 2))
        rgb[pavement] = (135, 125, 132)
    apron = getattr(track, "apron", None)
    if apron is not None:
        rgb[apron] = (146, 139, 121)
        pavement = apron if pavement is None else pavement | apron
    if not flat:
        rgb[_edge(road)] = (165, 159, 99)
    rgb[road] = (99, 98, 91)
    edge = _edge(~road) & road
    if not flat:
        rgb[edge] = (225, 218, 185)
    shade = np.roll(barrier, (3, 2), axis=(0, 1)) & ~road
    rgb[shade] = (72, 85, 55)
    rgb[barrier] = (62, 59, 51)
    rgb[_edge(~barrier) & barrier] = (149, 145, 126)
    # Paint high contrast fencing on one-pixel barrier plans, too.
    bright = barrier & ~np.roll(barrier, 1, axis=0)
    rgb[bright] = (202, 198, 176)
    pg.surfarray.blit_array(surface, rgb.transpose(1, 0, 2))
    del rgb, edge, shade, bright
    mul = max(1, min(4, int(math.sqrt(13_000_000 / (h * w)))))
    if track.adelaide:
        mul = 2  # Four texels per metre for the city lane markings.
    image = pg.transform.smoothscale(surface, (w * mul, h * mul))
    ppm = 2 * mul
    # Irregular grass marks, fence posts, and woodland beyond the track.
    # Adelaide's base map already distinguishes turf from streets and water.
    for _ in range(0 if track.adelaide else min(25000, w * h // 30)):
        x, y = rng.randrange(w), rng.randrange(h)
        if cells[y, x] == 0 and (pavement is None or not pavement[y, x]):
            pg.draw.line(
                image,
                rng.choice([(126, 144, 83), (91, 119, 62), (152, 151, 87)]),
                (x * mul, y * mul),
                ((x + 1) * mul, y * mul + 1),
                1,
            )
        elif barrier[y, x]:
            pg.draw.circle(image, (58, 53, 46), (x * mul, y * mul), mul * 0.8)
    for _ in range(0 if flat or track.adelaide else min(1800, w * h // 650)):
        x, y = rng.randrange(w), rng.randrange(h)
        r = rng.randint(5, 14)
        d = r + 10
        if not np.any(track.cells[max(0, y - d) : y + d, max(0, x - d) : x + d]):
            _tree(rng, image, x * mul, y * mul, r * mul)
    # Paint after the base map so the grid and kerbs keep crisp edges.
    decks = getattr(track, "decks", ())
    if track.adelaide:
        from .adelaide import paint
        from .adelaide_ground import paint_ground

        paint_ground(image, ppm, track, park_trees)
        paint(image, track, ppm, classic=not flat)
    elif not flat:
        _paint_kerbs(image, track, ppm)
    if not flat:
        _stands(image, track, ppm, rng, grandstands)
        for deck in decks:
            depth = deck.bridge.half_deck
            left, right = (
                [Vec(deck.point(s, side * deck.half_width)) * ppm for s in (-depth, depth)]
                for side in (-1, 1)
            )
            pg.draw.polygon(image, (103, 102, 96), [*left, *reversed(right)])
            for a, b in (left, right):
                pg.draw.line(image, CREAM, a, b, max(1, round(0.4 * ppm)))
    if not (flat and track.adelaide):
        _grid(image, track, ppm, two_cars)
    # A light grain at the finest available resolution, in bounded working sets.
    px = pg.surfarray.pixels3d(image)
    for i in range(0, px.shape[0], 128):
        sub = px[i : i + 128]
        noise = rand.integers(-7, 8, size=(*sub.shape[:2], 1), dtype=np.int16)
        sub[:] = np.clip(sub + noise, 0, 255)
    del sub, px
    return image, ppm


def _grid_map(track, cars, stands):
    """Keep the fallback view and spectator positions without repainting the city."""
    from .grid_cache import GridCache

    cache = GridCache.for_track(track)
    slots = np.array([(car.x, car.y, car.heading) for car in cars])
    hit = cache.load("classic", 4)
    if hit is not None and np.array_equal(hit[0], slots):
        _, pixels, scale, seats = hit
        stands.extend(map(tuple, seats.tolist()))
        return pg.image.frombuffer(pixels, pixels.shape[1::-1], "RGBX"), int(scale.item())
    image, scale = landscape(track, cars, grandstands=stands)
    pixels = np.frombuffer(pg.image.tobytes(image, "RGBX"), "u1").reshape(
        image.get_height(), image.get_width(), 4
    )
    cache.save("classic", slots, pixels, scale, np.asarray(stands))
    return image, scale


def change_view(cam, cameras, current, *, helicopter=False):
    """V cycles race views. F3 cuts between the aircraft and its live feed."""
    cam.up = True
    cam.alongside = helicopter and (current != 5 or not cam.alongside)
    if helicopter:
        return 5
    cycle = tuple(cameras)
    return cycle[(cycle.index(current) + 1) % len(cycle)]


class Camera:
    """Project metre-space onto the same screen coordinates as the software car."""

    def __init__(self, track, size, two_cars=False):
        self.track = track
        self.grandstands = []
        if track.adelaide and isinstance(two_cars, (tuple, list)) and len(two_cars) == 26:
            self.world, self.scale = _grid_map(track, two_cars, self.grandstands)
        else:
            self.world, self.scale = landscape(track, two_cars, grandstands=self.grandstands)
        self.size = size
        self.up = True
        self.zoom = 16.0
        self.overview = False
        self.alongside = False
        self.map_cache = None
        self.levels = {self.scale: self.world}
        self._slots = two_cars
        self._board_keys = ()
        self._boards = ()
        self.angle = 0.0
        self.origin = Vec(0, 0)
        self.middle = Vec(*size) / 2
        self.ppm = self.zoom

    @cached_property
    def trails(self):
        # Camera-only projections don't need a track surface or a rubber atlas.
        if getattr(self.track, "route", None):
            return Trails.on_circuit(self.track, self._slots)
        return None

    def screen(self, point):
        return self.middle + (Vec(point) - self.origin).rotate_rad(self.angle) * self.ppm

    def frame(self, car, opening=0.0, field=None, wide=0.0):
        """Compute camera framing independently of the drawing backend."""
        self.angle = -math.pi / 2 - car.heading if self.up and not self.overview else 0.0
        w, h = self.size
        if self.overview:
            self.origin = Vec(self.track.width, self.track.height) / 2
            self.ppm = min((w - 80) / self.track.width, (h - 155) / self.track.height)
            self.middle = Vec(w / 2, h / 2 + 8)
        else:
            self.origin = Vec(car.x, car.y)
            zoom = min(self.zoom * (1 + 0.9 * opening), 44)
            self.ppm = max(3.0, zoom / (1 + min(0.90, max(0.0, car.speed - 10.0) * 0.018)))
            look = Vec(math.cos(car.heading), math.sin(car.heading)).rotate_rad(self.angle)
            self.middle = Vec(w / 2, h / 2) - look * min(130, 66 + abs(car.speed) * 1.7)
            if field and wide > 0:
                # Frame the entire grid at the flag, then ease into the selected car.
                positions = [(Vec(c.x, c.y) - self.origin).rotate_rad(self.angle) for c in field]
                low = Vec(min(p.x for p in positions), min(p.y for p in positions))
                high = Vec(max(p.x for p in positions), max(p.y for p in positions))
                dx, dy = high - low
                fit = min(self.ppm, (w - 60) / (dx + 6), (h - 165) / (dy + 6))
                self.ppm += (fit - self.ppm) * wide
                centre = Vec(w / 2, h / 2 + 22) - (low + high) * 0.5 * self.ppm
                self.middle = self.middle.lerp(centre, wide)

    def draw(self, target, car, opening=0.0, field=None, wide=0.0):
        self.frame(car, opening, field, wide)
        w, h = self.size
        if self.overview:
            if self.map_cache is None:
                self.map_cache = pg.transform.smoothscale_by(self.world, self.ppm / self.scale)
            target.fill((39, 58, 46))
            target.blit(self.map_cache, self.map_cache.get_rect(center=self.middle))
            return
        # Sample a crop. Rotation at a zoomed-in view otherwise transforms millions
        # of invisible pixels. Keep the source square centred on the screen centre.
        focus = self.origin + (Vec(w / 2, h / 2) - self.middle).rotate_rad(-self.angle) / self.ppm
        # Limit the source area at low zoom. Each level is built at most once.
        scale = self.scale
        while scale > max(1.5, self.ppm * 0.8) and scale % 2 == 0:
            half = scale // 2
            if half not in self.levels:
                self.levels[half] = pg.transform.smoothscale_by(self.levels[scale], 0.5)
            scale = half
        world = self.levels[scale]
        factor = self.ppm / scale
        cs, sn = abs(math.cos(self.angle)), abs(math.sin(self.angle))
        rw = math.ceil((w * cs + h * sn) / factor) + 4
        rh = math.ceil((h * cs + w * sn) / factor) + 4
        x, y = focus * scale
        window = pg.Rect(0, 0, rw, rh)
        window.center = (round(x), round(y))
        if world.get_rect().contains(window):
            piece = world.subsurface(window)
        else:
            piece = pg.Surface(window.size)
            piece.fill(TURF)
            piece.blit(world, (-window.x, -window.y))
        if abs(self.angle) % math.tau >= 1e-6:
            piece = pg.transform.rotate(piece, -math.degrees(self.angle))
        offset = Vec(window.centerx - x, window.centery - y).rotate_rad(self.angle) * factor
        # Crop away the rotated corners before resampling. Recenter with a
        # fractional source correction so the car stays locked to the road.
        box = pg.Rect(0, 0, math.ceil(w / factor) + 3, math.ceil(h / factor) + 3)
        box.center = piece.get_rect().center
        box = box.clip(piece.get_rect())
        dest = pg.transform.smoothscale_by(piece.subsurface(box), factor)
        target.blit(dest, dest.get_rect(center=Vec(w / 2, h / 2) + offset))
        if self.trails:
            self.trails.draw(target, self)
        ads = getattr(car, "tyre_billboards", ())
        if ads:
            from .paddock.billboards import overhead, placement

            if self._board_keys != ads:
                self._boards = placement(self.track, ads)
                self._board_keys = ads
            overhead(target, self, self._boards)
