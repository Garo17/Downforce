"""Stores ledger, inspection bench and signed manufacturing orders."""

import pygame as pg

from . import production_art
from .draw import DARK, DIM, INK, LINE, RED, TEAL, WHITE
from .factory import DEPARTMENTS, GROUPS, PRODUCTION
from .production import (
    BOXES,
    CAPACITY,
    CARS,
    CHECK_COST,
    CODES,
    FAMILIES,
    LIMIT,
    METHODS,
    RACK,
    SCRAP,
    SHOP,
    quote,
)
from .staff_pages import BRASS, MINT

ACTIONS = {"inspect": "Inspect", "scrap": SCRAP, "unpack": RACK,
           "fit7": "07", "fit8": "08", "pack7": "Box 07", "pack8": "Box 08"}
KEYS = {pg.K_i: "inspect", pg.K_x: "scrap", pg.K_u: "unpack", pg.K_7: "fit7", pg.K_8: "fit8",
        pg.K_LEFTBRACKET: "pack7", pg.K_RIGHTBRACKET: "pack8"}
DUTY = ("Drive efficiency", "Mechanical grip", "Brake effort", "Wing quality")
TESTS = ("Gear runout", "Joint offset", "Disc runout", "Profile error")


class PartsDesk:
    def __init__(self, c, origin):
        self.c, self.origin, self.stock = c, origin, c.parts
        self.family = self.row = 0
        self.order = None
        self.scrap = False
        self._select(0)

    @property
    def units(self):
        return self.stock.units(self.family)

    @property
    def part(self):
        return self.units[self.row] if self.units else None

    def _select(self, family):
        self.family = family
        self.row = next((i for i, p in enumerate(self.units) if p.location == RACK), 0)

    def back(self):
        if self.order or self.scrap:
            return "parts:cancel", "ESC  CANCEL"
        return self.origin, "ESC  BACK"

    def allowed(self, cmd):
        p = self.part
        if cmd == "new":
            return any(not self.stock.issue(self.c, quote(self.c, self.family, m)) for m in range(3))
        if not p:
            return False
        if cmd == "rework":
            return not self.stock.issue(self.c, quote(self.c, self.family, 3, p))
        return cmd in ACTIONS and not self.stock.action_issue(self.c, p, ACTIONS[cmd])

    def key(self, key):
        if key == pg.K_ESCAPE:
            return self.back()[0]
        if self.order or self.scrap:
            if key == pg.K_RETURN and (self.scrap or not self.stock.issue(self.c, self.order)):
                return "parts:confirm"
            if self.order and self.order.method != 3 and key in (pg.K_LEFT, pg.K_RIGHT):
                step = 1 if key == pg.K_RIGHT else -1
                return f"parts:method-{(self.order.method + step) % 3}"
            return None
        if key == pg.K_F6:
            return "materials"
        if key == pg.K_f:
            return "factory"
        if pg.K_1 <= key <= pg.K_4:
            return f"parts:type-{key - pg.K_1}"
        if key in (pg.K_TAB, pg.K_LEFT, pg.K_RIGHT):
            return f"parts:type-{(self.family + (-1 if key == pg.K_LEFT else 1)) % 4}"
        if self.units and key in (pg.K_UP, pg.K_DOWN):
            return f"parts:row-{(self.row + (1 if key == pg.K_DOWN else -1)) % len(self.units)}"
        cmd = {pg.K_n: "new", pg.K_k: "rework", **KEYS}.get(key)
        if cmd and self.allowed(cmd):
            return "parts:" + cmd
        return None

    def action(self, book, cmd):
        c, stock, p = self.c, self.stock, self.part
        if cmd == "cancel":
            self.order = None
            self.scrap = False
        elif self.order:
            if cmd == "confirm":
                order = self.order
                stock.place(c, order)
                self.order = None
                if c.winter:
                    self.row = next(j for j, unit in enumerate(self.units) if unit.number == order.number)
                    notice = "Rework certified." if order.method == 3 else "Delivered. Press I to inspect."
                else:
                    notice = f"Order signed. Due R{c.due_round(PRODUCTION[self.family]):02}."
                book._commit("parts", notice)
            elif self.order.method != 3 and cmd in ("method-0", "method-1", "method-2"):
                self.order = quote(c, self.family, int(cmd[-1]))
        elif self.scrap:
            if cmd == "confirm":
                stock.act(c, p, SCRAP)
                self.scrap = False
                self.row = max(0, min(len(self.units) - 1, self.row))
                book._commit("parts", f"{p.serial} scrapped.")
        elif cmd in (f"type-{i}" for i in range(4)):
            self._select(int(cmd[-1]))
        elif cmd in (f"row-{i}" for i in range(len(self.units))):
            self.row = int(cmd[-1])
        elif self.allowed(cmd):
            if cmd in ("new", "rework"):
                self.order = quote(c, self.family, 3 if cmd == "rework" else 0, p)
            elif cmd == "scrap":
                self.scrap = True
            else:
                result = stock.act(c, p, ACTIONS[cmd])
                book._commit("parts", f"{p.serial}   /   {result}")

    def render(self, s):
        c = self.c
        locked = self.order or self.scrap
        phase = "WINTER" if c.winter else f"R{min(12, len(c.season.records) + 1):02}"
        s.t("PARTS & PRODUCTION", 51, 120, 40, "title", width=459)
        s.t(f"{c.year}   /   {phase}   /   {c.factory.era(c.year).upper()}", 52, 153,
            15, "code", TEAL, spacing=1)
        for seat in range(2):
            p = self.stock.box(seat)
            x = 560 + 201 * seat
            s.t(f"SPARE   /   0{7 + seat}", x, 110, 14, "code", DIM, spacing=1)
            s.t(p.serial if p else "Not packed", x, 145, 24, "strong", TEAL if p else DIM)
        s.t("AVAILABLE", 1221, 109, 14, "code", DIM, "right", spacing=1)
        s.t(f"£{c.available}k", 1221, 144, 33, "title", TEAL, "right")
        for i, name in enumerate(FAMILIES):
            x = 51 + i * 295
            here = self.family == i
            s.box(x, 179, 285, 44, TEAL if here else WHITE)
            s.t(f"{i+1}   {name.upper()}", x + 15, 201, 17, "code", WHITE if here else INK)
            if self.stock.pending(i):
                s.t("DUE", x + 268, 201, 13, "code", BRASS if here else RED, "right")
            if not locked:
                s.add(f"parts:type-{i}", x, 179, 285, 44, "")
        self._ledger(s, locked)
        s.box(592, 239, 629, 410, WHITE)
        s.box(592, 239, 629, 3, INK)
        if self.order:
            self._proposal(s)
        elif self.part:
            self._inspection(s)
        else:
            s.t(FAMILIES[self.family].upper(), 615, 283, 31, "title")
            if s.dst is not None:
                production_art.draw(s.dst, 615, 318, self.family, 100)
            note = "Order a new part to replace loan equipment."
            if not self.stock.rows[self.family]:
                note = "Develop your first wing from 1968 to open this line."
            s.t(note, 615, 512, 17, "code", DIM, width=573)
            self._new(s)

    def _ledger(self, s, locked):
        c = self.c
        s.t("STOCK REGISTER", 51, 262, 23, "title")
        retired = len(self.stock.rows[self.family]) - len(self.units)
        s.t(f"{len(self.units)} / {CAPACITY}    SCRAPPED {retired}", 569, 262, 15, "code", DIM, "right")
        for x, title in ((64, "SERIAL"), (167, "LOCATION"), (320, "LIFE"), (418, "INSPECTION")):
            s.t(title, x, 298, 14, "code", DIM, spacing=1)
        for j, p in enumerate(self.units):
            y = 316 + 46 * j
            selected = j == self.row
            ink = WHITE if selected else INK
            state = "Damaged" if p.condition < 25 else p.grade
            warn = p.failed or p.condition < 25
            where = "Car " + p.location if p.location in CARS else p.location
            s.box(51, y, 519, 42, TEAL if selected else WHITE)
            s.t(p.serial, 64, y + 21, 19, "code", ink)
            s.t(where, 167, y + 21, 17, "strong", ink)
            s.t(f"{p.condition}%", 320, y + 21, 17, "code", ink)
            tone = (BRASS if selected else RED) if warn else ink
            s.t(state.upper(), 418, y + 21, 15, "code", tone)
            if not locked:
                s.add(f"parts:row-{j}", 51, y, 519, 42, "")
        s.line(598, 51, 569)
        active = self.stock.pending(self.family)
        if active:
            key = PRODUCTION[self.family]
            status = c.factory_status(GROUPS[key][0])
            s.t(f"{METHODS[active.method]}   /   {status}", 51, 624, 17, "code", TEAL, width=510)
        elif self.stock.rows[self.family]:
            loans = [seat for seat in CARS if not self.stock.find(self.family, seat)]
            info = "Loan assembly   /   " + " + ".join(loans) if loans else "One travelling spare per car"
            if not loans and self.stock.box(0) and self.stock.box(1):
                info = "Both cars packed. Use U on a spare to unpack."
            s.t(info, 51, 624, 17, "code", RED if loans else DIM)

    def _new(self, s):
        issue = self.stock.issue(self.c, quote(self.c, self.family, 0))
        if self.allowed("new"):
            s.act("parts:new", "NEW PART", side="N")
        elif self.stock.rows[self.family]:
            s.t(issue, 1221, 709, 16, "code", RED, "right", width=398)
        s.hint("↑ ↓  Part    1–4  Type    F  Factory")

    def _inspection(self, s):
        p = self.part
        s.t(f"{p.serial}   /   {FAMILIES[self.family].upper()}", 614, 274, 28, "title", width=427)
        s.t(f"SPEC {p.spec:02}", 1198, 274, 17, "code", TEAL, "right")
        if s.dst is not None:
            production_art.draw(s.dst, 614, 304, self.family, p.condition)
        s.t(TESTS[self.family].upper(), 955, 314, 14, "code", DIM, spacing=1)
        test = f"{p.deviation} µm" if p.inspected else "Untested"
        s.t(test, 955, 349, 30, "title", RED if p.failed else TEAL)
        s.t(f"Limit {LIMIT} µm", 1199, 349, 14, "code", DIM, "right")
        s.line(375, 955, 1199)
        s.t("Mileage", 955, 398, 16, "strong")
        s.t(f"{p.km:.1f} km", 1199, 398, 16, "code", INK, "right")
        s.t("Reworks", 955, 434, 16, "strong")
        s.t(f"{p.rebuilds} / 2", 1199, 434, 16, "code", INK, "right")
        s.line(468, 614, 1198)
        if self.scrap:
            s.t(f"SCRAP {p.serial}?", 614, 509, 28, "title", RED)
            s.t("The part will be retired permanently. No refund.", 614, 556, 17, "code", DIM)
            s.act("parts:confirm", "CONFIRM SCRAP")
            return
        if p.location == SHOP:
            note = "Rework in progress. The workshop holds this part."
        elif p.failed or not p.usable:
            note = ("Withdrawn. Order rework or scrap this part." if p.rebuilds < 2 else
                    "Withdrawn. Rework limit reached.")
        elif not p.inspected:
            note = "Untested. Fitting risks a hidden manufacturing defect."
        elif p.location in BOXES:
            trigger = ("gearbox", "front or rear", "brake", "front or rear")[p.family]
            note = f"The first {trigger} repair uses this spare."
        else:
            note = f"{DUTY[self.family]}   /   Build score {p.index}   /   Standard 80"
        s.t(note, 614, 492, 16, "code", RED if not p.usable or not p.inspected else TEAL, width=583)
        for j, (cmd, label) in enumerate((("fit7", "FIT  07"), ("fit8", "FIT  08"),
                                           ("pack7", "PACK 07  ["), ("pack8", "PACK 08  ]"))):
            self._control(s, cmd, label, 614 + j * 148, 518, 140)
        if p.location in BOXES:
            self._control(s, "unpack", "UNPACK   U", 614, 583, 183)
        else:
            self._control(s, "inspect", f"INSPECT £{CHECK_COST}k  I", 614, 583, 183)
        self._control(s, "rework", "REWORK   K", 809, 583, 188)
        self._control(s, "scrap", "SCRAP   X", 1009, 583, 189)
        self._new(s)

    def _control(self, s, cmd, label, x, y, w):
        if self.allowed(cmd):
            s.add("parts:" + cmd, x, y, w, 44, label)
        else:
            s.box(x, y, w, 44, LINE, 1)
            s.t(label, x + w // 2, y + 22, 15, "code", DIM, "center", w - 8)

    def _proposal(self, s):
        order, stock, c = self.order, self.stock, self.c
        repair = order.method == 3
        title = ("REWORK   /   " + self.part.serial) if repair else "MANUFACTURE   /   " + CODES[self.family]
        s.t(title, 614, 275, 31, "title")
        s.t(f"SPEC {order.spec:02}", 1198, 275, 17, "code", TEAL, "right")
        if not repair:
            for j, name in enumerate(METHODS[:3]):
                x = 614 + 197 * j
                on = order.method == j
                s.box(x, 314, 190, 44, TEAL if on else WHITE)
                s.box(x, 314, 190, 44, TEAL if on else LINE, 1)
                s.t(name.upper(), x + 95, 336, 16, "code", WHITE if on else DIM, "center", spacing=1)
                s.add(f"parts:method-{j}", x, 314, 190, 44, "")
        else:
            s.t("Restore condition and certify the original serial.", 614, 334, 17, "code", DIM)
        s.box(614, 377, 584, 91, DARK)
        group = GROUPS[PRODUCTION[self.family]][0]
        delivery = "Winter" if c.winter else f"R{stock.eta(c, order):02}"
        cols = (("PRICE", f"£{order.cost}k"), ("DELIVERY", delivery), ("REJECT RISK", f"{order.reject_rate}%"))
        for j, (caption, value) in enumerate(cols):
            x = 637 + 190 * j
            s.t(caption, x, 402, 14, "code", MINT, spacing=1)
            s.t(value, x, 440, 29, "title", BRASS if j == 2 else WHITE)
        s.t(f"{DEPARTMENTS[group]}   /   {c.factory.rate(group)}% output   /   {order.work} work units",
            614, 499, 17, "strong", width=579)
        lo, hi = order.tolerance
        detail = f"Expected deviation {lo}–{hi} µm   /   Limit {LIMIT} µm"
        if repair:
            detail = "Mileage stays on record. Inspection is included."
        s.t(detail, 614, 539, 17, "code", DIM, width=580)
        s.line(567, 614, 1198)
        issue = stock.issue(c, order)
        s.t(issue or f"Available after order   £{c.available - order.cost}k", 614, 606, 18,
            "code", RED if issue else TEAL, width=580)
        if not issue:
            s.act("parts:confirm", "APPROVE ORDER")
        s.hint("ESC  Cancel order" if repair else "← / →  Method    Optional inspection £2k.")
