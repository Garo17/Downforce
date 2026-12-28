"""The full campaign office, from the drawing board to the CAD workstation."""

import pygame as pg

from ..car_art import draw_car
from ..career import FIRST, LAST, ORIGINS
from ..draw import INK, WHITE
from ..factory import label as project_label
from ..ground_effect import BAN, DEBUT
from ..identity import identity
from ..technology import STAGES
from .briefs import works_pair
from .ruleset import AMBITIONS
from .sheet import PARCHMENT, TERMINAL, WORKSTATION, Sheet

DESKS = (
    ("office", "OFFICE   O", pg.K_o, 88),
    ("market", "DRIVERS   T", pg.K_t, 102),
    ("staff", "STAFF   P", pg.K_p, 87),
    ("works", "DEVELOPMENT D", pg.K_d, 126),
    ("supply", "ENGINES  F8", pg.K_F8, 106),
    ("lab", "DYNO   F9", pg.K_F9, 86),
    ("aero", "WINGS   W", pg.K_w, 88),
    ("accounts", "LEDGER   B", pg.K_b, 98),
    ("archive", "HISTORY   H", pg.K_h, 112),
    ("paddock", "PADDOCK   F4", pg.K_F4, 122),
    ("files", "FILES   F12", pg.K_F12, 104),
)
FACILITIES = (
    ("mechanics", "PIT CREW   U", pg.K_u, 138),
    ("strategists", "STRATEGIST   I", pg.K_i, 157),
    ("technical", "TECHNICAL   G", pg.K_g, 148),
    ("parts", "PARTS   F7", pg.K_F7, 123),
    ("materials", "MATERIALS   F6", pg.K_F6, 153),
    ("factory", "FACTORY   V", pg.K_v, 140),
    ("research", "RESEARCH   R", pg.K_r, 155),
)
SETUP = (
    ("suspension", "SUSPENSION   S", pg.K_s, 157),
    ("brake-setup", "BRAKES   F2", pg.K_F2, 139),
    ("gear-setup", "GEARS   F3", pg.K_F3, 139),
)


class OfficeSheet(Sheet):
    """Use the career book's action names and primary-button convention."""

    def button(self, cmd, x, y, w, h, caption, key=None, **appearance):
        super().button(cmd, x, y, w, h, caption, key, **appearance)
        if appearance.get("locked"):
            return
        side = ("ENTER",) if key == pg.K_RETURN else ()
        self.items[-1] = (cmd, (x, y, w, h), caption, *side)
        if key is not None:
            self.keys[key] = cmd


def _money(amount):
    return f"{'-' if amount < 0 else ''}£{abs(amount):,}k"


def _paint_ink(paint):
    return INK if pg.Color(*paint).grayscale().r >= 150 else WHITE


def _panel(s, x, y, w, h):
    s.box(x + 2, y + 3, w, h, s.theme.rule)
    s.box(x, y, w, h)
    s.box(x, y, w, h, s.theme.rule, 1)


def _grid(s, x, y, w, h, colour):
    for px in range(x + 14, x + w, 16):
        s.line(px, y + 1, px, y + h - 2, colour)
    for py in range(y + 11, y + h, 16):
        s.line(x + 1, py, x + w - 2, py, colour)


def _schematic(s, x, y, wing, ink, axis):
    """Draw a plan view with separate engine, suspension and wing outlines."""

    def trace(points, colour=ink, closed=True, width=1):
        pg.draw.lines(s.dst, colour, closed, [(x + px, y + py) for px, py in points], width)

    s.line(x + 12, y, x + 372, y, axis)
    s.line(x + 80, y - 58, x + 80, y + 58, axis)
    s.line(x + 310, y - 58, x + 310, y + 58, axis)
    for y0 in (-1, 1):
        for axle, length, tread in ((80, 49, 26), (310, 37, 17)):
            tyre = pg.Rect(x + axle - length // 2, y + y0 * 40 - tread // 2, length, tread)
            pg.draw.rect(s.dst, ink, tyre, width=2, border_radius=4)
            s.line(tyre.x + 5, tyre.centery, tyre.right - 5, tyre.centery, axis)
            trace(((axle - 29, y0 * 14), (axle, y0 * 34), (axle + 40, y0 * 11)), ink, False)
        trace(((83, 12 * y0), (99, 21 * y0), (123, 22 * y0), (145, 13 * y0)), ink, False)
    trace(
        (
            (44, -8),
            (78, -13),
            (157, -19),
            (223, -19),
            (298, -11),
            (351, -7),
            (357, 0),
            (351, 7),
            (298, 11),
            (223, 19),
            (157, 19),
            (78, 13),
            (44, 8),
        ),
        ink,
        True,
        2,
    )
    trace(((161, -9), (210, -9), (221, -5), (221, 5), (210, 9), (161, 9), (151, 0)))
    trace(((92, -8), (140, -8), (149, 0), (140, 8), (92, 8)))
    for px in (105, 115, 125, 135):
        s.line(x + px, y - 7, x + px, y + 7, axis)
    if wing.rear:
        s.box(x + 37, y - 46, 17, 92, ink, 2)
        s.line(x + 46, y - 44, x + 46, y + 44, axis)
    if wing.front:
        for sign in (-1, 1):
            trace(((339, 7 * sign), (359, 7 * sign), (363, 43 * sign), (341, 43 * sign)))


def _drawing(s, wing, paint, frame, sponsors):
    """Present a painted assembly plan or its later CAD schematic."""
    x, y, w, h = 336, 236, 438, 145
    if s.theme is PARCHMENT:
        paper, grid, ink, axis = (225, 234, 224), (204, 220, 212), (43, 85, 84), (146, 172, 166)
    else:
        paper, grid, ink, axis = (21, 36, 57), (34, 57, 78), (151, 222, 243), (68, 116, 145)
    s.box(x, y, w, h, paper)
    _grid(s, x, y, w, h, grid)
    s.box(x, y, w, h, axis, 1)
    if s.theme is PARCHMENT:
        s.line(x + 17, y + 78, x + w - 18, y + 78, axis)
        for px in (x + 15, x + w - 16):
            s.line(px, y + 70, px, y + 86, ink)
        plan = s.dst.subsurface(x + 1, y + 1, w - 2, h - 2)
        draw_car(plan, (w // 2 - 1, 76), 61, 0, number=7, pigment=paint, wing=wing, sponsors=sponsors)
    else:
        _schematic(s, x + 28, y + 79, wing, ink, axis)
    s.box(x + 1, y + 1, w - 2, 18, paper)
    s.write("CAR 07  /  PLAN", x + 12, y + 10, 13, "code", ink, spacing=1)
    s.write(frame.serial, x + w - 12, y + 10, 13, "code", ink, "right", spacing=1)


def _frame_list(s, c, builds):
    shop = c.world.chassis
    s.box(336, 236, 438, 145, (11, 33, 26))
    s.box(336, 236, 438, 145, s.theme.rule, 1)
    s.write("> LIST WORKS CHASSIS", 349, 254, 16, colour=s.theme.accent)
    s.line(348, 268, 761, 268)
    for x, label in ((349, "CAR"), (430, "FRAME"), (589, "CONDITION"), (712, "MASS")):
        s.write(label, x, 286, 14, colour=s.theme.dim)
    for i, row in enumerate(shop.fleet[:2]):
        frame = shop.frames[row]
        y = 316 + 34 * i
        s.line(348, y + 16, 760, y + 16)
        s.write(f"0{i + 7}", 349, y, 17)
        s.write(frame.serial, 430, y, 17)
        condition_colour = s.theme.accent if frame.condition >= 50 else s.theme.alert
        s.write(f"{frame.condition}%", 589, y, 17, colour=condition_colour)
        s.write(f"{builds[i].kg} kg", 712, y, 16, width=51)


def _chassis(s, c):
    if s.dst is not None:
        _chassis_view(s, c)
    engine = c.era.engines[0]
    unit = f"{engine.litres:.1f} L {engine.code}" + (" TURBO" if engine.turbo else " N/A")
    s.button("era", 76, 390, 248, 30, f"{unit}   Y", pg.K_y)
    if DEBUT <= c.year <= BAN:
        floor = "FLAT FLOOR" if c.year == BAN else "TUNNELS" if c.ground.tunnels else "FLOOR"
        s.button("ground", 336, 390, 138, 30, f"{floor}   F", pg.K_f)
    else:
        s.keys[pg.K_f] = "factory"
    s.button("inspect", 586, 390, 188, 30, "INSPECT 3D   J", pg.K_j)


def _chassis_view(s, c):
    w = c.world
    paint = tuple(c.season.register.colours[0])
    base = w.config.countries[w.base]
    if s.theme is PARCHMENT:
        _panel(s, 50, 152, 740, 281)
        s.box(50, 152, 6, 281, paint)
        title_y, title_size, face = 206, 49, "title"
        s.write(
            f"{base.capital.upper()}  /  {ORIGINS[c.origin][0].upper()}",
            76,
            178,
            15,
            colour=s.theme.dim,
            width=565,
            spacing=1,
        )
        s.line(76, 230, 771, 230)
    elif s.theme is TERMINAL:
        s.box(50, 152, 740, 281, (64, 75, 66))
        s.box(56, 158, 728, 269, (9, 22, 17))
        s.box(60, 162, 720, 261, (16, 43, 33))
        s.box(60, 162, 720, 261, (49, 98, 72), 1)
        for y in range(165, 421, 4):
            s.line(62, y, 777, y, (15, 40, 31))
        s.box(753, 173, 7, 6, s.theme.accent)
        title_y, title_size, face = 207, 37, "code"
        s.write(
            f"{base.capital.upper()}  /  WORKS TERMINAL",
            76,
            177,
            15,
            colour=s.theme.dim,
            width=560,
            spacing=1,
        )
    else:
        _panel(s, 50, 152, 740, 281)
        s.line(51, 153, 788, 153, s.theme.panel, 2)
        s.box(53, 155, 734, 27, s.theme.accent)
        s.write("CHASSIS DESIGN", 67, 168, 15, colour=s.theme.panel, spacing=1)
        s.write(f"{base.capital.upper()} WORKS", 768, 168, 14, colour=s.theme.panel, align="right", width=370)
        title_y, title_size, face = 209, 46, "title"

    # The livery swatch remains the team's registered colour even on a monochrome terminal.
    s.box(685, 192, 86, 28, paint)
    s.box(685, 192, 86, 28, s.theme.rule, 1)
    s.write(f"TYPE {c.year - FIRST + 1:02}", 728, 206, 14, colour=_paint_ink(paint), align="center")
    s.write(c.teams[0].upper(), 75, title_y, title_size, face, width=586)

    first, second = works_pair(c)
    motors = w.motors
    stage = STAGES[first.wing.stage if first.wing.fitted else 0].upper()
    label = f"{stage}  /  {first.article}" if first.article else stage
    s.write(label, 76, 254, 16, colour=s.theme.accent, width=235, spacing=1)
    s.write(f"{first.peak} hp  /  {first.kg} kg", 76, 287, 26, "strong", width=241)
    if first != second:
        label = f"08   {second.article}  " if second.article else "08  "
        s.write(f"{label} {second.peak} hp  /  {second.kg} kg", 76, 314, 15, colour=s.theme.dim, width=242)
    else:
        s.write(
            f"07 + 08  /  {first.wear:.0%} wear rate",
            76,
            314,
            15,
            colour=s.theme.dim,
            width=242,
        )
    s.write("POWER UNIT", 76, 348, 13, colour=s.theme.dim, spacing=1)
    s.write(motors.designation(c), 76, 371, 19, "strong", width=241)
    if s.theme is TERMINAL:
        _frame_list(s, c, (first, second))
    else:
        _drawing(s, first.wing, paint, w.chassis.frames[w.chassis.fleet[0]], tuple(w.sponsors.panels(c)))


def _status(c):
    complete = c.season.complete
    if any(row and not c.parts.find(i, car) for i, row in enumerate(c.parts.rows) for car in ("07", "08")):
        return "Loan equipment in use   F7"
    if any(t and t.condition < 500 for t in c.materials.fitted) and not complete:
        return "Tub below half life   F6"
    if c.pending:
        project, round_index = c.pending
        orders = f"{len(c.factory.jobs)} jobs   /   " if len(c.factory.jobs) > 1 else ""
        return f"{orders}{project_label(project)} due R{round_index + 1:02}"
    if any(not p.inspected and p.location == "Stores" for row in c.parts.rows for p in row):
        return "Parts awaiting inspection   F7"
    if any(c.research.studies) and not complete:
        return f"Research   R   /   {sum(i is not None for i in c.research.fitted)} of 2 cars fitted"
    if c.year == 1968 and not c.aero.stage and not complete:
        return "New proposal   /   Wings   W"
    if c.year == 1969 and len(c.season.records) <= 2:
        return "R03   /   Low mounts mandatory"
    if c.winter:
        return "Winter upgrades fit immediately"
    if complete:
        return "All rounds classified"
    if c.season.checkpoint:
        return "Weekend saved"
    return ""


def _championship(s, c):
    rounds, total = len(c.season.records), len(c.season.calendar)
    signed = 2 - c.market.seats[:2].count(None)
    if c.winter:
        phase, event = "PRE-SEASON", "Entry list"
    elif c.season.complete:
        phase, event = f"{total} OF {total} ROUNDS", "Final classification"
    else:
        phase, event = f"ROUND {rounds + 1:02} / {total}", c.season.calendar[rounds].replace("_", " ").title()

    _panel(s, 809, 152, 421, 281)
    if s.theme is WORKSTATION:
        s.box(812, 155, 415, 27, s.theme.accent)
    phase_colour = s.theme.panel if s.theme is WORKSTATION else s.theme.accent
    s.write(phase, 828, 173, 15, colour=phase_colour, spacing=1)
    s.write(event, 827, 211, 33, "title", width=382)
    s.line(827, 232, 1210, 232, s.theme.rule)
    for i, (label, value) in enumerate(
        (("FUNDS", c.funds), ("RESERVED", c.reserved), ("AVAILABLE", c.available))
    ):
        x = 829 + i * 132
        active = label == "AVAILABLE"
        if active:
            s.box(x - 8, 239, 124, 59, s.theme.paper)
        s.write(label, x, 253, 13, colour=s.theme.dim, spacing=1)
        colour = s.theme.alert if active and value < 0 else s.theme.accent if active else s.theme.ink
        s.write(_money(value), x, 278, 25, "strong", colour, width=105)

    if c.winter:
        summary = f"DRIVERS SIGNED  {signed} / 2"
    elif rounds:
        teams = c.season.standings(True)
        position, team = next((i, row) for i, row in enumerate(teams, 1) if row.index == 0)
        summary = f"CONSTRUCTORS  P{position}  /  {team.points} PTS"
    else:
        summary = "CONSTRUCTORS  /  NO RESULTS"
    s.write(summary, 828, 321, 16, colour=s.theme.accent, spacing=1)
    for i in range(total):
        x = 828 + i * 32
        s.box(x, 339, 25, 6, s.theme.accent if i < rounds else s.theme.rule)
    s.write(_status(c), 828, 367, 16, "strong", colour=s.theme.dim, width=382)
    if c.can_simulate:
        s.button("delegate", 828, 389, 382, 32, "DELEGATE RACES")
    elif not c.winter:
        s.button("calendar", 828, 389, 382, 32, "SEASON CALENDAR")
    else:
        s.button("accounts", 828, 389, 382, 32, "TEAM LEDGER")


def _seats(s, c):
    paint = tuple(c.season.register.colours[0])
    for i, deal in enumerate(c.market.seats[:2]):
        x, y = 50 + 375 * i, 450
        _panel(s, x, y, 365, 103)
        s.box(x + 1, y + 1, 57, 101, paint)
        s.write(f"0{i + 7}", x + 29, y + 48, 34, "title", _paint_ink(paint), "center")
        if deal:
            driver = c.market.drivers[deal.driver]
            leader = c.market.leader
            role = "EQUAL STATUS" if leader == -1 else "NO. 1 DRIVER" if i == leader else "NO. 2 DRIVER"
            name = driver.name
            notes = f"{_money(deal.salary)} / yr   +{_money(deal.bonus)} / win   ·   {deal.years} yr left"
            cmd, caption = f"candidate-{driver.id}", "CONTRACT"
        else:
            name, role, notes = "Vacant seat", "DRIVER REQUIRED", ""
            cmd, caption = f"recruit-{i}", "RECRUIT"
        s.write(name, x + 72, y + 25, 22, "strong", width=184, colour=s.theme.ink if deal else s.theme.alert)
        s.write(role, x + 72, y + 53, 13, colour=s.theme.accent, spacing=1)
        s.write(notes, x + 72, y + 81, 15, colour=s.theme.dim, width=278)
        s.button(cmd, x + 257, y + 18, 96, 33, caption)


def _ambition(s, c):
    _panel(s, 809, 450, 421, 103)
    s.write("CAMPAIGN AMBITION", 829, 470, 14, colour=s.theme.accent, spacing=1)
    s.write(AMBITIONS[c.world.ambition], 828, 495, 21, "strong", width=382)
    s.button("retrospective", 828, 512, 382, 31, "CAREER RETROSPECTIVE   A", pg.K_a, selected=True)


def _services(s, c):
    s.line(50, 565, 1230, 565, s.theme.rule)
    s.write("DEPARTMENTS", 50, 593, 15, colour=s.theme.dim, spacing=1)
    x = 168
    for cmd, label, key, width in FACILITIES:
        s.button(cmd, x, 575, width, 35, label, key)
        x += width + 7
    s.write("CAR SETUP", 50, 637, 15, colour=s.theme.dim, spacing=1)
    x = 168
    locked = c.season.suspension_locked
    for cmd, label, key, width in SETUP:
        s.button(cmd, x, 620, width, 35, label, key, locked=locked)
        x += width + 7
    if locked:
        reason = "Setup closed for the season" if c.season.complete else "Setup locked for this weekend"
        s.write(reason, x, 637, 16, colour=s.theme.dim, width=370)


def _main_action(c):
    if c.winter:
        return ("market", "SIGN DRIVERS") if None in c.market.seats[:2] else ("register", "ENTER SEASON")
    if not c.season.complete:
        return "calendar", "SEASON DESK"
    if c.year < LAST:
        return "close-year", f"WINTER {c.year + 1}"
    return "retrospective", "YEAR-END RETROSPECTIVE"


def render(b, dst=None, mouse=(-1, -1)):
    c = b.career
    s = OfficeSheet(dst, mouse, c.year)
    year_number = c.year - FIRST + 1
    span = str(LAST - FIRST + 1) if c.year <= LAST else "OPEN"
    with identity(c.year):
        s.head("TEAM OFFICE", f"SEASON {year_number:02} / {span}")
    s.line(23, 674, 1256, 674, s.theme.ink)
    s.button("garage", 50, 688, 165, 43, "ESC   GARAGE", pg.K_ESCAPE)
    if b.dirty:
        s.button("retry-save", 230, 688, 154, 43, "RETRY SAVE")
        s.write("Unsaved changes", 398, 709, 16, colour=s.theme.alert, width=431)
    elif b.notice:
        s.write(b.notice, 231, 709, 16, colour=s.theme.accent, width=597)
    else:
        s.button("found", 230, 688, 144, 43, "NEW CAREER")

    x = 50
    for cmd, label, key, width in DESKS:
        s.button(cmd, x, 95, width, 42, label, key, selected=cmd == "office")
        x += width + 7
    _chassis(s, c)
    _championship(s, c)
    _seats(s, c)
    _ambition(s, c)
    _services(s, c)
    cmd, caption = _main_action(c)
    s.button(cmd, 844, 684, 386, 52, f"{caption}   ENTER", pg.K_RETURN, primary=True)
    return s
