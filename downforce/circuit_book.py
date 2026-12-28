"""A garage sheet for choosing a calendar venue or an imported layout."""

import pygame as pg

from .championship import CALENDAR
from .draw import (
    DIM,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    WHITE,
    H,
    W,
    drawing_board,
    route_image,
    rule,
    text,
)
from .garage import button, track_name
from .terrain import profile


class CircuitBook:
    def __init__(self, paths, index, read):
        self.paths = paths
        self.read = read
        calendar = {p.stem: i for i, p in enumerate(paths[: len(CALENDAR)])}
        self.slots = [calendar[name] for name in CALENDAR]
        self.extra = [i for i in range(len(paths)) if i not in self.slots]
        self.selected = self.slots.index(index) if index in self.slots else 12
        self.page = self.extra.index(index) if index in self.extra else 0
        self.board = pg.Surface((W, H))
        drawing_board(self.board, "CIRCUIT GUIDE", "SELECT A CIRCUIT")
        self.cards = []
        for i, ix in enumerate(self.slots):
            r = pg.Rect(48 + (i % 4) * 299, 96 + (i // 4) * 154, 287, 142)
            self.cards.append(r)
            self._card(self.board, r, ix, i)
            pg.event.pump()
        rule(self.board, 22, 687, W - 23, 687, INK)
        self.extra_sheet = None
        self.extra_box = pg.Rect(107, 562, 794, 109)

    def _card(self, dst, r, ix, number=None):
        path = self.paths[ix]
        x, y = r.topleft
        pg.draw.rect(dst, PAPER, r)
        pg.draw.rect(dst, LINE, r, 1)
        small = number is not None
        try:
            t = self.read(path)
        except (OSError, ValueError, pg.error):
            t = None
        if small:
            pg.draw.rect(dst, TEAL, (x + 1, y + 1, 42, 35))
            text(dst, f"{number + 1:02}", x + 22, y + 18, 18, "code", WHITE, "center")
            text(dst, track_name(path).upper(), x + 55, y + 18, 23, "title", INK, max_w=216, spacing=1)
            rule(dst, x, y + 36, r.right - 1, y + 36)
            box = pg.Rect(x + 2, y + 36, 164, 106)
            k = x + 171
            text(
                dst,
                f"{t.length / 1000:.3f} KM" if t and t.route else "SET ROUTE",
                k,
                y + 72,
                18,
                "code",
                INK,
            )
            if t and t.route:
                text(
                    dst,
                    "REVERSED" if t.reverse else f"{len(t.gates) - 1:02} GATES",
                    k,
                    y + 100,
                    15,
                    "code",
                    RED if t.reverse else DIM,
                )
        else:
            box = pg.Rect(x + 3, y, 165, 109)
            line = profile(t) if t else None
            if t and t.wall_gap is not None:
                category = f"STREET CIRCUIT   /   {t.turns} TURNS"
            elif t and t.decks:
                category = "OVERPASS CIRCUIT"
            else:
                category = "HILL CIRCUIT" if line is not None else "CUSTOM CIRCUIT"
            text(
                dst,
                category,
                x + 184,
                y + 23,
                14,
                "code",
                RED,
                spacing=2,
            )
            text(dst, track_name(path).upper(), x + 183, y + 55, 31, "title", INK, max_w=287)
            text(
                dst,
                f"{t.length / 1000:.3f} KM    /    {len(t.gates) - 1} GATES"
                if t and t.route
                else "SET ROUTE",
                x + 184,
                y + 84,
                16,
                "code",
                DIM,
            )
            if line is not None:
                levels = t.route_elevations if t.decks else line
                low, span = float(levels.min()), float(levels.max() - levels.min())
                points = [
                    (
                        x + 488 + round(i * 1.9),
                        y + 81 - round(float(v - low) * 37 / max(span, 1)),
                    )
                    for i, v in enumerate(line)
                ]
                text(dst, f"{span:.1f} M   /   ELEVATION RANGE", x + 488, y + 23, 15, "code", TEAL)
                pg.draw.polygon(
                    dst, (203, 219, 196), [points[0][:1] + (y + 87,), *points, (points[-1][0], y + 87)]
                )
                pg.draw.lines(dst, TEAL, False, points, 2)
            else:
                text(
                    dst,
                    f"LAYOUT   {self.page + 1:02} / {len(self.extra):02}",
                    r.right - 25,
                    r.centery,
                    17,
                    "code",
                    TEAL,
                    "right",
                )
        if t and t.route:
            line, _, _ = route_image(t, box, PAPER, INK, RED, False, 5)
            dst.blit(line, box)

    def buttons(self):
        items = [(f"venue-{ix}", r, "") for ix, r in zip(self.slots, self.cards, strict=True)]
        if self.extra:
            items.append((f"venue-{self.extra[self.page]}", self.extra_box, ""))
            if len(self.extra) > 1:
                items.extend(
                    [("other-prev", (48, 591, 47, 50), "<"), ("other-next", (912, 591, 47, 50), ">")]
                )
        items.extend(
            [
                ("import", (977, 587, 252, 58), "IMPORT CIRCUIT", "I"),
                ("garage", (48, 701, 180, 40), "ESC   BACK"),
            ]
        )
        return items

    def change(self, delta):
        self.selected = 12
        self.page = (self.page + delta) % len(self.extra)
        self.extra_sheet = None

    def key(self, key):
        if key == pg.K_ESCAPE:
            return "garage"
        if key == pg.K_i:
            return "import"
        if key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_3):
            return self.buttons()[self.selected][0]
        if key in (pg.K_LEFT, pg.K_RIGHT):
            delta = 1 if key == pg.K_RIGHT else -1
            if self.selected == 12:
                self.change(delta)
            else:
                self.selected = (self.selected + delta) % 12
        if key == pg.K_DOWN:
            self.selected = (
                self.selected + 4
                if self.selected < 8
                else 12
                if self.extra and self.selected < 12
                else self.selected % 4
            )
        if key == pg.K_UP:
            self.selected = (
                self.selected - 4 if self.selected >= 4 else 12 if self.extra else self.selected + 8
            )
        return None

    def draw(self, dst, mouse):
        dst.blit(self.board, (0, 0))
        if self.extra:
            if self.extra_sheet is None:
                self.extra_sheet = pg.Surface(self.extra_box.size)
                self._card(self.extra_sheet, self.extra_sheet.get_rect(), self.extra[self.page])
            dst.blit(self.extra_sheet, self.extra_box)
        else:
            text(dst, "Import a circuit to try your own layout in 3D.", 57, 613, 24, "strong", TEAL)
        hover = False
        for i, (cmd, box, label, *side) in enumerate(self.buttons()):
            r = pg.Rect(box)
            over = r.collidepoint(mouse)
            hover |= over
            if cmd.startswith("venue-"):
                if over or self.selected == i:
                    pg.draw.rect(dst, RED if over else TEAL, r, 3)
            else:
                button(dst, r, label, over, bool(side), *side)
        text(
            dst,
            "ARROWS   Select      ENTER   Use circuit      3   Race selected circuit in 3D",
            1226,
            722,
            17,
            "code",
            DIM,
            "right",
            941,
        )
        return hover
