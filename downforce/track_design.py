"""Build and validate a closed racing circuit from a small JSON specification."""

import argparse
import json
import math
import sys
from collections import defaultdict
from dataclasses import dataclass
from html import escape
from pathlib import Path

EPSILON = 1e-7
EDGE_TOLERANCE_M = 0.01
MAX_SAMPLE_STEP_M = 4
WALL_THICKNESS_M = 1.5


class InvalidTrack(ValueError):
    pass


@dataclass(frozen=True)
class Point:
    x: float
    y: float

    def __add__(self, other):
        return Point(self.x + other.x, self.y + other.y)

    def __sub__(self, other):
        return Point(self.x - other.x, self.y - other.y)

    def __mul__(self, scale):
        return Point(self.x * scale, self.y * scale)

    def cross(self, other):
        return self.x * other.y - self.y * other.x

    def dot(self, other):
        return self.x * other.x + self.y * other.y

    def left(self):
        return Point(-self.y, self.x)

    def length(self):
        return math.hypot(self.x, self.y)


@dataclass(frozen=True)
class Piece:
    start: Point
    end: Point
    heading: float
    length: float
    station: float
    turn: float = 0
    leg: int | None = None

    @property
    def radius(self):
        return self.length / abs(self.turn)

    def at(self, distance, offset=0):
        heading = self.heading + self.turn * distance / self.length
        normal = Point(-math.sin(heading), math.cos(heading))
        if distance <= EPSILON:
            point = self.start
        elif distance >= self.length - EPSILON:
            point = self.end
        elif self.turn:
            signed_radius = self.length / self.turn
            initial_normal = Point(-math.sin(self.heading), math.cos(self.heading))
            point = self.start + (initial_normal - normal) * signed_radius
        else:
            point = self.start + (self.end - self.start) * (distance / self.length)
        return point + normal * offset

    def divisions(self, half_width):
        spacing = MAX_SAMPLE_STEP_M
        if self.turn:
            outer_radius = self.radius + half_width
            max_angle = 4 * math.asin(math.sqrt(EDGE_TOLERANCE_M / (2 * outer_radius)))
            spacing = min(spacing, max_angle * self.radius)
        return max(1, math.ceil(self.length / spacing))


def number(value, label, minimum, maximum):
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        raise InvalidTrack(f"{label} must be a number from {minimum} to {maximum}.")
    return float(value)


def integer(value, label, maximum):
    if type(value) is not int or not 0 <= value <= maximum:
        raise InvalidTrack(f"{label} must be a leg index from 0 to {maximum}.")
    return value


def object_fields(value, label, allowed):
    if not isinstance(value, dict):
        raise InvalidTrack(f"{label} must be a JSON object.")
    unknown = value.keys() - set(allowed.split())
    if unknown:
        raise InvalidTrack(f"Unknown {label} field: {', '.join(sorted(unknown))}.")
    return value


def label_text(value, label, maximum):
    if (
        not isinstance(value, str)
        or len(value) > maximum
        or any(ord(c) < 32 for c in value)
    ):
        raise InvalidTrack(
            f"{label} must be a single line of at most {maximum} characters."
        )
    return value


def build_pieces(corners, width, default_radius):
    points = []
    radii = []
    for index, corner in enumerate(corners):
        item = object_fields(corner, f"corner {index}", "x y radius_m")
        x = number(item.get("x"), f"Corner {index} x", -10000, 10000)
        y = number(item.get("y"), f"Corner {index} y", -10000, 10000)
        points.append(Point(x, y))
        radii.append(
            number(
                item.get("radius_m", default_radius),
                f"Corner {index} radius_m",
                width / 2 + 0.01,
                5000,
            )
        )

    legs = [points[(i + 1) % len(points)] - point for i, point in enumerate(points)]
    lengths = [leg.length() for leg in legs]
    if min(lengths) < 0.1:
        raise InvalidTrack(
            f"Leg {lengths.index(min(lengths))} needs distinct endpoints."
        )
    directions = [leg * (1 / length) for leg, length in zip(legs, lengths)]
    angles = [math.atan2(u.y, u.x) for u in directions]
    turns = [
        math.atan2(directions[i - 1].cross(u), directions[i - 1].dot(u))
        for i, u in enumerate(directions)
    ]
    turns = [turn if abs(turn) > EPSILON else 0 for turn in turns]
    for index, turn in enumerate(turns):
        if abs(turn) > math.pi - 0.001:
            raise InvalidTrack(
                f"Corner {index} doubles back. Give the hairpin more room with another point."
            )
    trims = [radius * math.tan(abs(turn) / 2) for radius, turn in zip(radii, turns)]

    pieces = []
    station = 0.0
    for i, point in enumerate(points):
        j = (i + 1) % len(points)
        start = point + directions[i] * trims[i]
        end = points[j] - directions[i] * trims[j]
        remaining = lengths[i] - trims[i] - trims[j]
        if remaining < 0.1:
            raise InvalidTrack(
                f"Leg {i} is {lengths[i]:.1f} m long and corners {i} and {j} need "
                f"{trims[i] + trims[j]:.1f} m. Move the points apart or reduce their radii."
            )
        pieces.append(Piece(start, end, angles[i], remaining, station, leg=i))
        station += remaining
        if turns[j]:
            arc_end = points[j] + directions[j] * trims[j]
            arc_length = abs(turns[j]) * radii[j]
            pieces.append(
                Piece(end, arc_end, angles[i], arc_length, station, turn=turns[j])
            )
            station += arc_length
    return pieces


def intersection(a, b, c, d):
    """Return intersection fractions along the two segments, including touches."""
    ab, cd, ac = b - a, d - c, c - a
    determinant = ab.cross(cd)
    if abs(determinant) <= EPSILON * ab.length() * cd.length():
        if abs(ac.cross(ab)) > EPSILON * ab.length():
            return None
        ends = sorted((ac.dot(ab) / ab.dot(ab), (d - a).dot(ab) / ab.dot(ab)))
        low, high = max(0, ends[0]), min(1, ends[1])
        if low <= high + EPSILON:
            t = (low + high) / 2
            return t, (a + ab * t - c).dot(cd) / cd.dot(cd)
        return None
    t, u = ac.cross(cd) / determinant, ac.cross(ab) / determinant
    if -EPSILON <= t <= 1 + EPSILON and -EPSILON <= u <= 1 + EPSILON:
        return t, u
    return None


@dataclass(frozen=True)
class Bridge:
    over: int
    under: int
    over_station: float
    under_station: float
    half_deck: float
    ramp: float
    height: float
    deck_depth: float

    @property
    def extent(self):
        return self.half_deck + self.ramp

    def covers(self, first, second):
        return any(
            abs(a - self.over_station) <= self.half_deck
            and abs(b - self.under_station) <= self.half_deck
            for a, b in ((first, second), (second, first))
        )

    def elevation(self, station):
        fraction = (abs(station - self.over_station) - self.half_deck) / self.ramp
        if fraction <= 0:
            return self.height
        if fraction >= 1:
            return 0
        return self.height * (1 + math.cos(math.pi * fraction)) / 2


def build_bridges(specifications, straights, width):
    if not isinstance(specifications, list) or len(specifications) > 12:
        raise InvalidTrack(
            "bridges must be an array of up to 12 crossing declarations."
        )
    bridges = []
    for index, item in enumerate(specifications):
        spec = object_fields(
            item, f"bridge {index}", "over under clearance_m deck_depth_m max_grade"
        )
        over = integer(spec.get("over"), f"Bridge {index} over", len(straights) - 1)
        under = integer(spec.get("under"), f"Bridge {index} under", len(straights) - 1)
        if under == over or any({over, under} == {b.over, b.under} for b in bridges):
            raise InvalidTrack(
                f"Bridge {index} needs two different legs and a unique crossing."
            )
        a, b = straights[over], straights[under]
        angle = a.heading - b.heading
        hit = intersection(a.start, a.end, b.start, b.end)
        sine = abs(math.sin(angle))
        if not hit or sine < EPSILON:
            raise InvalidTrack(
                f"Bridge {index} legs {over} and {under} must cross on their straight portions."
            )
        over_distance, under_distance = hit[0] * a.length, hit[1] * b.length
        clearance = number(
            spec.get("clearance_m", 5), f"Bridge {index} clearance_m", 0.5, 50
        )
        depth = number(
            spec.get("deck_depth_m", 0.7), f"Bridge {index} deck_depth_m", 0.1, 10
        )
        grade = number(
            spec.get("max_grade", 0.08), f"Bridge {index} max_grade", 0.01, 0.25
        )
        height = clearance + depth
        half_deck = width / 2 * (1 + abs(math.cos(angle))) / sine + 1
        ramp = height * math.pi / (2 * grade)
        if min(over_distance, a.length - over_distance) < half_deck + ramp:
            raise InvalidTrack(
                f"Bridge {index} needs {half_deck + ramp:.1f} m of straight above the "
                f"crossing on each side. Lengthen leg {over} or switch the upper leg."
            )
        if min(under_distance, b.length - under_distance) < half_deck:
            raise InvalidTrack(
                f"Bridge {index} needs {half_deck:.1f} m of straight below the "
                f"crossing on each side. Lengthen leg {under}."
            )
        bridges.append(
            Bridge(
                over,
                under,
                a.station + over_distance,
                b.station + under_distance,
                half_deck,
                ramp,
                height,
                depth,
            )
        )

    for upper in bridges:
        for other in bridges:
            if upper is other:
                continue
            if (
                abs(upper.over_station - other.over_station)
                < upper.extent + other.extent
                or abs(upper.over_station - other.under_station)
                < upper.extent + other.half_deck
            ):
                raise InvalidTrack(
                    "Bridge decks or ramps overlap. Move the crossings farther apart."
                )
    return bridges


@dataclass(frozen=True)
class Edge:
    a: Point
    b: Point
    start: float
    end: float
    piece: Piece
    lane: int
    index: int


def grid_cells(a, b):
    cell = 16
    for x in range(
        math.floor((min(a.x, b.x) - EPSILON) / cell),
        math.floor((max(a.x, b.x) + EPSILON) / cell) + 1,
    ):
        for y in range(
            math.floor((min(a.y, b.y) - EPSILON) / cell),
            math.floor((max(a.y, b.y) + EPSILON) / cell) + 1,
        ):
            yield x, y


def check_intersections(pieces, width, bridges, *, walls=False):
    # Check the center first so an undeclared crossing reports the legs to change.
    divisions = [piece.divisions(width / 2) for piece in pieces]
    edge_count = sum(divisions)
    if edge_count > 25000:
        raise InvalidTrack(
            "The route is too large to validate. Shorten it or use fewer corners."
        )
    grid = defaultdict(list)
    for lane in (0, -1, 1):
        index = 0
        for piece, count in zip(pieces, divisions):
            offset = lane * width / 2
            a = piece.at(0, offset)
            for step in range(count):
                start = piece.station + piece.length * step / count
                distance = piece.length * (step + 1) / count
                end, b = piece.station + distance, piece.at(distance, offset)
                edge = Edge(a, b, start, end, piece, lane, index)
                cells = list(grid_cells(a, b))
                nearby = {other for cell in cells for other in grid.get(cell, ())}
                for other in sorted(nearby, key=lambda item: (item.lane, item.index)):
                    if lane == other.lane and abs(index - other.index) in (
                        1,
                        edge_count - 1,
                    ):
                        continue
                    hit = intersection(a, b, other.a, other.b)
                    if hit is None:
                        continue
                    here = start + hit[0] * (end - start)
                    there = other.start + hit[1] * (other.end - other.start)
                    if any(bridge.covers(here, there) for bridge in bridges):
                        continue
                    point = a + (b - a) * hit[0]
                    location = f"near ({point.x:.1f}, {point.y:.1f}) m"
                    if (
                        lane == other.lane == 0
                        and piece.leg is not None
                        and other.piece.leg is not None
                    ):
                        raise InvalidTrack(
                            f"Undeclared crossing between legs {other.piece.leg} and "
                            f"{piece.leg} {location}. Separate them or declare a bridge."
                        )
                    kind = "Wall boundaries overlap" if walls else "Road edges overlap"
                    if lane == other.lane == 0:
                        kind = "Centerline crossing"
                    raise InvalidTrack(
                        f"{kind} {location}, at stations {there:.1f} and {here:.1f} m. "
                        "Move the nearby corners apart or adjust the road width."
                    )
                for cell in cells:
                    grid[cell].append(edge)
                a = b
                index += 1


@dataclass
class Track:
    name: str
    tagline: str
    width: float
    pieces: list[Piece]
    straights: dict[int, Piece]
    bridges: list[Bridge]
    start: Piece
    wall_gap: float | None = None

    @property
    def length(self):
        return self.pieces[-1].station + self.pieces[-1].length

    def report(self):
        return {
            "valid": True,
            "name": self.name,
            "length_m": round(self.length, 2),
            "width_m": self.width,
            **({"wall_gap_m": self.wall_gap} if self.wall_gap is not None else {}),
            "tightest_radius_m": round(min(p.radius for p in self.pieces if p.turn), 2),
            "start_leg": self.start.leg,
            "start_station_m": round(self.start.station + self.start.length / 2, 3),
            "bridges": [
                {
                    "over": b.over,
                    "under": b.under,
                    "over_station_m": round(b.over_station, 3),
                    "under_station_m": round(b.under_station, 3),
                    "height_m": b.height,
                    "deck_length_m": round(2 * b.half_deck, 3),
                    "ramp_length_m": round(b.ramp, 3),
                }
                for b in self.bridges
            ],
        }

    def geometry(self):
        centerline = []
        for piece in self.pieces:
            divisions = piece.divisions(self.width / 2)
            stations = {
                piece.station + piece.length * i / divisions for i in range(divisions)
            }
            for b in self.bridges:
                if piece.leg == b.over:
                    stations.update(
                        b.over_station + offset
                        for offset in (
                            -b.extent,
                            -b.half_deck,
                            0,
                            b.half_deck,
                            b.extent,
                        )
                        if piece.station
                        <= b.over_station + offset
                        < piece.station + piece.length
                    )
            for station in sorted(stations):
                p = piece.at(station - piece.station)
                z = sum(bridge.elevation(station) for bridge in self.bridges)
                centerline.append([round(value, 5) for value in (station, p.x, p.y, z)])
        centerline.append([round(self.length, 5), *centerline[0][1:]])
        return {
            **self.report(),
            "centerline_columns": ["station_m", "x_m", "y_m", "z_m"],
            "centerline": centerline,
        }


def build_track(spec):
    obj = object_fields(
        spec,
        "track",
        "name tagline width_m radius_m corners bridges start_leg wall_gap_m",
    )
    name = label_text(obj.get("name", "Circuit"), "name", 64)
    tagline = label_text(obj.get("tagline", ""), "tagline", 96)
    width = number(obj.get("width_m", 12), "width_m", 2, 40)
    radius = number(obj.get("radius_m", 35), "radius_m", width / 2 + 0.01, 5000)
    corners = obj.get("corners")
    if not isinstance(corners, list) or not 3 <= len(corners) <= 64:
        raise InvalidTrack(
            "corners must be an array of 3 to 64 points, in driving order."
        )
    pieces = build_pieces(corners, width, radius)
    straights = {piece.leg: piece for piece in pieces if piece.leg is not None}
    bridges = build_bridges(obj.get("bridges", []), straights, width)
    wall_gap = None
    if "wall_gap_m" in obj:
        wall_gap = number(obj["wall_gap_m"], "wall_gap_m", 0, 30)
        if bridges:
            raise InvalidTrack(
                "wall_gap_m is only supported on circuits without bridges."
            )
        # Check the whole corridor, including the outer face of each wall.
        outside = width / 2 + wall_gap + WALL_THICKNESS_M
        if any(piece.turn and piece.radius <= outside for piece in pieces):
            raise InvalidTrack(
                f"Corner radii must exceed {outside:g} m to fit the inside wall. "
                "Reduce wall_gap_m or widen the bend."
            )
        check_intersections(pieces, 2 * outside, bridges, walls=True)
    else:
        check_intersections(pieces, width, bridges)
    if not any(piece.turn for piece in pieces):
        raise InvalidTrack("A closed circuit needs turns.")
    bridge_legs = {leg for b in bridges for leg in (b.over, b.under)}
    if "start_leg" in obj:
        start_leg = integer(obj["start_leg"], "start_leg", len(straights) - 1)
        if start_leg in bridge_legs:
            raise InvalidTrack(
                "Place the start/finish line on a leg away from a bridge."
            )
        start = straights[start_leg]
    else:
        candidates = [
            piece for leg, piece in straights.items() if leg not in bridge_legs
        ]
        if not candidates:
            raise InvalidTrack(
                "Leave a straight away from the bridges for the start/finish line."
            )
        start = max(candidates, key=lambda piece: piece.length)
    return Track(name, tagline, width, pieces, straights, bridges, start, wall_gap)


def svg(track):
    # Keep all transforms uniform so the rendered outline represents the road width.
    points = [
        piece.at(piece.length * j / piece.divisions(track.width / 2))
        for piece in track.pieces
        for j in range(piece.divisions(track.width / 2))
    ]
    min_x, max_x = min(p.x for p in points), max(p.x for p in points)
    min_y, max_y = min(p.y for p in points), max(p.y for p in points)
    scale = min(
        1030 / (max_x - min_x + track.width), 470 / (max_y - min_y + track.width)
    )
    cx, cy = (min_x + max_x) / 2, (min_y + max_y) / 2
    road = track.width * scale
    paper, ink, red, asphalt = "#fff0cd", "#090d2b", "#ff494e", "#272e4d"

    def xy(p):
        return f"{560 + (p.x - cx) * scale:.3f} {427 - (p.y - cy) * scale:.3f}"

    def line(a, b, color, width, extra=""):
        return f'<path d="M {xy(a)} L {xy(b)}" stroke="{color}" stroke-width="{width:.3f}" {extra}/>'

    def text(x, y, value, size, fill=paper, anchor="start", extra=""):
        return (
            f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" '
            f'text-anchor="{anchor}" {extra}>{escape(value)}</text>'
        )

    commands = [f"M {xy(track.pieces[0].start)}"]
    for piece in track.pieces:
        if piece.turn:
            r = piece.radius * scale
            sweep = int(piece.turn < 0)
            commands.append(f"A {r:.3f} {r:.3f} 0 0 {sweep} {xy(piece.end)}")
        else:
            commands.append(f"L {xy(piece.end)}")
    outline = " ".join(commands + ["Z"])
    name_size = min(69, int(1750 / max(1, len(track.name))))
    length = f"{track.length / 1000:.3f} KM"
    bridges = len(track.bridges)
    bridge_label = "BRIDGE" if bridges == 1 else "BRIDGES"
    metadata = f"{length}  /  {track.width:g} M WIDE  /  {bridges} {bridge_label}"
    body = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="760" viewBox="0 0 1120 760" role="img">',
        f"<title>{escape(track.name)} circuit map</title>",
        f'<rect width="1120" height="760" fill="{ink}"/>',
        '<g font-family="Arial, sans-serif">',
        f'<rect x="46" y="47" width="6" height="64" fill="{red}"/>',
        text(
            70,
            102,
            track.name.upper(),
            name_size,
            extra='font-weight="900" font-style="italic"',
        ),
        '<path d="M 48 144 H 1072 M 48 697 H 1072" stroke="#39405b"/>',
        text(
            49,
            731,
            track.tagline,
            min(19, int(1250 / max(1, len(track.tagline)))),
            extra='font-weight="bold"',
        ),
        text(1072, 730, metadata, 16, anchor="end", extra='letter-spacing="1"'),
        '<g fill="none" stroke-linejoin="round">',
        f'<path d="{outline}" stroke="{paper}" stroke-width="{road + 2.8:.3f}"/>',
        f'<path d="{outline}" stroke="{asphalt}" stroke-width="{road:.3f}"/>',
    ]
    for piece in track.pieces:
        if piece.turn:
            offset = math.copysign(track.width / 2, piece.turn)
            r = (piece.radius - abs(offset)) * scale
            sweep = int(piece.turn < 0)
            curb = f"M {xy(piece.at(0, offset))} A {r:.3f} {r:.3f} 0 0 {sweep} {xy(piece.at(piece.length, offset))}"
            body.append(
                f'<path d="{curb}" stroke="{red}" stroke-width="2.8" stroke-dasharray="5 4"/>'
            )
    for bridge in track.bridges:
        straight = track.straights[bridge.over]
        middle = bridge.over_station - straight.station
        inset = bridge.half_deck
        a, b = straight.at(middle - inset), straight.at(middle + inset)
        body.extend(
            (
                line(a, b, ink, road + 11),
                line(a, b, paper, road + 4),
                line(a, b, asphalt, road),
            )
        )
    start = track.start
    a, b = (
        start.at(start.length / 2, -track.width / 2),
        start.at(start.length / 2, track.width / 2),
    )
    body.extend((line(a, b, red, 3), "</g>", "</g>", "</svg>"))
    return "\n".join(body) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="Input layout JSON")
    parser.add_argument("--svg", type=Path, help="Write a circuit map on success")
    parser.add_argument(
        "--geometry", type=Path, help="Write sampled 3D centerline JSON on success"
    )
    args = parser.parse_args()
    try:
        paths = [
            path.resolve()
            for path in (args.spec, args.svg, args.geometry)
            if path is not None
        ]
        if len(paths) != len(set(paths)):
            raise InvalidTrack("Use different paths for the source and each output.")
        track = build_track(json.loads(args.spec.read_text(encoding="utf-8-sig")))
        if args.svg:
            args.svg.write_text(svg(track), encoding="utf-8")
        if args.geometry:
            args.geometry.write_text(
                json.dumps(track.geometry(), indent=2) + "\n", encoding="utf-8"
            )
    except (ValueError, OSError) as error:
        print(json.dumps({"valid": False, "error": str(error)}))
        return 1
    print(json.dumps(track.report(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
