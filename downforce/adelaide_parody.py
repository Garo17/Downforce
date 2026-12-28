"""Original parody artwork and sign placements for Adelaide 1995."""

import math
from dataclasses import dataclass, replace
from pathlib import Path

import pygame as pg

from .adelaide_ads import SIZE, panel
from .goldstone import STEEL


@dataclass(frozen=True)
class Ad:
    heading: str
    line: str
    paper: str
    ink: str
    accent: str
    style: str = "block"
    image: str | None = None
    bridge_width: float = 15.6
    bridge_height: float = 1.39


SOUTH_AUSTRALIA = Ad(
    "SOUTH AUSTRALIA",
    "",
    "103B88",
    "FFFFFF",
    "FFCE19",
    image="south-australia.png",
    bridge_width=21.6,
    bridge_height=1.92,
)
SOUTH_AUSTRALIA_TOMMY = replace(SOUTH_AUSTRALIA, image="south-australia-tommy.png")
TYRE_SPONSOR = Ad(
    "SHITYEAR",
    "",
    "00039A",
    "FFE400",
    "FFE400",
    image="shityear.png",
    bridge_width=17.9,
    bridge_height=2.03,
)

# Metres from the original grid. Bridge faces look upstream (+1) or downstream (-1).
# fmt: off
BRIDGES = {
    (731, 1): Ad("KEEP SOUTH AUSTRALIA BEAUTIFUL.", "TAKE A VICTORIAN HOME.", "153D71", "FFF8E0", "FFCE26", image="take-a-victorian-home.png", bridge_width=23.5),
    (731, -1): SOUTH_AUSTRALIA,
    (1158, 1): Ad("MELBOURNE CAN GET FUCKED.", "", "006C33", "FFFFFF", "FFCF2B", image="melbourne-exit.png", bridge_width=18.5, bridge_height=1.8),
    (1360, 1): Ad("THE STAG HOTEL", "OUR RUNOFF AREA IS A PUB.", "134632", "FFF4D1", "F6AC26", image="stag-hotel.png", bridge_width=20.9, bridge_height=1.8),
    (2218, 1): TYRE_SPONSOR,
    (2218, -1): Ad("Adelaide Mirrors", "SEE? THEY WORK.\nNOW FUCKING USE THEM.", "040933", "FFFFFF", "FFDF00", "mirror", "adelaide-mirrors.png", bridge_width=8.2),
    (2800, -1): Ad("YOU'RE NOT SUPPOSED TO BE READING THIS.", "", "103B88", "FAF6E9", "FAF6E9", bridge_width=21.2, bridge_height=1.5),
    (3202, 1): Ad("ADELAIDE 1995.", "LAST DRINKS.", "132F64", "FFFAEA", "FFBE1E", image="last-drinks.png", bridge_width=21.7),
}

# Side relative to racing direction, width in metres and artwork. Leave space for
# braking markers on the outside, especially approaching Britannia.
ROADSIDE = {
    79: (-1, 8, Ad("WELCOME TO ADELAIDE.", "ENJOY IT WHILE IT LASTS.", "103B88", "FFFCDA", "FFCC25", image="welcome.png")),
    145: (-1, 10, Ad("AUTOLOGIC", "TAKING THE DRIVER OUT OF THE EQUATION.", "030196", "FFFFFF", "00E4FF", image="autologic.png")),
    200: (1, 8, Ad("TRACK LIMITS", "ENFORCED BY CONCRETE.", "F5CF29", "161A24", "161A24", image="track-limits.png")),
    284: (-1, 7, Ad("Nepotism International", "TALENT RUNS IN THE FAMILY", "341D4D", "FFF9DB", "F6BF58", "trust")),
    349: (1, 10, Ad("SONITEC", "THE SOUND OF GRAND PRIX RACING.\nBUY A SPARE.", "FFFFFF", "080808", "ED151D", image="sonitec.png")),
    402: (1, 8, Ad("Adelaide City Council", "THANKS YOU FOR\nYOUR NOISE COMPLAINTS", "144637", "FFF8DB", "FFD052", "trust")),
    490: (1, 8, Ad("28.8K DIAL-UP INTERNET", "FASTER THAN THE STEWARDS.", "172864", "FFFFFF", "46F4EF", "modem")),
    529: (-1, 10, Ad("TURFMASTER", "THE SOUND OF TOMORROW, TODAY", "ADE2FF", "004831", "D61721", image="turfmaster.png")),
    594: (1, 7, Ad("Slipstream", "THE ART OF COMING SECOND.", "341044", "FFFFFF", "FA61AB", "speed", "slipstream-second.png")),
    655: (-1, 7, Ad("East End Towing", "WE'LL TAKE IT FROM HERE.", "FFB815", "17192C", "C32119", "speed", "east-end-towing.png")),
    823: (1, 5, Ad("FOR SALE", "QUIET STREET FROM MONDAY.", "FFF7DE", "153566", "CE292A", "sale")),
    882: (-1, 9, Ad("Stobie Poles", "UNDEFEATED", "0D0D0A", "FFF1CB", "FFDC00", image="stobie-poles.png")),
    957: (-1, 7, Ad("Hindley Street Escorts", "COMPANIONS FOR THE\nENTIRE RACE WEEKEND.", "291029", "FFF8EC", "FF65B3", "speed", "hindley-street-escorts.png")),
    1004: (-1, 9, Ad("East End Medical Centre", "MONDAY'S SICK CERTIFICATES\nNOW AVAILABLE.", "003D1B", "FFF7DF", "FFFF00", image="east-end-medical-centre.png")),
    1085: (1, 7, Ad("Tax Haven", "BASED IN MONACO. OBVIOUSLY.", "193C65", "FFFAEC", "7CE3DD", "trust")),
    1197: (-1, 8, Ad("Victorian Tourism", "THANKS FOR GETTING IT STARTED.", "144A98", "FFFBED", "64DFD4", "speed", "victorian-tourism.png")),
    1281: (1, 10, Ad("CURVA", "EYES ON THE ROAD.", "FFD800", "100F02", "D61D1A", image="curva.png")),
    1438: (-1, 8, Ad("GP Draught", "WHEN WE SAID DRY,\nWE MEANT THE WEATHER.", "FFCA31", "173356", "982220", "brew")),
    1496: (-1, 10, Ad("Monarch Lights", "THE FUTURE IS MILD.", "002F1B", "FFF7E6", "F8C33B", image="monarch-lights.png")),
    1551: (1, 7, Ad("Burns & Hedges", "Unfiltered", "E5B449", "251C18", "842421", "trust")),
    1654: (1, 8, Ad("Coughmans", "PROUDLY FUNDING\nYOUR LOST CHILDHOOD", "162F65", "FFF9D9", "F4B74D", "trust")),
    1739: (-1, 10, Ad("SOTTO", "LESS DRAG. MORE LIFT.", "F8EEDC", "0D0906", "B40B14", image="sotto.png")),
    1803: (-1, 9, Ad("Adelaide Bitter", "THEY TOOK THE PISS OUT.\nWE PUT IT BACK IN.", "821B23", "FFF2CE", "FFCE62", "brew")),
    1887: (1, 10, Ad("Gulf Labour Hire", "WE LOOK AFTER EVERYTHING\nINCLUDING YOUR PASSPORT", "003B5B", "FFFFFF", "FFDA00", image="gulf-labour-hire.png")),
    1947: (1, 10, Ad("Fossil", "MILLIONS OF YEARS IN THE MAKING.\nGONE IN 90 MINUTES.", "143B8F", "FFFFFF", "FF9521", "fuel", "fossil.png")),
    2034: (-1, 8, Ad("Crude", "ETHICALLY SOURCED\nFROM SOMEWHERE.", "FFE051", "172335", "D92218", "fuel", "crude.png")),
    2146: (1, 9, Ad("Extinction Petroleum", "BE PART OF THE PROBLEM", "164834", "FFFFFF", "CFEC32", "fuel", "extinction-petroleum.png")),
    2205: (-1, 10, Ad("Rubber Johnny", "", "00424D", "FFF2D2", "FFCF00", image="rubber-johnny.png")),
    2206: (1, 10, Ad("Slick Willies", "TYRES", "DC0500", "FFFFFF", "16100D", image="slick-willies.png")),
    2289: (-1, 13, Ad("WE PLANTED A TREE.", "", "F8F5DC", "134330", "458E2B", "tree")),
    2380: (1, 8, Ad("NET ZERO FUCKS", "BY 2030.", "134330", "F8F5DC", "BDE84A", "tree", "net-zero.png")),
    2451: (-1, 8, Ad("ZERO EMISSIONS", "WHEN PARKED.", "F8F5DC", "134330", "458E2B", "tree", "zero-emissions.png")),
    2556: (1, 9, Ad("SPEED KILLS,", "MAKE IT PAINLESS", "AA1826", "FFFFFF", "FFDC4B", image="speed-kills.png")),
    2631: (1, 10, Ad("Norwood Funeral Directors", "OUR DEEPEST SYMPATHIES", "300015", "FFF4DD", "F7CB50", image="norwood-funeral-directors.png")),
    2719: (-1, 8, Ad("Red Death", "AT LEAST WE CAME WITH A WARNING.", "B50F1F", "FFF7E9", "FFCF8D", "trust", "red-death.png")),
    2865: (1, 7, Ad("Slipstream", "GET RIGHT UP BEHIND THEM.", "341044", "FFFFFF", "FA61AB", "speed", "slipstream-behind.png")),
    2964: (1, 7, Ad("Hostile Takeover", "YOUR BUSINESS IS OUR BUSINESS.", "20232C", "FFFFFF", "FF675D", "trust", "hostile-takeover.png")),
    3032: (-1, 10, Ad("CASH", "ACCEPTED IN THE REAL WORLD.", "000C3B", "FFFFFF", "1C59A1", image="cash.png")),
    3094: (1, 7, Ad("Insider Trading", "WE ALREADY KNOW WHO WON.", "1E3B51", "FFF2D3", "FBBF58", "trust")),
    3250: (1, 10, Ad("RIVIERA", "MINIMUM COVERAGE.\nMAXIMUM EXPOSURE.", "008DB5", "FFFFFF", "FFDE00", image="riviera.png")),
    3290: (-1, 8, Ad("DRIVE TO SURVIVE?", "THAT'S CALLED QUALIFYING.", "171923", "FFFFFF", "FF3628")),
    3380: (1, 9, Ad("Yeah Nah Insurance", "WE'VE SEEN THE REPLAY.", "0014AA", "FFFFFF", "FCE500", image="yeah-nah-insurance.png")),
    3454: (-1, 8, Ad("Old Money", "INHERIT PRECISION.", "171F27", "FAD681", "D9AE57", "watch")),
    3534: (-1, 10, Ad("TORO", "BEST WORN WITH NOTHING ELSE.", "050505", "FFFFFF", "DCBC6E", image="toro.png")),
    3610: (-1, 8, Ad("CREATIVE ACCOUNTING", "THERE'S ALWAYS ROOM\nIN THE CATERING BUDGET.", "142F59", "FFFCF0", "F7C356", "trust")),
    3708: (-1, 9, Ad("Daddy's Money Trust Company", "THE FASTEST ROUTE\nTO FORMULA ONE.", "213E2D", "FFF7DB", "FFD676", "trust")),
}
# fmt: on

# The footbridge itself sits above the oval mirrors until it is far away.
# Repeat one line in each mirror on the walls from 2,216 to 2,232 m.
_MIRRORS = BRIDGES[2218, -1]
_LEFT, _RIGHT = _MIRRORS.line.splitlines()
MIRROR_WALLS = {
    -1: Ad(_LEFT, "", _MIRRORS.paper, _MIRRORS.ink, _MIRRORS.ink, "left_glass"),
    1: Ad(_RIGHT, "", _MIRRORS.paper, _MIRRORS.accent, _MIRRORS.accent, "right_glass"),
}
WALL_CENTRE, WALL_LENGTH = 2224, 16
# The title sponsor shares a single print across the circuit, with a reversed
# colourway for the white chequered backdrop on the presentation balcony.
PMS = Ad("PMS", "", "103B88", "FFFFFF", "FF2372", image="pms.png")
PMS_PODIUM = Ad("PMS", "", "FFFCED", "103B88", "FF2372", image="pms-podium.png")
ADELAIDE = Ad("ADELAIDE", "", "103B88", "FFFFFF", "FFCC17", image="adelaide.png")
ART = (
    *BRIDGES.values(),
    *(ad for _, _, ad in ROADSIDE.values()),
    *MIRROR_WALLS.values(),
    ADELAIDE,
    SOUTH_AUSTRALIA_TOMMY,
)
ART_DIR = Path(__file__).parent / "data" / "adelaide_ads"


def wall_ad(start, end, side, ad, count):
    """Fit complete legacy wordmarks to the rebuilt circuit's painted runs."""
    station = (start + end) / 2
    if any(a < station < b for a, b in ((690, 935), (1510, 1730), (2420, 2670))):
        ad = TYRE_SPONSOR
        widths = (5, 4, 6, 2)
    elif 985 < station < 1160 or 2750 < station < 2850:
        ad = SOUTH_AUSTRALIA_TOMMY if side < 0 else SOUTH_AUSTRALIA
        widths = (6, 5, 4, 2)
    else:
        return (ADELAIDE if ad.style == "city" else ad), count
    return ad, next(width for width in widths if (end - start) % (2 * width) == 0)


def _letter(dst, words, rect, colour, family="block"):
    """Fit the actual ink to the sign, including descenders and punctuation."""
    faces = {
        "block": "impact,anton,dejavusanscondensed,liberationsans",
        "serif": "georgia,liberationserif,dejavuserif",
        "speed": "arial,liberationsans,dejavusans",
        "modem": "consolas,liberationmono,dejavusansmono",
    }
    font = pg.font.SysFont(faces[family], 128, bold=family != "block", italic=family == "speed")
    label = font.render(words, True, colour)
    ink = label.subsurface(label.get_bounding_rect())
    dst.blit(pg.transform.smoothscale(ink, rect[2:]), rect[:2])


def _emblem(dst, ad, paper, ink, accent):
    draw = pg.draw
    x, y = 114, 128
    if ad.style == "tree":
        for dx, dy in ((0, -47), (-43, -7), (43, -7)):
            draw.circle(dst, accent, (x + dx, y + dy), 49)
        draw.polygon(dst, ink, [(x - 12, y + 88), (x, y - 44), (x + 12, y + 88)])
        for side in (-1, 1):
            draw.line(dst, ink, (x, y + 30), (x + side * 48, y - 6), 10)
    elif ad.style == "fuel":
        draw.circle(dst, accent, (x, y + 22), 68)
        draw.polygon(dst, accent, [(x - 59, y - 12), (x, y - 98), (x + 59, y - 12)])
        draw.arc(dst, paper, (x - 47, y - 24, 94, 94), 3.25, 4.7, 10)
    elif ad.style in ("speed", "block"):
        for i in range(3):
            u = 15 + 49 * i
            draw.polygon(dst, accent, [(u, 211), (u + 32, 211), (u + 87, 45), (u + 55, 45)])
    elif ad.style == "modem":
        for i in range(5):
            draw.rect(dst, accent, (28 + i * 37, 180 - i * 35, 25, 30 + i * 35))
    elif ad.style == "brew":
        draw.polygon(dst, accent, [(25, 45), (203, 45), (188, 166), (114, 222), (40, 166)])
        draw.polygon(dst, paper, [(36, 55), (192, 55), (178, 161), (114, 209), (50, 161)])
        draw.polygon(dst, accent, [(114, 14), (147, 61), (81, 61)])
        _letter(dst, ad.heading[0] + ad.heading.split()[1][0], (58, 84, 112, 68), ink, "serif")
    else:
        draw.circle(dst, accent, (x, y), 90, 7)
        draw.circle(dst, accent, (x, y), 76, 3)
        if ad.style == "watch":
            for i in range(12):
                a = i * math.pi / 6
                draw.circle(dst, ink, (x + 62 * math.cos(a), y + 62 * math.sin(a)), 4)
            draw.lines(dst, ink, False, [(x - 38, y - 23), (x, y), (x + 44, y - 30)], 8)
        else:
            initials = "".join(part[0] for part in ad.heading.split() if part != "&")[:2]
            _letter(dst, initials, (63, 93, 102, 70), ink, "serif")


def _mirror_wall(ad, paper, ink):
    """Print backwards with perspective correction for a driver 7 m past the wall."""
    w, h = SIZE
    lettering = pg.Surface(SIZE)
    lettering.fill(paper)
    _letter(lettering, ad.heading, (32, 38, w - 64, h - 76), ink)
    wall = pg.Surface(SIZE)
    wall.fill(paper)
    # Foreshortening varies along the wall. Stretch the far end so the text
    # reads straight across the glass, about the driver's eye height.
    near, far = 7, 7 + WALL_LENGTH
    right = ad.style == "right_glass"
    for x in range(w):
        t = (x if right else w - 1 - x) / (w - 1)
        scale = (near + WALL_LENGTH * t) / far
        u = round((w - 1) * t / scale)
        if right:
            u = w - 1 - u
        height = round(h * scale)
        column = pg.transform.smoothscale(lettering.subsurface((u, 0, 1, h)), (1, height))
        wall.blit(column, (x, round(0.68 * (h - height))))
    return wall


def artwork(ad):
    if ad.image:
        print_image = pg.image.load(ART_DIR / ad.image)
        # Only the mirror advert is printed backwards. The cockpit reflects it once.
        return pg.transform.flip(print_image, True, False) if ad.style == "mirror" else print_image
    paper, ink, accent = (pg.Color("#" + s) for s in (ad.paper, ad.ink, ad.accent))
    if ad in MIRROR_WALLS.values():
        return _mirror_wall(ad, paper, ink)
    dst = pg.Surface(SIZE, depth=32)
    dst.fill(paper)
    if ad in BRIDGES.values():
        # Long shallow fascia. Leave a little space at either abutment.
        if ad.line:
            split = int(960 * len(ad.heading) / (len(ad.heading) + len(ad.line)))
            _letter(dst, ad.heading, (24, 50, split, 156), ink)
            _letter(dst, ad.line, (40 + split, 50, 960 - split, 156), accent)
        else:
            _letter(dst, ad.heading, (72, 46, 880, 164), ink)
    elif ad.style == "sale":
        pg.draw.rect(dst, accent, (0, 0, 1024, 147))
        _letter(dst, ad.heading, (102, 14, 820, 118), paper)
        _letter(dst, ad.line, (27, 165, 970, 70), ink)
    else:
        _emblem(dst, ad, paper, ink, accent)
        family = {
            "trust": "serif",
            "watch": "serif",
            "brew": "serif",
            "speed": "speed",
            "modem": "modem",
        }.get(ad.style, "block")
        if not ad.line:
            _letter(dst, ad.heading, (227, 61, 767, 134), ink)
        elif "\n" in ad.line:
            width = min(767, 100 * len(ad.heading))
            _letter(dst, ad.heading, (227, 14, width, 88), ink, family)
            pg.draw.rect(dst, accent, (227, 114, 767, 5))
            for row, line in enumerate(ad.line.splitlines()):
                width = min(767, 39 * len(line))
                _letter(dst, line, (227, 130 + row * 60, width, 53), ink)
        else:
            _letter(dst, ad.heading, (227, 22, 767, 112), ink, family)
            pg.draw.rect(dst, accent, (227, 150, 767, 5))
            _letter(dst, ad.line, (227, 171, min(767, 55 * len(ad.line)), 65), ink)
    return dst



# Boards along the fences at intersections and on the outside of bends.
_FENCE = {200, 655, 823, 957, 1438, 1803, 2719, 2865, 2964, 3094, 3454}
# Angle the wide illustrated panels towards approaching cars above the catch wire.
_ANGLED = {145, 349, 529, 1281, 1496, 1739, 1887, 2205, 2206, 2631, 3032, 3250, 3534}


def billboards(site, wall):
    for i, (side, width, ad) in ROADSIDE.items():
        # Setback is measured at the near end of each panel. Only the tree
        # keeps the original full-size, driver-facing mount on Brabham Straight.
        if i == 2289:
            yaw, setback, base = 0.71, 1.05, 5.55
        elif i in _FENCE:
            yaw, setback, base = 0.12, 1.05, 3.85
        elif i in _ANGLED:
            # Turfmaster sits just upstream of Wakefield's 100 m plate.
            yaw, setback, base = 0.54, 2.7 if i == 529 else 1.05, 5.4
        elif i in (882, 1004):
            # Bring the East Terrace prints forward so the top catch wire
            # passes below the slogans from the driver's eye height.
            yaw, setback, base = 0.38, 1.05, 5.4
        else:
            yaw, setback, base = 0.38, 3.5, 5.4
        # Leave a sightline from the back rows to the far edge of the road.
        if i in (79, 3610, 3708):  # Fourteen-row pit straight gallery
            base = 6.3
        elif i in (2719, 3454):  # Roundabout and hairpin
            base = 5.45
        distance = wall(i, side) + setback + width * 0.5 * math.sin(yaw)
        board = site(i, side * distance, yaw)
        first = len(board.mesh.faces)
        height = width * 0.285
        for x in (-width * 0.34, width * 0.34):
            board.box(x, -0.21, 0, 0.18, 0.21, base + height - 0.2, STEEL)
        board.box(0, 0, base, width, 0.18, height, 0x38414A)
        panel(board, ad, width - 0.12, base + 0.06, base + height - 0.06, 0.11)
        board.mesh.foundation(first, board.ox, board.oy)
