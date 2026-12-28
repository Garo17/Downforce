"""Illustrative street paint left in place for the Adelaide Grand Prix.

All stations follow the original lap. A positive offset is driver's right.
Draw the same plan on the software map and in the higher resolution road atlas.
Widths are metres, zero denotes a filled stencil. Tones are on the paving
strip's scale, where 128 is bare asphalt.
"""

# The western approaches in the city model, east along the slightly rotated
# street grid. Northing at x=0, start, end behind the wall, carriageway radius.
CROSS_STREETS = (
    (689, -110, 285, 7),  # Wakefield
    (642, 151, 287, 3),  # Nil
    (530, -110, 122, 5),  # Flinders
    (452, -19, 120, 3),  # Tucker
    (375, -110, 116, 6),  # Pirie
    (225, -110, 63, 6),  # Grenfell
    (66, -110, 25, 5),  # Rundle
)

# Block limits leave the intersecting streets open. The two narrower blocks
# have parking bays instead of a second moving lane in each direction.
_BLOCKS = (
    (375, 632),  # Wakefield Road
    (705, 789),  # East Terrace beyond Nil Street
    (825, 937),  # Flinders Street
    (976, 1025),
    (1035, 1095),  # Pirie / Bartels
    (1121, 1193),
    (1221, 1255),  # Grenfell
    (1286, 1320),
    (1368, 1419),  # Rundle
    (1462, 1742),
    (1868, 2119),  # Dequetteville Terrace
    (2145, 2332),
    (2358, 2682),
    (2756, 2840),
)


def _arrow(draw, tip, y, turn, direction):
    """Broad painted heads with a swept stem. Mirror the whole stencil for oncoming traffic."""

    def fill(*points):
        draw(230, *((tip + direction * x, y + direction * v) for x, v in points), width=0)

    if not turn:
        fill(
            (-5, -0.16),
            (-1.55, -0.16),
            (-2.06, -0.72),
            (-1.65, -0.72),
            (0, 0),
            (-1.65, 0.72),
            (-2.06, 0.72),
            (-1.55, 0.16),
            (-5, 0.16),
        )
    else:
        shape = (
            (-5, -0.16),
            (-2.16, -0.16),
            (-1.58, -0.09),
            (-1.04, 0.15),
            (-0.61, 0.54),
            (-0.28, 0.31),
            (-0.65, 1.16),
            (-1.99, 0.68),
            (-1.19, 0.63),
            (-1.50, 0.34),
            (-1.95, 0.16),
            (-5, 0.16),
        )
        fill(*((x, v * turn) for x, v in shape))


def _approach(draw, half, stop, turn, *, direction=1, loops=False):
    """Left-hand traffic. Approach markings end at the kerb returns."""
    w = half[stop]
    d = direction

    def line(tone, *points, width=0.125):
        draw(tone, *((stop + d * x, d * y) for x, y in points), width=width)

    # The intersection controller's detector saw cuts sit under the paint.
    if loops:
        for lane in (-0.75, -0.25):
            y = lane * w
            line(
                73,
                (-1.25, y - 0.78),
                (-1.25, y + 0.78),
                (-1.5, y + 1.03),
                (-4.6, y + 1.03),
                (-4.85, y + 0.78),
                (-4.85, y - 0.78),
                (-4.6, y - 1.03),
                (-1.5, y - 1.03),
                (-1.25, y - 0.78),
                width=0.055,
            )
            line(89, (-4.85, y), (-5.32, y - 0.55), (-5.32, -w + 0.3), width=0.055)
    line(211, (-16, -w / 2), (0, -w / 2))
    line(235, (0, -w + 0.28), (0, -0.15), width=0.39)
    for lane, side in ((-0.75, -1), (-0.25, 1)):
        _arrow(draw, stop - 8 * d, lane * w, turn if turn == side else 0, d)

    # Short white blocks define the two sides of the pedestrian crossing.
    for x in (1.65, 5.45):
        for i in range(-5, 6):
            y = (w - 0.65) * i / 5
            line(209, (x, y - 0.26), (x, y + 0.26), width=0.27)


def _median(draw, start, end, spread):
    """Separate the carriageways, tapering each end of the painted refuge."""
    for side in (-1, 1):
        y = side * spread
        draw(211, (start, side * 0.15), (start + 10, y), (end - 10, y), (end, side * 0.15))
    for i in range(start + 5, end - 3, 3):
        scale = min(1, (i - start - 1) / 10, (end - i - 1) / 10)
        width = spread * scale
        draw(202, (i - width, -width), (i + width, width), width=0.32)


def street_paint(draw, half):
    """Keep road furniture at the same world locations for a relocated grid."""
    islands = {
        375: (506, 569, 0.79),
        1462: (1509, 1575, 0.68),
        1868: (2027, 2080, 0.89),
        2358: (2384, 2475, 0.84),
    }
    for a, b in _BLOCKS:
        parking = a in (705, 825)
        if parking:
            # A broken centre line through the quieter residential blocks.
            for i in range(a, b - 40, 9):
                draw(198, (i, 0), (i + 3, 0))
            draw(205, (b - 35, 0), (b, 0))
        if a in islands:
            start, end, spread = islands[a]
            _median(draw, start, end, spread)
        else:
            start = end = b
        for side in (-1, 1):
            if parking:
                # Tee marks for kerbside parking along the shop and house fronts.
                for i in range(a + 12, b - 39, 7):
                    bay = side * (half[i] - 2.12)
                    draw(190, (i - 0.8, bay), (i + 0.8, bay))
                    draw(190, (i, bay), (i, side * (half[i] - 0.38)))
                draw(198, (b - 35, side * 3.74), (b - 23, side * half[b] * 0.50))
                continue
            y = side * 0.15
            draw(206, (a, y), (start, y))
            if end < b:
                draw(206, (end, y), (b, y))
            for i in range(a + 4, b - 5, 12):
                # Wider centre islands narrow both adjacent lanes.
                offset = 0.36 if start < i < end else 0
                draw(
                    198,
                    (i, side * (half[i] / 2 + offset)),
                    (i + 3, side * (half[i + 3] / 2 + offset)),
                )

    # Side streets pass underneath the temporary fencing. Keep the crossing
    # guides and stop lines on the approaches, clear of the junction itself.
    for stop, turn in (
        (632, 1),
        (789, -1),
        (937, 1),
        (1095, 0),
        (1255, -1),
        (1419, 1),
        (2119, 0),
        (2332, 0),
        (2682, 1),
    ):
        _approach(draw, half, stop, turn, loops=stop in (632, 937, 1095, 1419, 2682))
    for stop in (1121, 2145, 2358):
        _approach(draw, half, stop, 0, direction=-1)
