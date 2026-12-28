"""The 1989 GP1 TV caption strip and camera shortcuts."""

import pygame as pg

from .draw import H, W
from .media_feed import PIT, PRESS, TITLES
from .tv89 import GOLD, WHITE, checks, plate, strip, text


def draw(dst, broadcast, muted, *, controls=True):
    feed, line = broadcast.feed, broadcast.line
    post = feed.channel == PRESS
    label = TITLES[feed.channel]
    if feed.channel == PIT:
        label += f"   /   #{feed.number:02}"
    text(dst, "GP1", 26, 40, 27, "title", GOLD)
    # Keep GP1's gold channel separator across all four feeds.
    pg.draw.rect(dst, (8, 6, 10), (106, 30, 4, 24))
    pg.draw.rect(dst, (255, 198, 57), (104, 28, 4, 24))
    text(dst, label, 121, 41, 19, "code", WHITE, max_w=197, spacing=1)
    checks(dst, 26, 60, 290, 4)
    tag = "RESULTS" if post else feed.status
    text(dst, tag, W - 27, 41, 20, "code", GOLD, "right", max_w=129, spacing=1)
    if muted:
        text(dst, "MUTED", W - 27, 72, 15, "code", WHITE, "right")
    if line:
        x, y = (344, 20) if post else (24, H - 96 if controls else H - 70)
        strip(dst, (x + 194, y, 564, 46))
        plate(dst, (x, y, 194, 46))
        text(dst, line.presenter.name.upper(), x + 14, y + 22, 17, "code", GOLD, max_w=164)
        text(dst, line.text, x + 209, y + 22, 19, "strong", WHITE, max_w=532)
    if controls:
        strip(dst, (0, H - 35, W, 35))
        if post:
            caption = "    ".join(
                f"P{i}  #{n:02}" for i, n in enumerate(feed.leaders, 1)
            )
        else:
            caption = "1  PIT LANE     2  COMMENTARY     3  TV CONTROL     [ ]  DRIVER"
        text(dst, caption, 24, H - 18, 15, "code", WHITE, max_w=868, spacing=1)
        text(dst, "SPACE  CUT     F10  RETURN", W - 24, H - 18,
             15, "code", GOLD, "right", max_w=333, spacing=1)
