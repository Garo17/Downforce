"""Visual references for the fictional Adelaide teams, in DF-89 metres.

Profiles are estimated from the period side views linked in the README.
All fit the same suspension pickups, driver, wheelbase and collision model.
"""

from typing import NamedTuple

NAVY, GOLD, WHITE = 0x122851, 0xFFBE19, 0xF2F4E9
BLACK = 0x090F19
BLUE, GREEN, RED = 0x133780, 0x00643E, 0xDF201C


def windscreen_height(chassis):
    """Rise above the scuttle at the centre of the car, in metres."""
    return 0.075 if chassis in ("640", "MP4/5", "BT58", "A11") else 0.038


class Nose(NamedTuple):
    beam: float  # Half width ahead of the front axle
    tip: float  # Half width at the end of the wing mainplane
    height: float  # Upper surface at the front axle
    step: float  # Rise of the floor at the front bulkhead
    length: float  # Tip x


class Pods(NamedTuple):
    span: float  # Half width at the radiator
    deck: float
    inlet: float  # Mouth x
    shoulder: float  # Radius of the top edge
    inset: float  # How far the mouth curves in from max width
    waist: float  # Half width at the rear suspension
    slots: int


class Cover(NamedTuple):
    scoop: float  # Half width of the intake, zero for the twin side feeds
    floor: float  # Lower lip
    crown: float  # Corner radius as a fraction of half width
    roof: float
    # Height along the spine from the axle to just behind the roll hoop
    profile: tuple[float, float, float, float]


class Team(NamedTuple):
    constructor: str
    code: str
    base: int
    trim: int
    ink: int  # Nose number
    nose: Nose
    pods: Pods
    cover: Cover

    @property
    def name(self):
        return f"{self.constructor} {self.code}"


# Keep the pair order used by AdelaideGP, the pit boards and the timing tower.
# fmt: off
TEAMS = (
    Team("Williams", "FW13", NAVY, GOLD, NAVY,
         Nose(.206, .100, .489, .005, 2.396),
         Pods(.679, .421, .383, .040, .040, .398, 3),
         Cover(.180, .873, .97, 1.056, (.591, .675, .795, .958))),
    Team("Ferrari", "640", 0xD61414, WHITE, WHITE,
         Nose(.187, .060, .429, .044, 2.439),
         Pods(.692, .483, .963, .077, .184, .434, 0),
         Cover(.122, .816, .72, 1.033, (.588, .723, .856, .991))),
    Team("Benetton", "B189", 0x008247, 0xFFDD28, WHITE,
         Nose(.223, .098, .457, .038, 2.381),
         Pods(.624, .539, .305, .062, .041, .474, 0),
         Cover(0, 0, 0, 1.008, (.503, .581, .657, .721))),
    Team("Lotus", "101", 0xFFD12A, 0x192453, 0x192453,
         Nose(.192, .122, .470, .010, 2.346),
         Pods(.669, .392, .189, .032, .057, .382, 0),
         Cover(.119, .795, .46, 1.014, (.588, .724, .897, 1.011))),
    Team("Brabham", "BT58", WHITE, 0x122A63, WHITE,
         Nose(.212, .135, .440, .000, 2.369),
         Pods(.684, .405, .214, .036, .022, .453, 4),
         Cover(.136, .817, .64, 1.009, (.652, .790, .872, .942))),
    Team("Onyx", "ORE-1", 0x243989, 0xFF70AF, 0x172752,
         Nose(.229, .137, .494, .004, 2.387),
         Pods(.675, .397, .478, .045, .093, .446, 4),
         Cover(.125, .819, .66, 1.019, (.611, .658, .709, .891))),
    Team("Arrows", "A11", WHITE, 0x861935, WHITE,
         Nose(.181, .081, .426, .018, 2.422),
         Pods(.646, .377, .245, .029, .046, .401, 5),
         Cover(.105, .802, .90, 1.025, (.640, .694, .778, .906))),
    Team("March", "CG891", 0x38BFD0, WHITE, BLACK,
         Nose(.189, .088, .512, .053, 2.357),
         Pods(.651, .370, .462, .034, .078, .375, 0),
         Cover(.112, .841, .58, 1.004, (.593, .642, .731, .971))),
    Team("Minardi", "M189", 0x171820, 0xFFB41F, BLACK,
         Nose(.194, .079, .463, .050, 2.400),
         Pods(.681, .413, .857, .049, .134, .439, 0),
         Cover(.120, .836, .79, 1.028, (.598, .661, .761, .887))),
    Team("Ligier", "JS33", 0x215BA9, WHITE, WHITE,
         Nose(.222, .091, .504, .019, 2.391),
         Pods(.664, .385, .288, .039, .031, .355, 3),
         Cover(.134, .805, .78, 1.041, (.547, .707, .865, .983))),
    Team("Dallara", "BMS189", 0xB41021, 0x142752, WHITE,
         Nose(.198, .074, .466, .064, 2.412),
         Pods(.685, .401, .324, .055, .062, .417, 2),
         Cover(.098, .800, .52, 1.038, (.662, .788, .830, .972))),
    Team("Larrousse Lola", "LC89", 0xFFCC25, GREEN, WHITE,
         Nose(.211, .084, .468, .009, 2.403),
         Pods(.691, .422, .546, .061, .049, .457, 5),
         Cover(.144, .818, .86, 1.047, (.619, .711, .787, .956))),
    Team("McLaren", "MP4/5", WHITE, 0xFF3824, BLACK,
         Nose(.203, .109, .455, .003, 2.411),
         Pods(.687, .427, .358, .041, .088, .428, 0),
         Cover(.131, .821, .69, 1.022, (.571, .686, .798, .930))),
)
# fmt: on


def team_for(number):
    if not 7 <= number < 7 + 2 * len(TEAMS):
        raise ValueError("Unknown DF-89 car number")
    return TEAMS[(number - 7) // 2]
