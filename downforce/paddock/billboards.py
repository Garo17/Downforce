"""Original GP1 circuit advertising. The same printed plates serve both renderers."""

from dataclasses import dataclass
from functools import cache
from math import hypot

import pygame as pg

from ..goldstone import _Mesh, _Site
from ..track import BARRIER, ROAD, RUNOFF
from .rubber import RUBBER_JOHNNY, SHITYEAR, SLICK_WILLIES

SIZE = 1024, 256
WIDTH = 8.8
HEIGHT = 2.2
BASE = 1.05


@dataclass(frozen=True)
class Print:
    name: str
    paper: str
    ink: str
    rule: str
    copy: str = ""
    product: str = ""
    serif: bool = False
    italic: bool = False


PRINTS = {
    SHITYEAR: Print("SHITYEAR", "#182441", "#F8E994", "#C44E2C", italic=True),
    SLICK_WILLIES: Print("Slick Willies", "#AB2A35", "#F9F0DA", "#EFE2AD", serif=True, italic=True),
    RUBBER_JOHNNY: Print("Rubber Johnny", "#194A57", "#FFF3C9", "#EDD35E", serif=True),
    "sonitec": Print("SONITEC", "#0B2037", "#F1F5F6", "#00D2CA",
                     "The sound of Grand Prix racing. Buy a spare.", italic=True),
    "autologic": Print("AUTOLOGIC", "#EFF2F6", "#253362", "#BC2D44",
                       "Taking the driver out of the equation."),
    "monarch": Print("Monarch Lights", "#173B2F", "#F7E5A9", "#C19944", "The future is mild.", serif=True),
    "turfmaster": Print("TURFMASTER", "#D4E455", "#102F26", "#143A29", "The sound of tomorrow, today",
                        italic=True),
    "cash": Print("CASH", "#ECE4C4", "#245241", "#377461", "Accepted in the real world.", serif=True),
    "curva": Print("CURVA", "#195A72", "#FBF3DD", "#EF8141", "Eyes on the road.", "Italian Swimwear",
                   serif=True, italic=True),
    "sotto": Print("SOTTO", "#6E1A34", "#FAE7DA", "#DFA38C", "Less drag. More lift.", "Italian Lingerie",
                   serif=True),
    "riviera": Print("RIVIERA", "#FFE3A5", "#B34C28", "#DF822C", "Minimum coverage. Maximum exposure.",
                     "Sun Oil", italic=True),
    "toro": Print("TORO", "#201E23", "#F5E0BE", "#A5363B", "Best worn with nothing else.", "Pour Homme",
                  serif=True),
}


def _title(dst, message, colour, rect, *, serif=False, italic=False):
    family = "georgia,liberationserif,dejavuserif" if serif else "arial,liberationsans,dejavusans"
    font = pg.font.SysFont(family, 160, bold=True, italic=italic)
    ink = font.render(message, True, colour)
    glyphs = ink.subsurface(ink.get_bounding_rect())
    w, h = glyphs.get_size()
    ratio = min(rect.width / w, rect.height / h)
    image = pg.transform.smoothscale(glyphs, (round(w * ratio), round(h * ratio)))
    dst.blit(image, image.get_rect(center=rect.center))


def _johnny(dst):
    """The winking tyre on the dealer's enamel sign, drawn as spot-colour art."""
    edge, shadow, face, tread = "#101B24", "#273239", "#404751", "#64686C"
    gold, light = "#F3CB3D", "#FFF29D"
    pg.draw.ellipse(dst, edge, (52, 53, 218, 186))
    pg.draw.ellipse(dst, shadow, (58, 60, 202, 173))
    for bend in (0, 28, 56, 84):
        pg.draw.arc(dst, tread, (64, 73 + bend, 147, 51), 2.5, 4.1, 5)
    pg.draw.ellipse(dst, edge, (104, 55, 163, 177))
    pg.draw.ellipse(dst, face, (111, 62, 149, 162))
    pg.draw.ellipse(dst, edge, (138, 103, 94, 99), 4)
    pg.draw.ellipse(dst, "#FBEDD3", (149, 112, 25, 34))
    pg.draw.ellipse(dst, edge, (159, 119, 15, 24))
    pg.draw.circle(dst, "#FBEDD3", (164, 125), 4)
    pg.draw.lines(dst, edge, False, ((195, 129), (209, 123), (220, 130)), 6)
    pg.draw.arc(dst, "#FBEDD3", (162, 144, 49, 35), 3.5, 5.95, 5)
    pg.draw.polygon(dst, edge, ((87, 88), (110, 39), (174, 16), (222, 21), (246, 78), (277, 89),
                                (272, 105), (240, 107), (173, 91), (106, 107), (72, 102)))
    pg.draw.polygon(dst, gold, ((101, 81), (116, 44), (175, 22), (219, 27), (240, 81), (271, 93),
                                (267, 100), (238, 101), (175, 85), (105, 101), (80, 97)))
    pg.draw.lines(dst, "#B4791C", False, ((104, 87), (171, 68), (220, 73), (244, 84)), 5)
    pg.draw.line(dst, light, (124, 48), (176, 30), 5)


@cache
def artwork(key):
    if not pg.font.get_init():
        pg.font.init()
    design = PRINTS[key]
    dst = pg.Surface(SIZE, pg.SRCALPHA)
    dst.fill(design.paper)
    pg.draw.rect(dst, design.rule, (9, 9, SIZE[0] - 18, SIZE[1] - 18), 5)
    if key == RUBBER_JOHNNY:
        _johnny(dst)
        title = pg.Rect(296, 49, 692, 153)
    elif design.copy:
        title = pg.Rect(31, 25, 962, 102 if design.product else 121)
        if design.product:
            _title(dst, design.product, design.ink, pg.Rect(34, 133, 956, 32), serif=design.serif)
        pg.draw.line(dst, design.rule, (51, 174), (973, 174), 3)
        _title(dst, design.copy, design.ink, pg.Rect(34, 188, 956, 44), serif=design.serif)
    else:
        title = pg.Rect(52, 42, 920, 172)
    _title(dst, design.name, design.ink, title, serif=design.serif, italic=design.italic)
    return dst


@dataclass(frozen=True)
class Board:
    key: str
    x: float
    y: float
    front: tuple[float, float]

    @property
    def span(self):
        return self.front[1], -self.front[0]


def _site(track, key, i, side):
    route = track.route
    span = min(9, len(route) // 8)
    x, y = route[i]
    ax, ay = route[i - span]
    bx, by = route[(i + span) % len(route)]
    direction = hypot(bx - ax, by - ay)
    if direction < span:
        return None
    dx, dy = (bx - ax) / direction, (by - ay) / direction
    vx, vy = -dy * side, dx * side
    # The face catches a driver approaching on the straight and follows
    # the kerb closely enough to read from a corner-side camera.
    front = (-.44 * dx - .898 * vx, -.44 * dy - .898 * vy)
    px, py = front[1], -front[0]
    road_edge, barrier = 0, 0
    for step in range(1, 53):
        offset = step * .5
        point = x + offset * vx, y + offset * vy
        if not (0 <= point[0] < track.width and 0 <= point[1] < track.height):
            break
        surface = track.surface_at(*point)
        if surface == BARRIER:
            barrier = offset
            break
        if surface == ROAD:
            road_edge = offset
    # Keep every sign clear of the road. If the verge is protected by a
    # wall, the whole face and its uprights belong behind it.
    minimum = round(max(road_edge + 6, barrier + 3))
    for offset in range(minimum, minimum + 14, 2):
        lx, ly = x + offset * vx, y + offset * vy
        if all(track.surface_at(lx + a * px, ly + a * py) == RUNOFF for a in (-5, -2.5, 0, 2.5, 5)):
            return Board(key, lx, ly, front)
    return None


def placement(track, keys):
    """Seek clear shoulders around the lap, including standard open circuits."""
    route = track.route
    if len(route) < 20 or not keys:
        return ()
    keys = keys * 2 if len(keys) < 4 and track.length >= 240 else keys
    spacing = len(route) / len(keys)
    boards = []
    for i, key in enumerate(keys):
        station = min(29, round(spacing * .3)) + round(i * spacing)
        for shift in (0, .14, -.14, .28, -.28, .42, -.42):
            index = (station + round(spacing * shift)) % len(route)
            for side in ((1, -1) if i % 2 else (-1, 1)):
                board = _site(track, key, index, side)
                if board and all(hypot(board.x - other.x, board.y - other.y) > WIDTH + 2 for other in boards):
                    boards.append(board)
                    break
            else:
                continue
            break
    return tuple(boards)


def mesh(track, terrain, keys):
    total = _Mesh()
    for board in placement(track, keys):
        site = _Site(total, (board.x, board.y), board.front)
        start = len(total.faces)
        half, top = WIDTH * .5, BASE + HEIGHT
        for x in (-half + .48, half - .48):
            site.box(x, -.27, 0, .12, .14, top, 0x5D5D55)
        p = site.p
        site.box(0, -.42, BASE - .08, WIDTH + .14, .12, HEIGHT + .16, 0x726753)
        total.poster(p(-half, -.17, top), p(half, -.17, top), p(half, .11, BASE), p(-half, .11, BASE),
                     tuple(PRINTS).index(board.key))
        total.quad(p(half, -.50, top), p(-half, -.50, top),
                   p(-half, -.22, BASE), p(half, -.22, BASE), 0x6E715E)
        total.foundation(start, board.x, board.y)
    return total.vertices(terrain)


class Billboards:
    def __init__(self, gpu, track):
        self.gpu, self.track = gpu, track
        self.models = {}
        data = b"".join(pg.image.tobytes(artwork(key), "RGB") for key in PRINTS)
        sheets = gpu._keep(gpu.ctx.texture_array((*SIZE, len(PRINTS)), 3, data))
        sheets.repeat_x = sheets.repeat_y = False
        sheets.build_mipmaps()
        sheets.anisotropy = gpu.anisotropy
        self.sheets = sheets

    def draw(self, keys):
        if keys not in self.models:
            vertices = mesh(self.track, self.gpu.terrain, keys)
            self.models[keys] = self.gpu._mesh(vertices)[0] if len(vertices) else None
        panel = self.models[keys]
        if panel is not None:
            self.sheets.use(7)
            panel.render()


def overhead(dst, cam, boards):
    """The raked face seen from the software camera."""
    for board in boards:
        point = cam.screen((board.x, board.y))
        pixels = round(WIDTH * cam.ppm)
        if pixels < 12 or not dst.get_rect().inflate(pixels, pixels).collidepoint(point):
            continue
        pi = pg.Vector2(board.span).rotate_rad(cam.angle)
        sign = pg.transform.smoothscale(artwork(board.key), (pixels, max(3, pixels // 8)))
        sign = pg.transform.rotate(sign, -pi.as_polar()[1])
        dst.blit(sign, sign.get_rect(center=point))
