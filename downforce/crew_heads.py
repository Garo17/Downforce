"""DF-89 pit crew face and headset presets."""

from dataclasses import replace
from functools import lru_cache

from . import human_heads
from .human_heads import Head

_FACES = {
    "chief": Head(0xD9986D, 0x473026, 64, nose=131, moustache=True, microphone=True),
    "gun": Head(0xEDB082, 0x342223, 55, cap=0, haircut="crop", iris=0x526565),
    "carrier": Head(0xC98761, 0x251A1B, 72, cap=-1, brow=146, haircut="crop"),
    "jack": Head(0xE5A578, 0x65402A, 59, cap=0, brow=146, part=-1,
                 haircut="swept", iris=0x52604C),
}

# Paired mechanics at each station share the team's kit.
_OTHER_FACES = {
    ("gun", "alternate"): Head(0xA36A49, 0x302322, 66, cap=-1, moustache=True,
                               haircut="crop"),
    ("carrier", "alternate"): Head(0xD9A077, 0x63412D, 65, cap=0, part=-1, nose=130,
                                   haircut="wavy", iris=0x5D684C),
    ("jack", "alternate"): Head(0xB97B55, 0x39251C, 68, cap=1, brow=145,
                                haircut="crop"),
    ("carrier", "fresh"): Head(0xEDAF84, 0x80472D, 58, cap=1, brow=144,
                               haircut="swept", iris=0x4A646C),
    ("carrier", "fresh_alt"): Head(
        0xBE8057, 0x372925, 67, cap=0, moustache=True, nose=128, part=-1, haircut="mullet"
    ),
}


def skin(role):
    return _FACES[role].skin


@lru_cache(maxsize=48)
def profile(role, colour, accent, variant=None, *, pit=False) -> Head:
    head = _OTHER_FACES.get((role, variant), _FACES[role])
    if pit:
        # The signalman and jack crew have a clear view without a visor.
        cap = head.cap if role in ("gun", "carrier") else 0
        return replace(
            head,
            pit=True,
            cap=cap,
            cap_colour=colour,
            peak=accent,
            trim=accent,
            chevrons=True,
            headset=role in ("chief", "gun") or variant in ("fresh", "fresh_alt"),
            earcup=None if variant in ("alternate", "fresh_alt") else colour,
        )
    dark_cap = variant == "fresh" or (role, variant) == ("gun", "alternate")
    return replace(
        head,
        cap_colour=colour if dark_cap else 0xF4ECD5,
        peak=accent if dark_cap else colour,
        trim=accent,
        chevrons=True,
        headset=True,
    )


def head_mesh(role, colour, accent):
    return human_heads.head_mesh(profile(role, colour, accent))
