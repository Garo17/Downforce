"""Printed signs on the November 1995 Adelaide course.

The photographs and the limits of the placement evidence are indexed in
circuits/Adelaide_1995.md. Paints are shared by every copy of a given sign.
"""

import math
from dataclasses import dataclass

import pygame as pg


@dataclass(frozen=True)
class Ad:
    heading: str
    paper: str
    style: str
    ink: str = "FFFFFF"


SIZE = 1024, 256
EDS = Ad("EDS", "164495", "sponsor")
EDS_PLATE = Ad("EDS", EDS.paper, "plate")
EDS_TILE = Ad("EDS", EDS.paper, "tile")
EDS_PODIUM = Ad("EDS 1995 AUSTRALIAN GRAND PRIX", EDS.paper, "title")
PARC_FERME = Ad("PARC FERME", "14161B", "garage", "F1CD47")
ADELAIDE = Ad("ADELAIDE", "142C69", "city")
WELCOME = Ad("CITY OF ADELAIDE", "223373", "welcome")
BRAKING_BOARDS = {
    metres: Ad(str(metres), "FBFAF0", "distance", "16181A") for metres in (150, 100, 50)
}

# Long faces are read from the approaching car, then in the reverse direction.
# The city name is visible from both sides of the signal bridge in period views.
BRIDGES = {
    32: (ADELAIDE, ADELAIDE),
    731: (EDS, EDS),
    1158: (ADELAIDE, EDS),
    1360: (EDS, ADELAIDE),
    2218: (ADELAIDE, EDS),
    2800: (EDS, ADELAIDE),
    3202: (ADELAIDE, EDS),
}

# Start and end stations, driver's left and right. Each mark spans an integer
# number of two-metre wall sections. Gaps are unpainted precast concrete.
WALL_RUNS = (
    (0, 28, EDS, None),
    (28, 184, EDS, EDS),
    (184, 220, None, EDS),
    (220, 256, EDS, None),
    (256, 300, EDS, EDS),
    (328, 376, ADELAIDE, None),
    (388, 476, None, ADELAIDE),
    (560, 640, EDS, None),
    (736, 784, None, EDS),
    (856, 920, ADELAIDE, None),
    (1080, 1160, None, ADELAIDE),
    (1360, 1424, EDS, None),
    (1464, 1560, None, ADELAIDE),
    (1648, 1728, EDS, None),
    (1932, 2028, None, EDS),
    (2168, 2264, ADELAIDE, ADELAIDE),
    (2376, 2448, EDS, None),
    (2560, 2664, None, ADELAIDE),
    (2752, 2824, EDS, None),
    (2872, 2944, None, EDS),
    (2984, 3048, ADELAIDE, None),
    (3184, 3272, None, ADELAIDE),
    (3376, 3424, ADELAIDE, None),
    (3480, 3512, ADELAIDE, None),
    (3536, 3568, None, EDS),
    (3568, 3580, EDS, EDS),
    (3580, 3780, EDS, None),
)

ART = (
    EDS,
    ADELAIDE,
    EDS_PODIUM,
    EDS_TILE,
    EDS_PLATE,
    PARC_FERME,
    WELCOME,
    *BRAKING_BOARDS.values(),
)


def wall_prints(side, *, parody=False):
    """Texture and U interval on each block, in the reader's left-to-right order."""
    strips = {}
    for start, end, left, right in WALL_RUNS:
        ad = left if side < 0 else right
        if ad is None:
            continue
        count = 4 if ad == ADELAIDE else 2
        if parody:
            from .adelaide_parody import wall_ad

            ad, count = wall_ad(start, end, side, ad, count)
        layer = ad_layer(ad)
        for i in range(start, end, 2):
            k = (i - start) // 2 % count
            if side > 0:
                k = count - 1 - k
            strips[i] = layer, k / count, (k + 1) / count
    return strips


def _letter(dst, ad, rect, *, serif=False, italic=False):
    family = (
        "timesnewroman,liberationserif,dejavuserif" if serif else "arial,liberationsans,dejavusans"
    )
    font = pg.font.SysFont(family, 214, bold=True, italic=italic)
    label = font.render(ad.heading, True, "#" + ad.ink)
    ink = label.subsurface(label.get_bounding_rect())
    dst.blit(pg.transform.smoothscale(ink, rect[2:]), rect[:2])


def _city(dst, paper):
    """Broad geometric capitals and the stacked red S / gold A on the blue fascia."""
    white = "#FCFCF5"

    def a(x, y, w, h, colour):
        points = (
            (0, 1),
            (0.31, 0),
            (0.69, 0),
            (1, 1),
            (0.64, 1),
            (0.60, 0.85),
            (0.40, 0.85),
            (0.36, 1),
        )
        pg.draw.polygon(dst, colour, [(x + u * w, y + v * h) for u, v in points])
        pg.draw.polygon(
            dst,
            paper,
            [
                (x + 0.43 * w, y + 0.61 * h),
                (x + 0.50 * w, y + 0.32 * h),
                (x + 0.57 * w, y + 0.61 * h),
            ],
        )

    # The wordmark is set very tightly. Draw at the sheet aspect ratio and
    # compensate for the 8:1 finished width when cutting the bowls and strokes.
    x = 22
    for c in "ADELAIDE":
        if c == "A":
            a(x, 38, 130, 180, white)
            x += 134
        elif c == "D":
            pg.draw.ellipse(dst, white, (x, 38, 116, 180))
            pg.draw.rect(dst, white, (x, 38, 58, 180))
            pg.draw.ellipse(dst, paper, (x + 23, 92, 51, 72))
            pg.draw.rect(dst, white, (x, 38, 43, 180))
            x += 125
        else:
            pg.draw.rect(dst, white, (x, 38, 42, 180))
            if c != "I":
                pg.draw.rect(dst, white, (x, 166, 89, 52))
            if c == "E":
                pg.draw.rect(dst, white, (x, 38, 89, 48))
                pg.draw.rect(dst, white, (x, 108, 82, 40))
            x += 54 if c == "I" else 98

    a(918, 120, 96, 126, "#FCB629")
    pg.draw.polygon(
        dst,
        "#D52336",
        [(915, 12), (963, 12), (943, 48), (960, 81), (936, 134), (890, 134), (909, 94), (893, 60)],
    )


def _welcome(dst, ad, *, parody=False):
    """City entrance to the public enclosure, from the 1995 pre-race photograph."""
    gold = "#FFCE4A"
    for sign in (-1, 1):
        pg.draw.polygon(
            dst,
            gold,
            [
                (512 + sign * x, y)
                for x, y in (
                    (210, 21),
                    (285, 21),
                    (261, 47),
                    (293, 63),
                    (226, 63),
                    (226, 48),
                )
            ],
        )
    pg.draw.rect(dst, gold, (272, 3, 480, 46))
    _letter(dst, Ad(ad.heading, ad.paper, "title", ad.paper), (304, 11, 416, 29), serif=True)
    _letter(dst, Ad("W E L C O M E S   Y O U   T O", ad.paper, "title"), (360, 62, 304, 19))
    title = Ad("PMS 1995 AUSTRALIAN GRAND PRIX", EDS.paper, "title") if parody else EDS_PODIUM
    _letter(dst, title, (68, 98, 792, 43), serif=True)
    pg.draw.rect(dst, "white", (881, 89, 70, 61), 4)
    if parody:
        from .adelaide_parody import PMS
        from .adelaide_parody import artwork as parody_artwork

        dst.blit(pg.transform.smoothscale(parody_artwork(PMS), (62, 32)), (885, 103))
    else:
        _letter(dst, EDS_TILE, (889, 108, 54, 22), serif=True, italic=True)
    _letter(
        dst, Ad("P R O U D L Y   S U P P O R T E D   B Y", ad.paper, "title"), (368, 162, 288, 14)
    )
    # Two chequered end panels flank the city name.
    _letter(dst, ADELAIDE, (405, 196, 214, 37))
    for x in (122, 806):
        pg.draw.rect(dst, gold, (x - 5, 177, 106, 62), 3)
        for j in range(3):
            for i in range(6):
                if (i + j) % 2:
                    pg.draw.rect(dst, gold, (x + 16 * i, 182 + j * 17, 16, 17))


def artwork(ad, *, parody=False):
    """Original paint masks. The grid cache also packs the live pit-board cards."""
    dst = pg.Surface(SIZE, depth=32)
    paper = pg.Color("#" + ad.paper)
    dst.fill(paper)
    if ad.style == "city":
        _city(dst, paper)
    elif ad.style == "welcome":
        _welcome(dst, ad, parody=parody)
    elif ad.style == "sponsor":
        _letter(dst, ad, (255, 32, 514, 192), serif=True, italic=True)
    elif ad.style == "tile":
        _letter(dst, ad, (76, 85, 872, 86), serif=True, italic=True)
    elif ad.style == "plate":
        _letter(dst, ad, (64, 46, 896, 164), serif=True, italic=True)
    elif ad.style == "title":
        _letter(dst, ad, (14, 60, 996, 136), serif=True)
    elif ad.style == "garage":
        _letter(dst, ad, (32, 52, 960, 152))
    elif ad.style == "distance":
        w = 768 if len(ad.heading) == 3 else 544
        _letter(dst, ad, ((SIZE[0] - w) // 2, 25, w, 206))
    else:
        raise ValueError(ad.style)
    return dst


def _event_artwork(ad, parody):
    if parody:
        from .adelaide_parody import PMS, PMS_PODIUM
        from .adelaide_parody import artwork as parody_artwork

        if ad in (EDS, EDS_PLATE):
            return parody_artwork(PMS)
        if ad == EDS_TILE:
            return parody_artwork(PMS_PODIUM)
        if ad == EDS_PODIUM:
            ad = Ad("PMS 1995 AUSTRALIAN GRAND PRIX", ad.paper, ad.style)
    return artwork(ad, parody=parody)


def ad_layer(ad):
    if ad in ART:
        return ART.index(ad)
    from .adelaide_parody import ART as PARODY_ART
    from .pit_board_mesh import CARD_LAYERS

    return len(ART) + CARD_LAYERS + PARODY_ART.index(ad)


def print_boards(ctx, anisotropy=8, *, cache=None, parody=False):
    """One mipmapped array, with no colour bleed across ads in distant views."""
    from .pit_board_mesh import card_sheets

    if not pg.font.get_init():
        pg.font.init()

    def images():
        yield from (_event_artwork(ad, parody) for ad in ART)
        yield from card_sheets()
        if parody:
            from .adelaide_parody import ART as PARODY_ART
            from .adelaide_parody import artwork as parody_artwork

            yield from map(parody_artwork, PARODY_ART)

    if cache:
        import numpy as np

        from .grid_cache import rgb

        data = cache.array("boards", lambda: np.stack([rgb(image) for image in images()]))
        sheets = ctx.texture_array((*SIZE, len(data)), 3, data)
    else:
        from .pit_board_mesh import CARD_LAYERS

        count = len(ART) + CARD_LAYERS
        if parody:
            from .adelaide_parody import ART as PARODY_ART

            count += len(PARODY_ART)
        sheets = ctx.texture_array((*SIZE, count), 3)
        for layer, sheet in enumerate(images()):
            sheets.write(pg.image.tobytes(sheet, "RGB"), (0, 0, layer, *SIZE, 1))
    sheets.repeat_x = sheets.repeat_y = False
    sheets.build_mipmaps()
    sheets.anisotropy = min(anisotropy, ctx.max_anisotropy)
    return sheets


def panel(site, ad, width, bottom, top, depth, *, centre=0):
    x = math.copysign(width / 2, depth)
    p = site.p
    site.mesh.poster(
        p(centre - x, depth, top),
        p(centre + x, depth, top),
        p(centre + x, depth, bottom),
        p(centre - x, depth, bottom),
        ad_layer(ad),
    )
