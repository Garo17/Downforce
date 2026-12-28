"""Paint the ten additional GP1 calendar circuits. Keep both originals intact.

Run with python tools/make_calendar.py from the project root. Each layout gives
the canvas size, road half-width, runoff width and closed spline in pixels.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.make_circuits import TRACKS, build

LAYOUTS = {
    # A parkland lap, with a sweep around the gardens and a dogleg at the lake.
    "Aleph_Park": (
        (980, 650),
        17,
        23,
        [
            (206, 91),
            (414, 91),
            (674, 91),
            (785, 110),
            (852, 176),
            (899, 324),
            (863, 403),
            (760, 430),
            (628, 417),
            (537, 480),
            (463, 555),
            (309, 557),
            (228, 499),
            (209, 386),
            (101, 276),
            (96, 166),
        ],
    ),
    # A pair of wide loops linked by quick changes of direction.
    "Farang": (
        (1000, 660),
        18,
        24,
        [
            (84, 196),
            (137, 106),
            (247, 83),
            (389, 118),
            (479, 237),
            (555, 242),
            (673, 132),
            (805, 94),
            (893, 143),
            (920, 258),
            (918, 452),
            (863, 531),
            (741, 542),
            (547, 432),
            (429, 458),
            (310, 556),
            (176, 562),
            (97, 487),
            (84, 347),
        ],
    ),
    # A long diagonal approach to an apex, then two tightening corners.
    "Villa": (
        (1030, 690),
        16,
        23,
        [
            (78, 503),
            (157, 396),
            (371, 161),
            (481, 87),
            (580, 117),
            (645, 251),
            (714, 302),
            (843, 321),
            (946, 443),
            (906, 570),
            (764, 605),
            (539, 605),
            (275, 605),
            (135, 589),
        ],
    ),
    # The old town streets make a right-angle staircase.
    "Clementine": (
        (913, 627),
        14,
        15,
        [
            (79, 171),
            (113, 98),
            (224, 83),
            (380, 83),
            (479, 104),
            (525, 225),
            (624, 246),
            (745, 245),
            (822, 279),
            (836, 406),
            (803, 511),
            (711, 544),
            (510, 544),
            (352, 544),
            (269, 514),
            (230, 393),
            (104, 340),
            (79, 261),
        ],
    ),
    # The original held-out layout used to test the network on an unseen track.
    "Sandwort": (
        (1150, 720),
        16,
        21,
        [
            (220, 90),
            (485, 90),
            (780, 90),
            (977, 112),
            (1065, 206),
            (1030, 316),
            (896, 324),
            (785, 369),
            (800, 466),
            (934, 521),
            (893, 614),
            (620, 630),
            (484, 528),
            (400, 382),
            (305, 402),
            (230, 553),
            (110, 528),
            (83, 365),
            (142, 262),
            (104, 153),
        ],
    ),
    # Two long flat-out straights and a kink on the west end.
    "Mozarelli": (
        (1276, 518),
        19,
        28,
        [
            (222, 102),
            (490, 102),
            (951, 102),
            (1092, 110),
            (1184, 195),
            (1170, 328),
            (1072, 410),
            (896, 416),
            (624, 416),
            (483, 398),
            (359, 298),
            (200, 296),
            (100, 254),
            (109, 149),
        ],
    ),
    # The line follows three shallow inlets on the seaward side.
    "Marin_Beach": (
        (1110, 655),
        16,
        23,
        [
            (156, 353),
            (237, 218),
            (354, 205),
            (546, 244),
            (656, 197),
            (790, 96),
            (914, 87),
            (1007, 151),
            (1014, 249),
            (898, 376),
            (781, 377),
            (698, 479),
            (564, 494),
            (475, 432),
            (378, 477),
            (284, 562),
            (137, 541),
            (89, 466),
        ],
    ),
    # An offset pair of straights leads through a series of fast sweepers.
    "Azelia": (
        (914, 772),
        17,
        22,
        [
            (83, 455),
            (83, 245),
            (117, 129),
            (218, 84),
            (318, 127),
            (365, 251),
            (455, 327),
            (575, 287),
            (718, 281),
            (814, 385),
            (786, 497),
            (635, 547),
            (558, 656),
            (416, 680),
            (240, 676),
            (115, 604),
        ],
    ),
    # The long horseshoe bends around the lake, then doubles back along the shore.
    "Del_Lago": (
        (954, 725),
        17,
        24,
        [
            (162, 115),
            (301, 86),
            (569, 86),
            (743, 123),
            (844, 232),
            (864, 429),
            (788, 592),
            (664, 629),
            (582, 552),
            (604, 414),
            (556, 316),
            (421, 311),
            (341, 392),
            (311, 526),
            (216, 572),
            (110, 514),
            (83, 350),
            (87, 211),
        ],
    ),
    # The harbour basin runs into a diagonal return through the grandstands.
    "Jasmine": (
        (1070, 696),
        16,
        19,
        [
            (198, 610),
            (107, 576),
            (81, 470),
            (81, 254),
            (134, 151),
            (291, 116),
            (381, 170),
            (419, 262),
            (529, 262),
            (671, 119),
            (819, 88),
            (958, 151),
            (983, 266),
            (924, 366),
            (767, 405),
            (600, 411),
            (423, 526),
            (310, 601),
        ],
    ),
}


def main():
    TRACKS.mkdir(parents=True, exist_ok=True)
    for name, (size, radius, verge, knots) in LAYOUTS.items():
        build(name, size, knots, radius, verge)


if __name__ == "__main__":
    main()
