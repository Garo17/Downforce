"""Pit-wall faces. The same principal follows a constructor through paint changes."""

from itertools import pairwise
from typing import NamedTuple

from . import crew_portrait
from .car_mesh import _Mesh, _unit
from .constructors_1989 import TEAMS
from .human_heads import Head
from .human_mesh import IVORY

_SKINS = (0xDA9566, 0x8A4628, 0xEEB78B, 0xCA8050, 0xB86940, 0xE5A478)
_HAIR = (0x624430, 0x302226, 0x9A5B35, 0x241E22, 0x543024)
_ROWS = {team.code: i for i, team in enumerate(TEAMS)}


class Principal(NamedTuple):
    hair: int
    cut: str
    jaw: int
    nose: int
    brow: int
    moustache: bool
    glasses: str
    jacket: bool


# Some crews carry the same sponsor. Keep the people tied to the chassis.
PRINCIPALS = {
    "FW13": Principal(0x383335, "temples", 72, 132, 139, True, "aviator", True),
    "640": Principal(0x302327, "swept", 62, 126, 146, False, "square", False),
    "B189": Principal(0xA07343, "wavy", 66, 122, 140, False, "", True),
    "101": Principal(0x63412D, "receding", 60, 135, 141, True, "wire", False),
    "BT58": Principal(0xB4ADA0, "side part", 59, 128, 145, False, "wire", False),
    "ORE-1": Principal(0x623725, "swept", 69, 120, 144, True, "", True),
    "A11": Principal(0x453A38, "crop", 64, 134, 139, True, "square", True),
    "CG891": Principal(0x342625, "temples", 56, 129, 142, False, "wire", True),
    "M189": Principal(0x25232B, "wavy", 70, 130, 146, True, "", False),
    "JS33": Principal(0xADA594, "receding", 73, 125, 141, False, "aviator", True),
    "BMS189": Principal(0x483332, "side part", 59, 134, 138, True, "aviator", False),
    "LC89": Principal(0x8C7C6D, "crop", 64, 122, 145, False, "", True),
    "MP4/5": Principal(0x685247, "receding", 70, 131, 140, False, "square", False),
}


def profile(team, index):
    row = _ROWS[team.code]
    skin = _SKINS[(row * 5 + index * 2 + index // 3) % len(_SKINS)]
    part = -1 if row % 2 else 1
    iris = (0x65462D, 0x455B66, 0x48604A)[(row + index) % 3]
    if index == 0:
        p = PRINCIPALS[team.code]
        return Head(
            skin,
            p.hair,
            p.jaw,
            brow=p.brow,
            nose=p.nose,
            iris=iris,
            haircut=p.cut,
            moustache=p.moustache,
            part=part,
            cap=0,
            headset=True,
            microphone=True,
            earcup=0x262930,
            trim=team.trim,
            pit=True,
            sunglasses=p.glasses in ("aviator", "square"),
        )
    return Head(
        skin,
        _HAIR[(row + index) % len(_HAIR)],
        56 + (7 * row + index * 5) % 17,
        cap=(0, 1, 0, -1)[index],
        cap_colour=team.base if index == 1 else IVORY,
        peak=team.trim if index == 1 else team.base,
        trim=team.trim,
        headset=True,
        microphone=index != 3,
        earcup=team.base,
        moustache=(row + index) % 3 == 0,
        part=part,
        chevrons=True,
        nose=120 + (row * 7 + index * 4) % 14,
        brow=139 + (row + index) % 7,
        haircut=("crop", "wavy", "swept", "side part", "mullet")[(row + index) % 5],
        iris=iris,
        pit=True,
    )


def _frames(m, style):
    """Wrap the frames back from the bridge to the headset cushions, in mm."""
    if style == "aviator":
        rim, outline = (
            0xD5B57B,
            (
                (9, 130),
                (18, 140),
                (48, 144),
                (69, 139),
                (75, 128),
                (72, 112),
                (60, 97),
                (44, 90),
                (28, 93),
                (15, 108),
            ),
        )
    else:
        rim = 0x2B2322 if style == "square" else 0x776046
        outline = (
            (9, 131),
            (14, 139),
            (48, 142),
            (71, 139),
            (74, 133),
            (69, 106),
            (62, 101),
            (35, 99),
            (19, 102),
            (13, 109),
        )
    for s in (-1, 1):

        def lens(x, z, s=s):
            return s * x, 129 - 0.38 * x, z

        scale = 0.81 if style == "square" else 0.896
        loop = [lens(x, z) for x, z in outline]
        inner = [
            lens(41 + (x - 41) * scale, 120 + (z - 120) * scale) for x, z in outline
        ]
        for i in range(len(loop)):
            edge = loop[i - 1], loop[i]
            normal = _unit((s * 0.38, 1, 0))
            m.face(rim, (*edge, inner[i], inner[i - 1]), 0.45, [normal] * 4)
            lip = [(x, y - 4, z) for x, y, z in edge]
            m.face(rim, (*edge, *lip[::-1])[::s], 0.32)
            if style != "wire":
                # A cool reflection above a warm horizon in the curved lenses.
                tri = (lens(41, 119), inner[i - 1], inner[i])
                ns = [_unit((x + s * 37, 205, z - 119)) for x, _, z in tri]
                shades = [0x18222E if z < 125 else 0x648698 for _, _, z in tri]
                crew_portrait._gradient(m, tri, ns, shades, 0.83)
        arm = (lens(72, 132), (s * 89, 67, 131), (s * 92, 14, 122))
        for a, b in pairwise(arm):
            m.rod(a, b, 3.4 if style == "square" else 2, rim, shine=0.36)
        m.box((s * 72, 102, 132), (6, 6, 6), 0xBFA978)
    m.rod((-13, 125, 129), (13, 125, 129), 3, rim)
    if style == "aviator":
        m.rod((-23, 121, 140), (23, 121, 140), 1.7, rim)


def _features(m, face, head, principal):
    # Short creases follow the cheek rather than floating over the smile.
    crease = crew_portrait._tint(head.skin, 0x512F27, 0.20)
    for s in (-1, 1):
        for path in (
            ((23, 76), (28, 70), (38, 54), (39, 46), (36, 54), (27, 68)),
            ((22, 109), (38, 105), (54, 111), (39, 104)),
            ((48, 118), (63, 121), (53, 117)),
        ):
            face.relief(m, crease, [(s * x, z) for x, z in path], 1.5)
    if principal.glasses:
        _frames(m, principal.glasses)


def portrait(head, principal):
    m = _Mesh()
    face = crew_portrait.build(m, head)
    if principal:
        _features(m, face, head, principal)
    if head.microphone:
        m.ball((43, 124, 47), (16, 9, 9), 0x181B21, 0.04, n=10, m=6)
    # Telescoping slides, and a raised push pad where the palm meets the cup.
    for s in (-1, 1):
        m.box((s * 113, -12, 142), (7, 14, 29), 0x8F9594)
        m.box((s * 114, -12, 160), (11, 23, 15), 0x44474A)
        m.box((s * 114, 0, 160), (8, 2, 5), head.trim)
        m.rod((s * 127, -11, 110), (s * 138, -11, 110), 21, 0x26282D, n=12, caps=True)
        m.rod(
            (s * 138, -11, 110), (s * 142, -11, 110), 17, head.earcup, n=12, caps=True
        )
        m.box((s * 143, -11, 110), (3, 23, 7), head.trim)
    data = m.finish().copy()
    data[:, :3] *= 0.001
    data.setflags(write=False)
    return data
