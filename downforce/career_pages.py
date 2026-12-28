"""The founder's desk, contract sheets and engineering drawings."""

from dataclasses import replace

import pygame as pg

from . import __version__
from .brakes import development, material_for
from .car_art import draw_car
from .career import CARRY_LIMIT, DEPARTMENTS, FIRST, LAST, ORIGINS, SPONSOR
from .championship import CALENDAR
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    lap_time,
    rule,
    text,
    toggle,
)
from .factory import label as project_label
from .garage import button
from .grand_prix import DISTANCES
from .identity import PAINTS, current
from .paddock.profiles_pages import market_note
from .technical import METHODS
from .technology import STAGES, trim
from .turbo_era import EraGrid
from .weather import MODES

MINT = (144, 235, 192)
BRASS = (255, 210, 120)
BLUE = (29, 67, 91)
CHALK = (164, 206, 223)
TABS = {
    "office": ("OFFICE O", 94),
    "market": ("DRIVERS T", 100),
    "staff": ("PERSONNEL P", 123),
    "works": ("DEVELOPMENT D", 150),
    "supply": ("ENGINES F8", 109),
    "lab": ("DYNO F9", 80),
    "aero": ("WINGS W", 82),
    "accounts": ("LEDGER B", 96),
    "archive": ("HISTORY H", 99),
}
SHEETS = {
    "annual": "YEAR FILE",
    "found": "FOUNDER'S ENTRY",
    "office": "TEAM OFFICE",
    "market": "DRIVER MARKET",
    "staff": "PERSONNEL",
    "strategists": "RACE STRATEGY",
    "technical": "TECHNICAL OFFICE",
    "factory": "FACTORY",
    "research": "RESEARCH",
    "parts": "PARTS STORE",
    "materials": "MATERIALS LAB",
    "mechanics": "PIT CREW",
    "offer": "DRIVER CONTRACT",
    "works": "DEVELOPMENT",
    "supply": "ENGINE SUPPLY",
    "lab": "ENGINE DEVELOPMENT",
    "proposal": "WORKS ORDER",
    "accounts": "TEAM LEDGER",
    "archive": "CAREER HISTORY",
    "close": "WINTER REVIEW",
    "register": "ENTRY LIST",
    "replace-career": "NEW CAREER",
    "delegate": "RACE INSTRUCTIONS",
    "simulation": "RACE TELEGRAPH",
}


def _helmet(dst, cx, cy, driver_id, scale=1):
    """An open-face shell with a leather rim, racing band and glass goggles."""
    colour = (RED, TEAL, (50, 92, 145), (202, 133, 34), (114, 69, 101), (64, 81, 83))[driver_id % 6]
    stripe = BRASS if driver_id % 3 else WHITE

    def p(x, y):
        return (round(cx + x * scale), round(cy + y * scale))

    def poly(c, coords):
        pg.draw.polygon(dst, c, [p(x, y) for x, y in coords])

    def ellipse(c, x, y, w, h, edge=0):
        pg.draw.ellipse(dst, c, (*p(x, y), round(w * scale), round(h * scale)), edge)

    ellipse((9, 28, 30), -81, 61, 156, 12)
    poly(INK, [(-64, 0), (60, -4), (54, 49), (15, 64), (-32, 60), (-62, 40)])
    ellipse(WHITE, -73, -70, 142, 137)
    ellipse(colour, -71, -67, 138, 133)
    poly(
        stripe,
        [(-70, -11), (-25, -16), (34, -30), (64, -24), (65, -16), (28, -14), (-13, -4), (-70, 0)],
    )
    poly(
        (35, 30, 26),
        [(-70, 9), (-21, 2), (45, -15), (72, -12), (57, 12), (52, 39), (33, 54), (-10, 40), (-68, 22)],
    )
    poly(DARK, [(9, 15), (74, 6), (77, 58), (41, 71), (7, 54)])
    poly((186, 146, 91), [(-67, 13), (-14, 5), (38, -11), (45, 14), (-2, 28), (-66, 21)])
    ellipse(INK, -5, -12, 85, 50)
    ellipse(WHITE, 0, -9, 78, 43)
    ellipse((34, 50, 60), 4, -5, 70, 35)
    poly((152, 195, 202), [(14, 3), (40, -2), (58, 2), (29, 7), (13, 17)])
    poly((214, 235, 225), [(32, 0), (41, -1), (24, 22), (17, 21)])
    ellipse(INK, -39, 13, 44, 49)
    ellipse((148, 113, 75), -35, 17, 36, 40)
    ellipse((55, 46, 37), -29, 23, 24, 27)
    ellipse(WHITE, -21, 30, 7, 7)
    poly((247, 234, 190), [(-51, -41), (-32, -56), (-14, -61), (-30, -53)])


def _money(n):
    return f"{'-' if n < 0 else ''}£{abs(n)}k"


class Sheet:
    def __init__(self, b, dst):
        self.b = b
        self.c = b.career
        self.dst = dst
        self.items = []

    def t(self, msg, x, y, size=17, face="code", col=INK, align="left", width=None, spacing=0):
        if self.dst is not None:
            text(self.dst, msg, x, y, size, face, col, align, width, spacing)

    def box(self, x, y, w, h, col=DARK, edge=0):
        if self.dst is not None:
            pg.draw.rect(self.dst, col, (x, y, w, h), edge)

    def line(self, y, x=51, end=1221, col=LINE):
        if self.dst is not None:
            rule(self.dst, x, y, end, y, col)

    def add(self, cmd, x, y, w, h, label, side=None):
        self.items.append((cmd, (x, y, w, h), label, *([side] if side else [])))

    def act(self, cmd, label, x=847, w=374, side="ENTER"):
        self.add(cmd, x, 680, w, 56, label, side)

    def title(self, s, sub=""):
        self.t(s, 51, 193, 38, "title", INK, width=630)
        self.t(sub, 1220, 193, 16, "code", TEAL, "right", 523, 1)

    def base(self):
        b, c = self.b, self.c
        p = b.page
        setup = p in ("found", "replace-career")
        if self.dst is not None:
            drawing_board(
                self.dst,
                f"GP1   /   v{__version__}" if setup else f"SEASON   {current().year - FIRST + 1:02}" + (" / 33" if current().year <= LAST else "   /   OPEN"),
                "CAREER   /   " + SHEETS[p],
            )
        if p == "simulation":
            if b.suspended:
                back = ("keep-session", "ESC  KEEP") if b.discarding else ("garage", "ESC  GARAGE")
            else:
                back = ("stop", "SUSPEND   ESC" if c.world else "STOP   ESC")
        elif p == "found":
            back = ("office" if c else "garage", "ESC  BACK")
        elif p == "office":
            back = ("garage", "ESC  GARAGE")
        elif p == "supply":
            back = b.supply.back()
        elif p == "lab":
            back = b.lab.back()
        elif p == "staff":
            back = b.staff.back()
        elif p == "mechanics":
            back = b.mechanics.back()
        elif p == "factory":
            back = b.factory.back()
        elif p == "research":
            back = b.research.back()
        elif p == "materials":
            back = b.materials.back()
        elif p == "parts":
            back = b.parts.back()
        elif p == "technical":
            back = b.technical.back()
        elif p == "strategists":
            back = b.strategists.back()
        else:
            back = (
                {
                    "offer": "market",
                    "proposal": "works",
                    "replace-career": "found",
                    "annual": "honours",
                }.get(p, "office"),
                "ESC  BACK",
            )
        self.add(back[0], 51, 687, 168, 43, back[1])
        self.line(668, 23, 1257, INK)
        if p in TABS and p != "staff":
            x = 51
            for cmd, (label, width) in TABS.items():
                self.add(cmd, x, 98, width, 45, label)
                x += width + 6
            self.t("AVAILABLE", 1048, 121, 15, "code", DIM)
            self.t(_money(c.available), 1218, 121, 29, "title", TEAL, "right")
            self.line(157, 51, 1220, INK)
        if p == "supply":
            b.supply.render(self)
        elif p == "lab":
            b.lab.render(self)
        elif p == "staff":
            b.staff.render(self)
        elif p == "mechanics":
            b.mechanics.render(self)
        elif p == "factory":
            b.factory.render(self)
        elif p == "research":
            b.research.render(self)
        elif p == "materials":
            b.materials.render(self)
        elif p == "parts":
            b.parts.render(self)
        elif p == "technical":
            b.technical.render(self)
        elif p == "strategists":
            b.strategists.render(self)
        else:
            getattr(self, p.replace("-", "_"))()
        if b.dirty:
            self.add("retry-save", 236, 687, 155, 43, "RETRY SAVE")
            self.t("Unsaved changes", 408, 710, 16, "code", RED)
        elif b.notice:
            self.t(b.notice, 236, 710, 16, "code", TEAL, width=236 if p == "works" else 579)

    def hint(self, msg, width=578):
        if not self.b.dirty and not self.b.notice:
            self.t(msg, 236, 710, 16, "code", DIM, width=width)

    def found(self):
        b = self.b
        self.box(51, 98, 1170, 159, PAINTS[b.paint][1])
        self.t("GRAND PRIX ONE    /    1967 TO 1999", 78, 134, 17, "code", BRASS, spacing=2)
        self.t("FOUND YOUR TEAM", 76, 189, 61, "title", WHITE)
        self.t("2 CARS     /     12 GRANDS PRIX PER YEAR", 78, 233, 16, "code", WHITE, spacing=1)
        if self.dst is not None:
            draw_car(self.dst, (973, 177), 76, 0, number=7)
        self.t("CONSTRUCTOR", 52, 304)
        self.add("name", 246, 278, 397, 51, "")
        self.t("Click to edit   /   14 characters", 663, 303, 16, "code", DIM)
        self.t("PAINT", 52, 372)
        for i in range(4):
            self.add(f"paint-{i}", 246 + i * 174, 351, 164, 43, PAINTS[i][0].upper())
        self.t("BACKGROUND", 52, 456)
        for i, (name, cash, _) in enumerate(ORIGINS):
            x = 246 + i * 328
            self.add(f"origin-{i}", x, 419, 319, 48, name.upper() + "    £" + str(cash) + "k")
            self.t(
                ("440 hp   /   600 kg", "440 hp   /   592 kg", "456 hp   /   600 kg   /   -7% wear")[i],
                x + 159,
                487,
                16,
                "code",
                TEAL,
                "center",
                310,
            )
        self.line(512)
        self.t("RACE LENGTH", 52, 551)
        for j, n in enumerate(DISTANCES):
            self.add(f"length-{n}", 246 + j * 74, 530, 66, 42, str(n))
        self.t("LAPS", 773, 552, 16, "code", DIM)
        self.t("DAMAGE", 876, 552)
        self.add("damage-normal", 969, 530, 125, 42, "NORMAL")
        self.add("damage-off", 1103, 530, 117, 42, "OFF")
        self.t("WEATHER", 52, 618)
        for i, mode in enumerate(MODES):
            self.add("climate-" + mode, 246 + i * 163, 595, 155, 45, mode.upper())
        self.t("Random varies by race.", 918, 619, 16, "code", DIM)
        self.add("files", 232, 687, 174, 43, "FILES   F12")
        if b.issue:
            self.t(b.issue, 1215, 375, 14, "code", RED, "right", 252)
        self.add("full-career", 531, 680, 302, 56, "FULL CAMPAIGN   F4")
        self.act("create", "QUICK CAREER")

    def office(self):
        c, b = self.c, self.b
        n = len(c.season.records)
        col = current().colours[0]
        self.box(51, 177, 755, 222, col)
        self.t(
            ORIGINS[c.origin][0].upper() + f"    /    {c.year}", 75, 209, 16, "code", BRASS, spacing=2
        )
        self.t(c.teams[0].upper(), 74, 262, 59, "title", WHITE, width=427)
        aero = (
            STAGES[c.aero.stage].upper()
            if c.aero.stage
            else ("WINGS AVAILABLE" if c.year >= 1968 else "WINGLESS")
        )
        self.t(f"TYPE {c.year - FIRST + 1:02}   /   {aero}", 76, 313, 17, "code", BRASS, spacing=1)
        design = c.designs[0]
        engine = c.era.engines[0]
        offer = c.supplier
        wear = f"{design.wear * offer.wear:.0%} ENG WEAR" if offer else f"{design.wear:.0%} BASE WEAR"
        unit = f"{engine.litres:.1f} L {engine.code}" + (" TURBO" if engine.turbo else " N/A")
        if 1977 <= c.year <= 1983:
            floor = "FLAT FLOOR" if c.year == 1983 else "TUNNELS" if c.ground.tunnels else "FLOOR"
            self.add("ground", 425, 344, 149, 40, f"{floor}  F")
            self.add("era", 583, 344, 200, 40, f"{unit}  Y")
        else:
            self.add("era", 534, 344, 249, 40, f"{unit}   Y")
        if any(c.materials.fitted) or any(i is not None for i in c.research.fitted):
            for i in (0, 1):
                car = c.design_for(i)
                spec = f"0{i + 7}   {c.era.peak(0, car.hp)} hp   {car.kg} kg   {car.wear * c.era.wear_factor(0):.0%} wear"
                self.t(spec, 76, 352 + 24 * i, 16, "code", WHITE, width=328)
        else:
            self.t(
                f"{c.era.peak(0, design.hp)} hp PEAK  {design.kg} kg  {wear}",
                76, 367, 17, "code", WHITE, width=328,
            )
        self.add("files", 625, 193, 157, 33, "FILES   F12")
        if self.dst is not None:
            draw_car(self.dst, (647, 283), 59, 0, number=7)
        for i, deal in enumerate(c.market.seats[:2]):
            y = 420 + i * 109
            self.box(51, y, 755, 99, WHITE)
            self.box(51, y, 7, 99, col)
            self.t(f"0{i + 7}", 76, y + 49, 44, "title", col)
            if deal:
                d = c.market.drivers[deal.driver]
                leader = c.market.leader
                role = (
                    "EQUAL STATUS" if leader == -1 else "NO. 1 DRIVER" if i == leader else "NO. 2 DRIVER"
                )
                self.t(d.name.upper(), 154, y + 34, 28, "title", INK, width=292)
                self.t(role, 569, y + 34, 15, "code", TEAL, "right")
                self.t(
                    f"£{deal.salary}k / YEAR    + £{deal.bonus}k / WIN    {deal.years} YR LEFT",
                    154,
                    y + 69,
                    15,
                    "code",
                    DIM,
                )
                self.add(
                    f"candidate-{d.id}", 585, y + 28, 199, 44, "REVIEW DEAL" if c.winter else "CONTRACT"
                )
            else:
                self.t("VACANT SEAT", 154, y + 35, 27, "title", RED)
                self.t("Choose a driver from the market.", 154, y + 69, 16, "code", DIM)
                self.add(f"recruit-{i}", 585, y + 28, 199, 44, "SIGN DRIVER")
        self.add("mechanics", 51, 634, 153, 29, "PIT CREW   U")
        self.add("strategists", 211, 634, 170, 29, "STRATEGIST   I")
        self.add("technical", 388, 634, 174, 29, "TECHNICAL   G")
        self.add("parts", 569, 634, 132, 29, "PARTS   F7")
        self.add("materials", 708, 634, 174, 29, "MATERIALS  F6")
        self.add("factory", 889, 634, 151, 29, "FACTORY   V")
        self.add("research", 1047, 634, 174, 29, "RESEARCH   R")
        self.box(826, 177, 395, 451)
        complete = c.season.complete
        self.t(
            "WINTER" if c.winter else "YEAR END" if complete else f"ROUND  {n + 1:02} / 12",
            850,
            210,
            17,
            "code",
            BRASS,
            spacing=2,
        )
        self.t(
            "PRE-SEASON"
            if c.winter
            else "FINAL TABLE"
            if complete
            else c.season.calendar[n].replace("_", " ").upper(),
            849,
            257,
            38,
            "title",
            WHITE,
            width=347,
        )
        self.line(295, 850, 1196, DIM)
        rows = [
            ("Funds", _money(c.funds)),
            ("Reserved", _money(c.reserved)),
            ("Available", _money(c.available)),
        ]
        if c.winter:
            rows += [("Drivers signed", f"{2 - c.market.seats[:2].count(None)} / 2")]
        else:
            rows += [("Constructors", f"P{c.position}" if n else "--")]
        name = offer.name + (" Works" if offer.works else " Customer") if offer else "Standard"
        rows.append(("Engine supply", name))
        for i, (title, value) in enumerate(rows):
            self.t(title, 850, 320 + i * 35, 19, "strong", WHITE)
            self.t(value, 1196, 320 + i * 35, 19, "code", MINT, "right", 202)
        self.line(484, 850, 1196, DIM)
        if any(row and not c.parts.find(i, car) for i, row in enumerate(c.parts.rows) for car in ("07", "08")):
            status = "Loan equipment in use   /   F7"
        elif any(t and t.condition < 500 for t in c.materials.fitted) and not complete:
            status = "Tub below half life   /   F6"
        elif len(c.factory.jobs) > 1:
            status = f"{len(c.factory.jobs)} in build   /   Next R{c.pending[1] + 1:02}"
        elif c.pending:
            project = project_label(c.pending[0])
            status = f"{project} ready R{c.pending[1] + 1:02}"
        elif any(not p.inspected and p.location == "Stores" for row in c.parts.rows for p in row):
            status = "Parts awaiting inspection   F7"
        elif any(c.research.studies) and not complete:
            count = sum(i is not None for i in c.research.fitted)
            status = f"Research   R    /    {count} of 2 cars fitted"
        elif c.year == 1968 and not c.aero.stage and not complete:
            status = "New proposal   /   Wings   W"
        elif c.year == 1969 and n <= 2:
            status = "R03   /   Low mounts mandatory"
        elif c.winter:
            status = "Winter upgrades fit immediately."
        elif complete:
            status = "Both titles decided."
        elif c.season.checkpoint:
            status = "Weekend saved."
        else:
            status = "Workshop available."
        self.t(status, 850, 516, 17, "code", WHITE, width=342)
        if c.can_simulate:
            self.add("delegate", 849, 552, 349, 50, "DELEGATE RACES")
        elif not c.winter:
            self.add("calendar", 849, 552, 349, 50, "SEASON DESK")
        else:
            self.add("accounts", 849, 552, 349, 50, "TRANSFER NEWS")
        if c.winter:
            if None in c.market.seats[:2]:
                self.act("market", "DRIVER MARKET")
            else:
                self.act("register", "ENTER SEASON")
        elif complete:
            if c.year == LAST:
                self.act("archive", "CAREER HISTORY")
            else:
                self.act("close-year", "WINTER " + str(c.year + 1))
        else:
            self.act("calendar", "SEASON DESK")
        if not b.notice and not b.dirty:
            self.add("found", 228, 687, 117, 43, "NEW CAREER")
            if not c.season.suspension_locked:
                self.add("suspension", 353, 687, 125, 43, "SUSPENSION S")
                self.add("brake-setup", 486, 687, 105, 43, "BRAKES F2")
                self.add("gear-setup", 599, 687, 101, 43, "GEARS F3")
            self.add("inspect", 708, 687, 127, 43, "INSPECT 3D J")

    def market(self):
        c = self.c
        m = c.market
        self.t("DRIVER MARKET" if c.winter else "DRIVER REGISTER", 51, 195, 35, "title")
        if c.winter:
            self.t("OFFER SEAT", 605, 195, 16, "code", DIM)
            for i, deal in enumerate(m.seats[:2]):
                n = m.drivers[deal.driver].entry.short if deal else "VACANT"
                self.add(f"seat-{i}", 732 + 247 * i, 173, 239, 44, f"0{i + 7}   {n}")
        else:
            self.t("Contracts reopen in winter.", 1217, 195, 17, "code", TEAL, "right")
        self.box(51, 232, 1170, 31)
        for x, label in [
            (65, "DRIVER"),
            (262, "AGE"),
            (327, "EMPLOYER"),
            (521, "LATEST RESULT" if c.world else "ENGINEER REPORT"),
            (983, "WINS"),
            (1061, "ASK"),
            (1138, "FILE"),
        ]:
            self.t(label, x, 248, 15, "code", WHITE, spacing=1)
        drivers = list(c.roster().values())
        pages = max(1, (len(drivers)+11)//12)
        page = self.b.market_page % pages
        for j, d in enumerate(drivers[page*12:page*12+12]):
            slot = m.seat(d.id)
            y = 280 + j * 32
            if slot in (0, 1):
                self.box(51, y - 16, 1170, 32, current().tint)
            elif j % 2 == 0:
                self.box(51, y - 16, 1170, 32, WHITE)
            self.t(d.name, 65, y, 18, "strong", INK, width=185)
            self.t(d.age, 263, y, 16)
            if slot is not None:
                self.t(c.teams[slot // 2], 327, y, 16, "code", current().colours[slot // 2], width=180)
            else:
                self.t("Free agent", 327, y, 16, "code", DIM)
            self.t(market_note(c, d), 521, y, 16, "code", DIM, width=444)
            self.t(d.wins, 1003, y, 16, "code", INK, "center")
            self.t(_money(d.ask), 1060, y, 16)
            self.t("OPEN  >", 1138, y, 15, "code", TEAL)
            self.add(f"candidate-{d.id}", 51, y - 16, 1170, 32, "")
        self.line(649, 51, 1221, INK)
        if pages > 1:
            self.add(f"market-page-{(page-1)%pages}", 239, 687, 110, 43, "< BACK")
            self.t(f"Page {page+1} / {pages}", 364, 708, 17)
            self.add(f"market-page-{(page+1)%pages}", 524, 687, 110, 43, "NEXT >")
        else:
            self.hint("Select a driver to review terms, fees and results.", 780)
        self.add("office", 1012, 687, 209, 43, "TEAM OFFICE")

    def offer(self):
        b, c = self.b, self.c
        d = b.candidate
        m = c.market
        slot = m.seat(d.id)
        incumbent = m.seats[b.seat]
        self.box(51, 100, 494, 546)
        if self.dst is not None:
            _helmet(self.dst, 295, 211, d.id, 1.23)
        self.t(d.name.upper(), 298, 343, 44, "title", WHITE, "center", 448)
        affiliation = (
            c.teams[slot // 2].upper() + f"   /   {slot + 7:02}" if slot is not None else "FREE AGENT"
        )
        self.t(f"AGE {d.age}   /   {affiliation}", 298, 389, 17, "code", BRASS, "center", 452, 1)
        self.line(424, 75, 520, DIM)
        for i, (v, label) in enumerate(
            ((d.starts, "STARTS"), (d.wins, "WINS"), (d.podiums, "PODIUMS"), (d.titles, "TITLES"))
        ):
            x = 129 + i * 112
            self.t(v, x, 466, 32, "title", WHITE, "center")
            self.t(label, x, 504, 14, "code", MINT, "center")
        self.t("LATEST RESULT" if c.world else "ENGINEER REPORT", 76, 563, 15, "code", BRASS, spacing=1)
        self.t(market_note(c, d), 76, 605, 18, "strong", WHITE, width=445)
        if not c.winter:
            deal = m.seats[slot] if slot is not None else None
            self.t("SIGNED CONTRACT" if deal else "FREE AGENT", 583, 150, 39, "title")
            rows = (
                [
                    ("Annual salary", _money(deal.salary)),
                    ("Win bonus", _money(deal.bonus)),
                    ("Years left", deal.years),
                ]
                if deal
                else [("Salary request", _money(d.ask))]
            )
            rows += [("Career poles", d.poles), ("Career points", d.points)]
            for i, (title, v) in enumerate(rows):
                self.line(207 + i * 68, 583)
                self.t(title, 583, 240 + i * 68, 21, "strong")
                self.t(v, 1212, 240 + i * 68, 22, "code", TEAL, "right")
            self.t("Transfer window closed.", 583, 614, 20, "strong", RED)
            self.act("office", "TEAM OFFICE")
            return
        q = c.driver_quote(*b.terms)
        self.t("RENEW CONTRACT" if slot == b.seat else "CONTRACT OFFER", 583, 137, 40, "title")
        self.t(f"CAR  0{b.seat + 7}", 1213, 137, 24, "code", TEAL, "right")
        target = (
            "Vacant seat"
            if not incumbent
            else ("Retain " if slot == b.seat else "Replace ") + m.drivers[incumbent.driver].name
        )
        self.t(target, 584, 188, 17, "code", DIM)
        self.t(f"ASK   {_money(d.ask)} / YR", 1216, 188, 17, "code", DIM, "right")
        for j, (title, attr, value) in enumerate(
            [
                ("Salary / year", "salary", _money(b.salary)),
                ("Bonus / win", "bonus", _money(b.bonus)),
                ("Duration", "years", f"{b.years} YR"),
            ]
        ):
            y = 249 + j * 66
            self.line(y - 33, 584)
            self.t(title, 583, y, 21, "strong")
            for k, v in enumerate((-5, -1, 1, 5)):
                if abs(v) == 5 and j:
                    continue
                self.add(f"{attr}:{v}", 849 + (0, 58, 250, 308)[k], y - 21, 52, 42, f"{v:+}")
            self.t(value, 1030, y, 24, "code", INK, "center")
        self.line(414, 584)
        for i, (name, value) in enumerate(
            (
                ("Buyout", q.buyout),
                ("Release fee", q.severance),
                ("Cash left", c.balance_after(b.seat, q)),
            )
        ):
            x = 583 + i * 216
            self.t(name.upper(), x, 446, 15, "code", DIM)
            self.t(_money(value), x, 484, 26, "title", RED if value < 0 else INK)
        self.box(583, 520, 638, 110, WHITE)
        issue = c.future_issue(b.seat, q, b.years) if q.accepted else ""
        ok = q.accepted and not issue and c.balance_after(b.seat, q) >= 0
        self.t(
            issue or ("Insufficient funds." if q.accepted and not ok else q.message),
            603,
            552,
            22,
            "strong",
            TEAL if ok else RED,
            width=394,
        )
        self.t(
            "Cash left allows for both seats, bonuses and factory costs.",
            603,
            598,
            15,
            "code",
            DIM,
            width=591,
        )
        if not q.accepted and b.salary < q.counter <= 84:
            self.add("match", 1017, 535, 183, 40, "MATCH ASK")
        if ok:
            self.act("sign", "SIGN CONTRACT")
        self.hint("Career statistics cover completed seasons.")

    def works(self):
        c = self.c
        self.title(
            "DEVELOPMENT",
            "WINTER    /    IMMEDIATE FIT" if c.winter else f"ACTIVE PROJECTS    {len(c.factory.jobs)} / {c.factory.slots}",
        )
        self.box(51, 232, 1170, 193, BLUE)
        if self.dst is not None:
            for x in range(75, 1215, 24):
                rule(self.dst, x, 233, x, 423, (34, 76, 100))
            for y in range(247, 424, 24):
                self.line(y, 52, 1220, (34, 76, 100))
            draw_car(self.dst, (372, 331), 84, 0, number=7)
            for x, y, end, ey in [(257, 317, 145, 271), (449, 349, 544, 384)]:
                pg.draw.circle(self.dst, WHITE, (x, y), 4)
                rule(self.dst, x, y, end, ey, WHITE)
            self.t(c.era.engines[0].code, 101, 269, 18, "code", WHITE)
            self.t("CHASSIS", 555, 386, 16, "code", WHITE)
            brakes = material_for(c.year, c.designs[0].reliability)
            self.t(f"{brakes.upper()} DISCS", 81, 389, 16, "code", BRASS)
        upgrade, extra = development(c.year, c.designs[0].reliability)
        gain_text = f"Less wear + {upgrade.lower()} brakes" if extra else "-7% of base wear and fault stress"
        for x, label in [(690, "WORKS"), (896, "BASE HP"), (1009, "MASS"), (1128, "WEAR")]:
            self.t(label, x, 267, 15, "code", CHALK)
        for i, d in enumerate(c.designs):
            colour = BRASS if i == 0 else WHITE
            y = 306 + i * 40
            for x, v in [
                (690, c.teams[i]),
                (896, f"{d.hp} hp"),
                (1009, f"{d.kg} kg"),
                (1128, f"{d.wear:.0%}"),
            ]:
                self.t(v, x, y, 18, "code", colour, width=194)
        for j, (k, title, gain) in enumerate(
            zip(
                DEPARTMENTS,
                [f"{c.era.engines[0].code} ENGINE", "CHASSIS", "RELIABILITY"],
                ["+8 hp to base output", "-4 kg and +0.6% grip", gain_text],
            )
        ):
            x = 51 + j * 393
            level = getattr(c.designs[0], k)
            self.box(x, 444, 384, 203, WHITE)
            self.t(title, x + 17, 478, 27, "title")
            self.t(f"{level} / 8", x + 365, 478, 18, "code", TEAL, "right")
            for a in range(8):
                self.box(x + 18 + 44 * a, 507, 40, 7, current().colours[0] if a < level else LINE)
            self.t(gain, x + 17, 544, 17, "strong", DIM, width=353)
            due = c.due_round(k)
            if due:
                self.t(f"IN BUILD    /   FIT R{due:02}", x + 19, 603, 18, "code", RED)
            else:
                self.add(
                    "develop-" + k,
                    x + 17,
                    580,
                    350,
                    48,
                    f"{j+1}   PROPOSAL    /    " + _money(c.price(k)) if level < 8 else "AT LIMIT",
                )
        if not self.b.dirty and not self.b.notice:
            self.add("parts", 236, 687, 239, 43, "PARTS   F7")
        self.add("research", 484, 687, 159, 43, "RESEARCH   R")
        self.add("factory", 652, 687, 160, 43, "FACTORY   V")
        self.add("technical", 821, 687, 180, 43, "TECHNICAL OFFICE   G")
        self.add("office", 1010, 687, 211, 43, "TEAM OFFICE")

    def proposal(self):
        b, c = self.b, self.c
        part, design = b.part, c.designs[0]
        j = DEPARTMENTS.index(part)
        level = getattr(design, part)
        q = c.quote(part, b.method)
        target = min(8, level + q.levels)
        after = replace(design, **{part: target})
        title = [f"{c.era.engines[0].code} ENGINE", "CHASSIS", "RELIABILITY"][j]
        change = [
            f"{design.hp} hp   >   {after.hp} hp   /   BASE OUTPUT",
            f"{design.kg} kg   >   {after.kg} kg   /   +{100 * (after.grip - design.grip):.1f}% GRIP",
            f"{design.wear:.0%}   >   {after.wear:.0%} WEAR   /   {material_for(c.year, target).upper()} DISCS",
        ][j]
        self.box(51, 100, 1170, 171, BLUE)
        if self.dst is not None:
            for x in range(676, 1220, 23):
                rule(self.dst, x, 101, x, 269, (36, 78, 101))
            for y in range(115, 270, 23):
                self.line(y, 652, 1220, (36, 78, 101))
            draw_car(self.dst, (933, 187), 77, 0, number=7)
        self.t(f"CARS 07 & 08    /    LEVEL {level} TO {target}", 77, 131, 16, "code", CHALK, spacing=1)
        self.t(title, 75, 184, 54, "title", WHITE, width=551)
        self.t(change if level < 8 else "AT DEVELOPMENT LIMIT", 78, 239, 19, "code", BRASS, width=540)
        self.t("CHOOSE A BUILD", 51, 302, 22, "title")
        self.t(f"{_money(c.available)} AVAILABLE AFTER RESERVES", 1220, 302, 16, "code", TEAL, "right")
        for i, method in enumerate(METHODS):
            self.build_option(i, c.quote(part, method), level)
        office = c.technical
        self.t("TECHNICAL DIRECTOR", 52, 520, 15, "code", DIM, spacing=1)
        self.t("CHIEF DESIGNER", 445, 520, 15, "code", DIM, spacing=1)
        self.t("WORKS COHESION", 838, 520, 15, "code", DIM, spacing=1)
        self.t(office.director.name.upper(), 51, 549, 25, "title", width=366)
        self.t(office.designer.name.upper(), 444, 549, 25, "title", width=366)
        self.t(f"{office.cohesion}%", 838, 549, 24, "title", TEAL)
        self.box(913, 545, 307, 7, LINE)
        self.box(913, 545, round(307 * office.cohesion / 100), 7, TEAL)
        self.t(f"Project planning    {office.planning}/100", 52, 580, 16, "code", TEAL)
        self.t(f"{part.title()}    {office.designer.ratings[j]}/100", 445, 580, 16, "code", TEAL)
        self.t("Experience grows on delivery", 838, 580, 16, "code", TEAL)
        self.line(606)
        blocked = c.blockers(part, b.method)
        extra = f"   Includes {_money(q.conversion)} for brake conversion." if q.conversion else ""
        self.t(blocked or f"After approval   {_money(c.available - q.cost)} available.{extra}",
               52, 635, 19, "strong", RED if blocked else INK, width=1160)
        self.hint("1 / 2 / 3   Select build     Esc   Back")
        if not blocked:
            self.act("approve", "APPROVE BUILD")

    def build_option(self, i, q, level):
        x = 51 + 393 * i
        selected = q.method == self.b.method
        ink, sub = (WHITE, MINT) if selected else (INK, DIM)
        self.box(x, 329, 384, 156, TEAL if selected else WHITE)
        self.box(x, 329, 384, 156, INK if selected else LINE, 1)
        self.box(x, 329, 6, 156, GOLD if selected else LINE)
        self.t(f"{i + 1}   {METHODS[q.method].upper()}", x + 19, 359, 25, "title", ink)
        self.line(385, x + 20, x + 365, CHALK if selected else LINE)
        if self.c.winter and q.method == "fast":
            detail, note = "In season only", "Winter fit is already immediate"
        elif level + q.levels > 8:
            detail, note = "Beyond level 8", "Development limit"
        else:
            self.t(_money(q.cost), x + 365, 359, 23, "code", ink, "right")
            due = len(self.c.season.records) + self.c.project_rounds(q.part, q.rounds) + 1
            fit = "Winter fit" if self.c.winter else f"Fit R{due:02}" if due <= len(CALENDAR) else "Too late to fit"
            detail = f"+{q.levels} level{'s' if q.levels > 1 else ''}    /    {fit}"
            note = {
                "standard": "Regular workshop rate",
                "fast": f"{_money(q.difference)} rush premium",
                "twin": f"Save {_money(-q.difference)} over separate builds",
            }[q.method]
        self.t(detail, x + 20, 414, 19, "strong", ink)
        self.t(note, x + 20, 455, 17, "code", sub, width=348)
        self.add("method-" + q.method, x, 329, 384, 156, "")

    def accounts(self):
        c, b = self.c, self.b
        self.title("TEAM LEDGER", "CASH AND TRANSFER NEWS")
        vals = [
            ("FUNDS", c.funds),
            ("SALARIES", sum(d.salary for d in c.market.seats[:2] if d)),
            ("MAX BONUSES", sum(12 * d.bonus for d in c.market.seats[:2] if d)),
            ("OPEN SEATS", 20 * c.market.seats[:2].count(None)),
            ("FACTORY", c.factory.overhead),
            ("AVAILABLE", c.available),
        ]
        self.box(51, 231, 1170, 100)
        for i, (title, n) in enumerate(vals):
            x = 73 + 193 * i
            self.t(title, x, 259, 15, "code", MINT)
            self.t(_money(n), x, 298, 28, "title", WHITE)
        lines = [("MARKET", v) for v in c.market.news] + [("BOOKS", v) for v in reversed(c.journal)]
        start = b.log_page * 8
        for i, (kind, line) in enumerate(lines[start : start + 8]):
            y = 362 + i * 39
            self.line(y + 19)
            self.t(kind, 56, y, 16, "code", RED if kind == "MARKET" else TEAL)
            self.t(line, 186, y, 18, "code", INK, width=1009)
        if b.log_page:
            self.add("later", 865, 687, 171, 43, "NEWER")
        if start + 8 < len(lines):
            self.add("earlier", 1050, 687, 171, 43, "OLDER")
        self.hint(f"Pay and factory costs due {_money(c.due)}. Core factory grant £15k.")

    def annual(self):
        c, b = self.c, self.b
        y = c.history[b.old] if b.old is not None else c.review()
        self.t("CONTRACTS AND DEVELOPMENT", 51, 132, 40, "title")
        self.t(
            f"PRIZE {_money(y.prize)}    /    BALANCE {_money(y.balance)}",
            1218,
            132,
            17,
            "code",
            TEAL,
            "right",
        )
        self.box(51, 177, 1170, 38)
        if current().year >= 1968:
            self.t("WINGS", 490, 196, 15, "code", WHITE)
        for x, label in [
            (66, "CAR"),
            (132, "TEAM"),
            (350, "DRIVER"),
            (579, "SALARY"),
            (701, "WIN"),
            (795, "TERM"),
            (913, "HP"),
            (1019, "KG"),
            (1120, "WEAR"),
        ]:
            self.t(label, x, 196, 16, "code", WHITE)
        grid = None
        if y.supplier_keys[0]:
            grid = EraGrid(min(current().year, LAST), y.turbo_rounds[-1], y.supplier_keys)
        for i, (name, deal) in enumerate(zip(y.names, y.contracts)):
            cy = 234 + i * 36
            if i < 2:
                self.box(51, cy - 18, 1170, 36, current().tint)
            self.line(cy + 18)
            d = y.designs[i // 2]
            self.t(f"{7 + i:02}", 66, cy)
            self.t(current().teams[i // 2], 132, cy, 18, "strong", current().colours[i // 2])
            self.t(name, 350, cy, 18, "strong", width=130)
            if current().year >= 1968:
                self.t(trim(current().wings[i]), 490, cy, 16, "code", TEAL)
            for x, v in [
                (580, _money(deal["salary"])),
                (701, _money(deal["bonus"])),
                (795, f"{deal['years']} YR"),
                (913, grid.peak(i // 2, d.hp) if grid else d.hp),
                (1019, d.kg),
                (1120, f"{d.wear * grid.wear_factor(i // 2):.0%}" if grid else f"{d.wear:.0%}"),
            ]:
                self.t(v, x, cy)
        if grid:
            self.t("ENGINE SUPPLIERS", 53, 451, 15, "code", TEAL, spacing=1)
            for i, o in enumerate(grid.contracts):
                tier = "Works" if o.works else "Customer"
                self.t(f"{c.teams[i]}   /   {o.name} {tier}", 265 + 320 * i,
                       451, 15, "code", DIM, width=308)
        self.t("FROM THE LEDGER", 53, 495, 16, "code", TEAL, spacing=1)
        if any(y.ground_rounds):
            self.t("FLOORS BY ROUND", 53, 475, 15, "code", TEAL, spacing=1)
            heights = "  ".join(
                "".join("LSH"[ride] for ride in entry.ride)
                if entry and entry.tunnels else "--" if entry else "??"
                for entry in y.ground_rounds
            )
            self.t(heights + "    L LOW   S STANDARD   H HIGH   -- PLAIN", 1217, 475, 15, "code", DIM, "right")
        if any(v is not None for v in y.turbo_rounds):
            label = "ENGINES BY ROUND    " + "  ".join(
                "T" if v else "A" if v is False else "-" for v in y.turbo_rounds
            )
            self.t(label + "     T TURBO   A ATMOSPHERIC", 1217, 495, 15, "code", DIM, "right")
        start = b.log_page * 4
        for j, line in enumerate(y.journal[start : start + 4]):
            self.t(line, 53, 532 + j * 34, 17, "code", INK, width=1150)
        if start:
            self.add("later", 865, 687, 171, 43, "PREVIOUS")
        if start + 4 < len(y.journal):
            self.add("earlier", 1050, 687, 171, 43, "NEXT")
        self.hint("Contract terms and final specifications for this season.")

    def archive(self):
        c, b = self.c, self.b
        years = c.history + ([c.review()] if c.season.complete else [])
        start = b.archive_page * 8
        if c.world:
            from .paddock.legacy import assess

            report = assess(c)
            wins, titles, drivers = report.wins, len(report.teams), len(report.drivers)
        else:
            wins = sum(sum(row.wins for row in y.season.standings() if row.index < 2) for y in years)
            titles = sum(s.constructor == 0 for s in years)
            drivers = sum(s.season.standings()[0].index < 2 for s in years)
        self.title("CAREER HISTORY", c.teams[0].upper())
        self.box(51, 230, 1170, 91)
        for i, (name, value) in enumerate(
            [
                ("SEASONS", len(years)),
                ("TEAM WINS", wins),
                ("DRIVER TITLES", drivers),
                ("TEAM TITLES", titles),
            ]
        ):
            x = 74 + 291 * i
            self.t(name, x, 255, 15, "code", MINT, spacing=1)
            self.t(value, x, 294, 29, "title", WHITE)
        for x, name in [
            (54, "YEAR"),
            (166, "DRIVERS' CHAMPION"),
            (440, "CONSTRUCTOR"),
            (672, "OUR DRIVERS"),
            (1044, "POS"),
            (1137, "PTS"),
        ]:
            self.t(name, x, 350, 16, "code", DIM)
        if not years:
            self.t(
                "Complete your first season to open the records.",
                640,
                484,
                25,
                "strong",
                TEAL,
                "center",
            )
        for j, y in enumerate(years[::-1][start : start + 8]):
            idx = len(years) - 1 - start - j
            cy = 389 + 35 * j
            pos, stats = next((k, r) for k, r in enumerate(y.season.standings(True), 1) if r.index == 0)
            if pos == 1:
                self.box(51, cy - 16, 1170, 33, current().tint)
            self.line(cy + 17)
            self.t(FIRST + idx, 55, cy, 19, "code", TEAL)
            self.t(y.champion, 166, cy, 18, "strong")
            reg = y.season.register
            self.t((reg.teams if reg else c.teams)[y.constructor], 440, cy, 18, "strong",
                   (reg.colours if reg else current().colours)[y.constructor], width=222)
            self.t(" / ".join(n.split()[-1] for n in y.names[:2]), 672, cy, 17)
            self.t(f"P{pos}", 1044, cy)
            self.t(stats.points, 1137, cy)
            self.t(">", 1190, cy, 20, "code", TEAL)
            self.add(f"past-{idx}", 51, cy - 16, 1170, 33, "")
        self.hint("Select a year to open the original standings and results.")
        if b.archive_page:
            self.add("later", 865, 687, 171, 43, "NEWER")
        if start + 8 < len(years):
            self.add("earlier", 1050, 687, 171, 43, "OLDER")

    def register(self):
        c = self.c
        self.t("CHAMPIONSHIP ENTRY", 51, 148, 47, "title")
        self.t(
            f"{c.season.laps} LAPS    /    {c.season.weather.upper()}    /    DAMAGE {c.season.reliability.upper()}",
            1219,
            149,
            17,
            "code",
            TEAL,
            "right",
        )
        self.box(51, 202, 1170, 42)
        for x, v in ((76, "TEAM"), (386, "DRIVER"), (743, "CONTRACT"), (964, "CAR")):
            self.t(v, x, 223, 16, "code", WHITE, spacing=1)
        for i, deal in enumerate(c.market.seats):
            team = i // 2
            y = 269 + 47 * i
            if not i % 2:
                self.box(51, y - 23, 1170, 47, WHITE)
            self.box(51, y - 23, 8, 47, current().colours[team])
            self.t(c.teams[team], 76, y, 21, "strong", current().colours[team])
            self.t(f"{7 + i:02}", 386, y, 18)
            self.t(
                c.market.drivers[deal.driver].name if deal else "Rival signing pending",
                451,
                y,
                20,
                "strong",
            )
            self.t(f"{deal.years} YR" if deal else "--", 743, y, 18)
            car = c.designs[team]
            self.t(f"{c.era.peak(team, car.hp)} hp   /   {car.kg} kg", 964, y, 17)
        self.line(542)
        self.t("TEAM STATUS", 52, 572)
        for i, label in enumerate(("EQUAL STATUS", "07 NUMBER ONE", "08 NUMBER ONE")):
            self.add(f"status:{i - 1}", 242 + 187 * i, 552, 177, 40, label)
        leader = c.market.leader
        explanation = (
            "Both drivers have equal status when you give team orders."
            if leader == -1
            else f"Car {7 + leader:02} is promised priority. Orders favouring car {8 - leader:02} can strain that agreement."
        )
        broken = [a.name for a in c.world.contracts.agreements
                  if a.state == "Signed" and a.terms.role(a.seat) not in (None, leader)] if c.world else []
        if broken:
            explanation = "This status breaches the agreement with " + " and ".join(broken) + "."
        self.t(explanation, 52, 615, 19, "strong", RED if broken else TEAL, width=1165)
        self.t(
            "Registration locks the line-up and team status for all 12 rounds. Rivals will fill empty seats.",
            52,
            645,
            17,
            "code",
            DIM,
        )
        self.hint(f"Engines   /   {c.supplier.name if c.supplier else 'Standard'}")
        self.add("supply", 632, 687, 199, 43, "ENGINES   F8")
        self.act("lock", "REGISTER CARS")

    def close(self):
        c = self.c
        year = c.review()
        carry = min(CARRY_LIMIT, year.balance)
        self.box(51, 100, 1170, 154)
        self.t("END OF SEASON    /    FINANCIAL REPORT", 76, 135, 16, "code", MINT, spacing=2)
        self.t(c.teams[0].upper() + f"    /    P{c.position}", 76, 201, 48, "title", WHITE, width=728)
        self.t(f"{c.year + 1} BUDGET", 1192, 140, 17, "code", BRASS, "right")
        self.t(_money(carry + SPONSOR + year.prize), 1192, 200, 49, "title", WHITE, "right")
        for i, (label, n) in enumerate(
            [
                ("Wages, bonuses and factory costs", c.due),
                ("Unspent balance", year.balance),
                (f"Retained funds   /   £{CARRY_LIMIT}k limit", carry),
                ("Prize money", year.prize),
                ("Sponsorship", SPONSOR),
            ]
        ):
            y = 292 + i * 52
            self.t(label, 53, y, 20, "strong")
            self.t(_money(n), 1215, y, 21, "code", TEAL, "right")
            self.line(y + 25)
        expiring = [c.market.drivers[d.driver].name for d in c.market.seats[:2] if d.years == 1]
        self.t(
            "Out of contract this winter    /    " + (" and ".join(expiring) or "Neither driver"),
            53,
            568,
            19,
            "strong",
            RED if expiring else TEAL,
        )
        self.t(
            "Retooling winter. All teams lose up to two steps per department."
            if (c.year + 1 - FIRST) % 3 == 0
            else "The current design carries over. Rivals will develop their cars too.",
            53,
            616,
            18,
            "code",
            DIM,
        )
        self.hint("Expired contracts open to rival offers.")
        self.act("advance", "OPEN " + str(c.year + 1))

    def replace_career(self):
        self.box(143, 204, 994, 300)
        self.t("START A NEW CAREER?", 640, 286, 50, "title", WHITE, "center")
        self.t(
            "Your existing career will be archived in the history folder.",
            640,
            368,
            21,
            "strong",
            WHITE,
            "center",
        )
        self.t(
            "Only the new career can be resumed from the garage.", 640, 426, 18, "code", BRASS, "center"
        )
        self.act("confirm-career", "NEW CAREER")

    def delegate(self):
        self.box(51, 100, 1170, 180)
        self.t("DELEGATE RACE MANAGEMENT", 83, 166, 48, "title", WHITE)
        self.t("The pit crew will run qualifying and race both cars.", 83, 232, 21, "strong", MINT)
        for i, s in enumerate(
            [
                "No practice runs. Dry qualifying with three flying laps per driver.",
                "Race weather, normal pace, suggested pit plans and your current car.",
                "Every completed Grand Prix counts and saves automatically.",
                "Esc suspends the session. Ctrl S saves without stopping." if self.c.world else
                "Stop at any time to discard the unfinished round.",
            ]
        ):
            self.t(f"0{i + 1}", 63, 337 + 66 * i, 20, "code", RED)
            self.t(s, 127, 337 + 66 * i, 20, "strong")
            self.line(369 + 66 * i)
        self.add("all", 550, 687, 277, 43, "REST OF SEASON")
        self.act("one", "NEXT RACE")

    def suspended_session(self):
        b, c = self.b, self.c
        state = c.world.interruption
        qualifying = state["kind"] == "qualifying"
        clock = state["ticks"] / 120 if qualifying else state["race"]["race"]["elapsed"]
        session = "QUALIFYING" if qualifying else "GRAND PRIX"
        self.t("SUSPENDED", 1219, 147, 20, "code", RED, "right")
        self.box(51, 192, 1170, 163)
        self.t(session, 80, 237, 18, "code", MINT, spacing=2)
        self.t("Discard this session?" if b.discarding else c.teams[0], 80, 299, 43, "title", WHITE, width=749)
        self.t("SESSION CLOCK", 1193, 237, 18, "code", MINT, "right", spacing=2)
        self.t(lap_time(clock) if clock else "ON GRID", 1193, 299, 39, "code", WHITE, "right")
        if b.discarding:
            self.t("Qualifying and the unfinished race will be reset.", 52, 418, 23, "strong")
            self.t("Earlier results will stay in the championship.", 52, 463, 19, "body")
            self.act("discard-session", "DISCARD ROUND")
            return
        self.t("The crew will manage the rest of the season." if b.multi else
               "The crew will return control after this round.", 52, 408, 24, "strong")
        self.t("On reopening, qualifying is replayed to the saved instant." if qualifying else
               "Cars, pit calls, conditions and driver experience will resume together.", 52, 454, 19, "body")
        if not b.dirty:
            self.add("files", 52, 515, 317, 48, "CAREER FILES    F12")
        if b.multi:
            self.add("end-after-round", 387, 515, 348, 48, "STOP AFTER THIS ROUND")
        if not c.world.ironman:
            self.add("reset-session", 909, 515, 312, 48, "DISCARD ROUND…")
        self.hint("Ironman    /    One rolling save" if c.world.ironman else "Ctrl Shift S    Save a separate copy")
        self.act("resume-session", "RESUME")

    def simulation(self):
        b, c = self.b, self.c
        s = c.season
        j = b.job
        n = len(s.records)
        self.t(
            f"ROUND {n + 1:02}    /    " + c.season.calendar[n].replace("_", " ").upper(), 52, 143, 42, "title"
        )
        if b.suspended:
            self.suspended_session()
            return
        title = "Preparing circuit"
        if j and j.replaying and j.qualifying:
            pct = 100 * j.qualifying.pack.ticks // max(1, j.saved["ticks"])
            title = f"Restoring qualifying   /   {pct}%"
        elif j and j.gp:
            title = f"Grand Prix    /    Lap {j.gp.lap} of {s.laps}"
        elif j and j.qualifying:
            title = "Qualifying"
        self.t(title.upper(), 1219, 147, 20, "code", TEAL, "right")
        self.box(51, 192, 1170, 54)
        for x, label in [(74, "POS"), (184, "DRIVER"), (539, "TEAM"), (886, "LAPS"), (1037, "STATUS")]:
            self.t(label, x, 219, 17, "code", WHITE, spacing=1)
        if j and j.qualifying:
            run = j.gp.race if j.gp else j.qualifying
            for pos, i in enumerate(run.order, 1):
                y = 276 + (pos - 1) * 55
                if i < 2:
                    self.box(51, y - 27, 1170, 54, current().tint)
                self.t(pos, 76, y, 24, "title")
                self.t(current().field[i].name, 184, y, 21, "strong")
                self.t(current().teams[current().owner(i)], 539, y, 21, "strong", current().colour(i))
                self.t(run.timers[i].laps if j.gp else len(run.times[i]), 886, y, 20)
                state = (
                    ("OUT" if i in run.retired else "FINISH" if run.finish[i] is not None else "RACING")
                    if j.gp
                    else (lap_time(run.best[i]) if run.best[i] else run.status[i])
                )
                self.t(state, 1037, y, 18)
                self.line(y + 27)
        for i in range(12):
            self.box(51 + i * 98, 611, 91, 18, TEAL if i < n else GOLD if i == n else LINE)
        self.hint("Ctrl S   Save     /     Esc   Suspend race" if c.world else
                  "Completed rounds are saved. Stop to cancel this round.")
        self.t("REST OF SEASON" if b.multi else "SINGLE RACE", 1219, 710, 16, "code", TEAL, "right")


def layout(b, dst=None):
    sheet = Sheet(b, dst)
    sheet.base()
    return sheet.items


def controls(b, dst, mouse, items):
    pointer = False
    for cmd, box, label, *side in items:
        rect = pg.Rect(box)
        over = rect.collidepoint(mouse)
        pointer |= over
        if cmd == "name":
            active = b.editing
            bg = TEAL if active and b.select_all else WHITE
            pg.draw.rect(dst, bg, rect)
            pg.draw.rect(dst, TEAL if active or over else INK, rect, 3 if active else 1)
            text(
                dst,
                b.name + ("|" if active and not b.select_all else ""),
                rect.x + 14,
                rect.centery,
                24,
                "strong",
                WHITE if bg == TEAL else INK,
                max_w=rect.width - 28,
            )
        elif not label:
            if over:
                pg.draw.rect(dst, TEAL, rect, 2)
        elif cmd.startswith("paint-"):
            i = int(cmd[-1])
            pg.draw.rect(dst, PAINTS[i][1], rect)
            text(dst, label, *rect.center, 16, "code", WHITE, "center", rect.w - 10)
            if i == b.paint or over:
                pg.draw.rect(dst, GOLD if i == b.paint else INK, rect.inflate(6, 6), 3)
        elif cmd.startswith("status:"):
            toggle(dst, rect, label, over, cmd == f"status:{b.career.market.leader}")
        elif cmd.startswith("staff:term-"):
            toggle(dst, rect, label, over, cmd == f"staff:term-{b.staff.years}", dark=True)
        elif (cmd in TABS and rect.y == 98) or cmd.startswith(
            ("length-", "damage-", "climate-", "seat-", "origin-")
        ):
            selected = cmd in (
                b.page,
                f"length-{b.laps}",
                "damage-" + b.reliability,
                "climate-" + b.weather,
                f"seat-{b.seat}",
                f"origin-{b.origin}",
            )
            toggle(dst, rect, label, over, selected)
        else:
            button(dst, rect, label, over, bool(side), *side)
    return pointer
