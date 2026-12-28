"""Underbody section and matched-speed test on the historic drawing board."""

from functools import lru_cache

import pygame as pg

from .draw import DARK, DIM, GOLD, INK, LINE, RED, TEAL, WHITE, rule, text, toggle
from .ground_effect import BAN, DEBUT, RIDES
from .identity import current

MINT = (134, 232, 190)
STEEL = (157, 190, 183)
NOTES = {
    1977: (
        "THE WING CAR",
        "The Lotus 78 puts inverted wings inside its sidepods.",
        "A flexible edge keeps outside air from spilling into the tunnel.",
    ),
    1978: (
        "SLIDING SKIRTS",
        "Sliding panels follow the road as the car rolls.",
        "A tighter seal pulls the tyres harder into the track.",
    ),
    1979: (
        "THE GRID FOLLOWS",
        "Both rival teams now build tunnel cars.",
        "Run a plain floor to see how much corner speed you give away.",
    ),
    1980: (
        "FULL SUCTION",
        "Deep tunnels reward a steady car through long bends.",
        "Try the low setting at speed. A closing throat can stall the flow.",
    ),
    1981: (
        "THE 60 mm CHECK",
        "Sliding skirts are out. The car must clear 60 mm at rest.",
        "The suspension settles as speed rises. Watch the running gap.",
    ),
    1982: (
        "THE LAST WING CARS",
        "Fixed skirts make ride height critical over bumps.",
        "Try different heights on 07 and 08. Compare their practice laps.",
    ),
}


def _controls(entry):
    yield "venturi", (746, 223, 231, 43), "V  VENTURI"
    yield "plain", (986, 223, 235, 43), "B  PLAIN FLOOR"
    if entry.tunnels:
        for i in range(2):
            for j, label in enumerate(RIDES):
                yield (
                    f"ride-{i}-{j}",
                    (794 + 145 * j, 327 + 55 * i, 137, 43),
                    label.upper(),
                )


def buttons(desk):
    if not desk.locked and DEBUT <= desk.grid.year < BAN:
        yield from _controls(desk.ground)
    if desk.ground.tunnels:
        if desk.speed > 60:
            yield "slower", (1028, 449, 36, 36), "<"
        if desk.speed < 300:
            yield "faster", (1185, 449, 36, 36), ">"
    yield "inspect", (746, 600, 475, 47), "J    INSPECT IN 3D"


@lru_cache(maxsize=4)
def _section(skirt):
    """Longitudinal cutaway, nose at left. Exaggerate the throat for clarity."""
    tunnel = skirt != "None"
    plate = pg.Surface((1240, 320), pg.SRCALPHA)

    def path(colour, points, width=3):
        pg.draw.lines(plate, colour, False, points, width)

    def profile(x):
        if not tunnel:
            return 156
        if x < 580:
            return 204 - 116 * min(1, (580 - x) / 420) ** 2
        return 204 - 136 * min(1, (x - 580) / 496) ** 1.7

    # The upper skin, ribs and lower surface share the same set of stations.
    top = [(150, 85), (173, 55), (215, 42), (960, 42), (1078, 61)]
    curve = [(x, profile(x)) for x in range(1078, 149, -2)]
    pg.draw.polygon(plate, (31, 76, 75), top + curve)
    for x in range(233, 1032, 73):
        path((56, 106, 101), [(x, 45), (x, profile(x) - 3)], 2)
        pg.draw.circle(plate, STEEL, (x, 61), 4)
    path(STEEL, top, 4)
    path(WHITE, curve, 6)
    # Outboard seal shown in projection on the cut.
    if tunnel:
        base = 252 if skirt == "Fixed" else 266
        seal = pg.Surface((610, base - 160), pg.SRCALPHA)
        seal.fill((*GOLD, 32))
        plate.blit(seal, (287, 160))
        path(GOLD, [(287, 160), (287, base), (897, base), (897, 160)])
        if skirt == "Sliding":
            for x in (319, 590, 865):
                pg.draw.rect(plate, DARK, (x - 12, 107, 24, 73), border_radius=8)
                path(GOLD, [(x, 118), (x, 169)], 5)
                pg.draw.circle(plate, GOLD, (x, 155), 7)
        elif skirt == "Flexible":
            for x in range(296, 890, 12):
                path(GOLD, [(x, base - 22), (x + 8, base)], 2)
    for n in range(1, 5):

        def flow(x, n=n):
            return 278 - (278 - profile(x)) * n / 5

        path(
            MINT if n in (2, 3) else (85, 162, 146),
            [(x, flow(x)) for x in range(17, 1219, 3)],
            3,
        )
        for x in (103, 572, 1170):
            y = flow(x)
            pg.draw.polygon(
                plate, MINT, [(x + 13, y), (x - 10, y - 7), (x - 10, y + 7)]
            )
    path(WHITE, [(4, 279), (1234, 279)], 4)
    for x in range(18, 1231, 26):
        path(STEEL, [(x, 284), (x - 15, 300)], 2)
    return pg.transform.smoothscale(plate, (620, 160))


def _test(desk, i):
    from .technology import standard

    floor = desk.ground.floors[i]
    tune = desk.suspension[i] if desk.suspension else None
    if tune:
        wing = desk.career.aero.wings[i] if desk.career else standard(3)
        return tune.floor_reading(floor, desk.speed / 3.6, wing)
    return floor.sample(desk.speed / 3.6)


def _board(dst, desk):
    floors = desk.ground.floors
    pg.draw.rect(dst, DARK, (52, 170, 661, 350))
    for x in range(69, 713, 20):
        rule(dst, x, 171, x, 519, (32, 57, 59))
    for y in range(188, 519, 20):
        rule(dst, 53, y, 712, y, (32, 57, 59))
    text(dst, "SIDEPOD   /   SECTION A–A", 75, 198, 15, "code", GOLD, spacing=1)
    seal = floors[0].skirt.upper() + " SKIRTS" if floors[0].active else "NO SKIRTS"
    text(dst, seal, 689, 198, 16, "code", MINT, "right", spacing=1)
    dst.blit(_section(floors[0].skirt), (72, 222))
    for x, label in ((78, "INLET"), (363, "THROAT"), (687, "DIFFUSER")):
        if floors[0].active:
            align = "left" if x == 78 else "right" if x == 687 else "center"
            text(dst, label, x, 392, 14, "code", STEEL, align, spacing=2)
    if not floors[0].active:
        text(dst, "UNRESTRICTED FLOW", 382, 392, 14, "code", STEEL, "center", spacing=2)
    rule(dst, 75, 413, 690, 413, DIM)
    cols = (
        (88, "CAR"),
        (215, "STATIC"),
        (343, "GAP"),
        (440, "SEAL"),
        (562, "LOAD"),
        (679, "DRAG"),
    )
    for x, label in cols:
        text(
            dst,
            label,
            x,
            434,
            14,
            "code",
            GOLD,
            "center" if x == 88 else "right",
            spacing=1,
        )
    for i, floor in enumerate(floors[:2]):
        r = _test(desk, i)
        tune = desk.suspension[i] if desk.suspension else None
        values = (
            f"0{7 + i}",
            f"{tune.front.height}/{tune.rear.height} mm" if tune else f"{floor.height_mm} mm",
            f"{r.gap_mm:.1f} mm",
            f"{r.seal:.0%}",
            f"{r.load:.0f} N",
            f"{r.drag:.0f} N",
        )
        for j, ((x, _), value) in enumerate(zip(cols, values)):
            colour = MINT if j == 4 else WHITE
            if r.bottomed and j in (2, 3, 4):
                colour = GOLD
            if not floor.active and j in (1, 2, 3):
                value = "–"
            text(
                dst,
                value,
                x,
                464 + 30 * i,
                17,
                "code",
                colour,
                "center" if j == 0 else "right",
            )


def draw(dst, desk):
    _board(dst, desk)
    year, entry = desk.grid.year, desk.ground
    text(dst, "GROUND EFFECT", 746, 192, 31, "title", INK)
    engine = desk.grid.engines[0]
    unit = f"{engine.litres:.1f} L {engine.code}" + (
        " TURBO" if engine.turbo else " N/A"
    )
    text(dst, unit, 1220, 192, 16, "code", TEAL, "right", spacing=1)
    if year in NOTES:
        heading, line, detail = NOTES[year]
        if desk.locked:
            for cmd, rect, label in _controls(entry):
                chosen = "venturi" if entry.tunnels else "plain"
                selected = cmd in (
                    chosen,
                    f"ride-0-{entry.ride[0]}",
                    f"ride-1-{entry.ride[1]}",
                )
                toggle(
                    dst, pg.Rect(rect), label, False, selected, inactive=not selected
                )
    else:
        if year >= BAN:
            heading, line, detail = (
                "FLAT BOTTOMS",
                "The 1983 rules require a flat floor between the wheels.",
                "Skirted sidepod tunnels are gone. The wings still work.",
            )
        else:
            heading, line, detail = (
                "BEFORE THE WING CAR",
                "The first GP1 sidepod tunnels arrive in 1977.",
                "Until then, look to the wings for extra cornering grip.",
            )
        pg.draw.rect(dst, INK, (746, 223, 475, 43))
        label = "FLAT BOTTOM REQUIRED" if year >= BAN else "CONVENTIONAL FLOOR"
        text(dst, label, 983, 245, 17, "code", WHITE, "center", spacing=2)
    if entry.tunnels:
        heights = "PRESETS   /   CUSTOM F/R IN mm" if desk.suspension else "RIDE HEIGHT AT REST"
        text(dst, heights, 746, 300, 16, "code", DIM, spacing=1)
        text(dst, "7 / 8  CYCLE", 1220, 300, 15, "code", TEAL, "right")
        for i in range(2):
            text(dst, f"0{7 + i}", 746, 348 + i * 55, 26, "title", INK)
        text(dst, "TEST SPEED", 746, 467, 16, "code", DIM, spacing=1)
        text(dst, f"{desk.speed} km/h", 1124, 467, 18, "code", INK, "center")
        if any(_test(desk, i).bottomed for i in range(2)):
            text(dst, "BOTTOMING", 1009, 467, 15, "code", RED, "right")
    else:
        text(dst, "NO TUNNEL LOAD", 746, 318, 36, "title", INK)
        text(
            dst,
            "Ride height controls apply to the Venturi floor.",
            747,
            365,
            20,
            "body",
            DIM,
        )
        text(dst, "Wing settings remain independent.", 747, 398, 20, "body", DIM)
    for j, car in enumerate((2, 4)):
        y = 528 + j * 42
        rule(dst, 746, y - 21, 1221, y - 21, LINE)
        text(
            dst,
            current().teams[j + 1].upper(),
            747,
            y,
            16,
            "code",
            current().colours[j + 1],
            max_w=248,
        )
        spec = (
            "VENTURI"
            if entry.floors[car].active
            else "FLAT"
            if year >= BAN
            else "PLAIN"
        )
        text(dst, spec, 1220, y, 16, "code", INK, "right", spacing=1)
    text(dst, f"{year}    /    {heading}", 52, 559, 33, "title", RED, max_w=652)
    text(dst, line, 53, 605, 21, "strong", INK, max_w=653)
    text(dst, detail, 53, 637, 20, "body", DIM, max_w=653)
