"""The factory's department register, equipment inventory and works orders."""

import pygame as pg

from .draw import DARK, DIM, GOLD, INK, LINE, TEAL, WHITE
from .factory import (
    BENEFITS,
    CORE_GRANT,
    DEPARTMENTS,
    FACILITIES,
    GRADES,
    MAX_LEVEL,
    OPEN,
)
from .staff_pages import BRASS, MINT, STEEL

VIEWS = ("departments", "facilities")
OPERATIONS = {
    "hire": ("Hire", "H", pg.K_h),
    "dismiss": ("Dismiss", "X", pg.K_x),
    "move": ("Transfer", "M", pg.K_m),
}
PANEL_X, PANEL_Y, PANEL_W, PANEL_H = 546, 251, 675, 399
INNER_X, INNER_RIGHT = 569, 1198
REGISTER_W = 477


def _money(amount):
    return f"{'-' if amount < 0 else ''}£{abs(amount):,}k"


class FactoryDesk:
    def __init__(self, career):
        self.c = career
        self.view = "departments"
        self.department = self.facility = self.grade = 0
        self.target = 1
        self.operation = "hire" if career.winter else "move"
        self.pending = None

    @property
    def _terms(self):
        if self.pending:
            return self.pending
        if self.view == "facilities":
            return "upgrade", self.facility
        return self.operation, self.department, self.grade, self.target

    @property
    def _targets(self):
        return tuple(i for i in range(len(DEPARTMENTS)) if i != self.department)

    def back(self):
        return ("factory:cancel", "ESC  CANCEL") if self.pending else ("office", "ESC  OFFICE")

    def key(self, key):
        if key == pg.K_ESCAPE:
            return self.back()[0]
        if key in (pg.K_RETURN, pg.K_KP_ENTER):
            if not self.c.factory_plan(*self._terms).issue:
                return "factory:confirm" if self.pending else "factory:review"
            return None
        if self.pending:
            return None
        if key == pg.K_F6:
            return "materials"
        if key == pg.K_F7:
            return "parts"
        if key == pg.K_r:
            return "research"
        if key == pg.K_n:
            return "open-tunnel"
        if key == pg.K_d:
            return "works"
        if key == pg.K_TAB:
            return "factory:facilities" if self.view == "departments" else "factory:departments"
        if self.view == "facilities":
            return self._row_key(key, "facility", self.facility, len(FACILITIES))
        if key in (pg.K_LEFT, pg.K_RIGHT):
            step = 1 if key == pg.K_RIGHT else -1
            return f"factory:grade-{(self.grade + step) % len(GRADES)}"
        if self.operation == "move" and key in (pg.K_LEFTBRACKET, pg.K_RIGHTBRACKET):
            targets = self._targets
            step = 1 if key == pg.K_RIGHTBRACKET else -1
            return f"factory:target-{targets[(targets.index(self.target) + step) % len(targets)]}"
        for operation, (_, _, shortcut) in OPERATIONS.items():
            if key == shortcut:
                return f"factory:{operation}"
        return self._row_key(key, "department", self.department, len(DEPARTMENTS))

    @staticmethod
    def _row_key(key, item, current, count):
        if pg.K_1 <= key < pg.K_1 + count:
            return f"factory:{item}-{key - pg.K_1}"
        if key in (pg.K_UP, pg.K_DOWN):
            step = 1 if key == pg.K_DOWN else -1
            return f"factory:{item}-{(current + step) % count}"
        return None

    def action(self, book, cmd):
        if cmd == "cancel":
            self.pending = None
        elif self.pending:
            if cmd == "confirm":
                self._confirm(book)
        elif cmd in VIEWS:
            self.view = cmd
        elif cmd == "review":
            terms = self._terms
            if not self.c.factory_plan(*terms).issue:
                self.pending = terms
        elif self.view == "facilities":
            if cmd in (f"facility-{i}" for i in range(len(FACILITIES))):
                self.facility = int(cmd[-1])
        elif cmd in OPERATIONS:
            self.operation = cmd
        elif cmd in (f"department-{i}" for i in range(len(DEPARTMENTS))):
            self.department = int(cmd[-1])
            if self.target == self.department:
                self.target = self._targets[0]
        elif cmd in (f"grade-{i}" for i in range(len(GRADES))):
            self.grade = int(cmd[-1])
        elif self.operation == "move" and cmd in (f"target-{i}" for i in self._targets):
            self.target = int(cmd[-1])

    def _confirm(self, book):
        terms = self.pending
        if self.c.factory_plan(*terms).issue:
            return
        kind, index, *staff = terms
        self.c.manage_factory(*terms)
        self.pending = None
        if kind == "upgrade":
            notice = f"{FACILITIES[index]} upgraded to level {self.c.factory.levels[index]}."
        else:
            grade, target = staff
            notice = {
                "hire": f"{GRADES[grade]} recruited for {DEPARTMENTS[index]}.",
                "dismiss": f"{GRADES[grade]} dismissed from {DEPARTMENTS[index]}.",
                "move": f"{GRADES[grade]} transferred to {DEPARTMENTS[target]}.",
            }[kind]
        book._commit("factory", notice)

    def render(self, s):
        self._header(s)
        plan = self.c.factory_plan(*self._terms)
        if self.pending:
            self._review(s, plan)
            return
        if self.view == "departments":
            self._departments(s, plan)
            hint = "1–5 Team   ← → Grade"
            if self.operation == "move":
                hint += "   [ ] To"
        else:
            self._facilities(s, plan)
            hint = "1–7  Facility    ↑ / ↓  Browse"
        s.hint(hint, width=250)
        s.add("research", 506, 687, 144, 43, "RESEARCH   R")
        s.add("works", 658, 687, 173, 43, "DEVELOPMENT   D")
        if not plan.issue:
            label = "REVIEW UPGRADE" if self.view == "facilities" else "REVIEW " + OPERATIONS[self.operation][0].upper()
            s.act("factory:review", label)


    def _header(self, s):
        c = self.c
        factory = c.factory
        phase = "WINTER" if c.winter else "IN SEASON"
        s.t("THE FACTORY", 51, 120, 44, "title")
        s.t(f"{c.year}   /   {factory.era(c.year).upper()}   /   {phase}", 53, 153, 16, "code", TEAL, width=343, spacing=1)
        for x, view in ((407, "departments"), (583, "facilities")):
            self._tab(s, view, view.upper(), (x, 105, 164, 45), self.view == view, not self.pending)
        if not self.pending:
            s.add("materials", 756, 105, 155, 45, "MATERIALS F6")
            s.add("open-tunnel", 920, 94, 158, 36, "WIND TUNNEL  N")
            s.add("parts", 920, 137, 158, 36, "PARTS   F7")
        s.t("AVAILABLE", 1221, 110, 14, "code", DIM, "right", spacing=1)
        s.t(_money(c.available), 1221, 143, 31, "title", TEAL, "right", width=238)
        s.box(51, 181, 1170, 59, WHITE)
        s.box(51, 181, 1170, 1, LINE)
        s.box(51, 239, 1170, 1, LINE)
        figures = (
            ("STAFF / CAPACITY", f"{factory.count} / {factory.capacity}"),
            ("PROJECTS / SLOTS", f"{len(factory.jobs)} / {factory.slots}"),
            ("FACTORY RUNNING COST", f"{_money(factory.annual)} / yr"),
            ("ADDITIONAL RESERVE", f"{_money(factory.overhead)}   /   {_money(CORE_GRANT)} funded"),
        )
        for i, (label, value) in enumerate(figures):
            x = 69 + 292 * i
            if i:
                s.box(x - 18, 187, 1, 46, LINE)
            s.t(label, x, 195, 14, "code", DIM, spacing=1)
            s.t(value, x, 222, 24, "title", TEAL, width=254)

    @staticmethod
    def _tab(s, command, label, rect, selected, enabled=True):
        x, y, w, h = rect
        s.box(*rect, TEAL if selected else WHITE)
        s.box(*rect, TEAL if selected else LINE, 1)
        if selected:
            s.box(x, y + h - 3, w, 3, GOLD)
        s.t(label, x + w // 2, y + h // 2 - 1, 15, "code",
            WHITE if selected else INK, "center", w - 12)
        if enabled:
            s.add(f"factory:{command}", *rect, "")

    @staticmethod
    def _register_row(s, y, h, i, title, info, command, active, title_width, info_width):
        s.box(51, y, REGISTER_W, h, TEAL if active else WHITE)
        s.box(51, y, 5, h, GOLD if active else LINE)
        s.t(i + 1, 76, y + h // 2, 17, "code", BRASS if active else DIM, "center")
        compact = command == "facility"
        s.t(title.upper(), 99, y + (14 if compact else 16), 20 if compact else 22, "title",
            WHITE if active else INK, width=title_width)
        s.t(info, 100, y + h - (13 if compact else 16), 16, "code",
            MINT if active else DIM, width=info_width)
        s.add(f"factory:{command}-{i}", 51, y, REGISTER_W, h, "")

    @staticmethod
    def _panel(s, label, title, badge):
        s.box(PANEL_X, PANEL_Y, PANEL_W, PANEL_H, DARK)
        s.box(PANEL_X, PANEL_Y, PANEL_W, 4, GOLD)
        s.t(label, INNER_X, 278, 15, "code", BRASS, spacing=1)
        s.t(badge, INNER_RIGHT, 278, 16, "code", MINT, "right", width=275)
        s.t(title.upper(), INNER_X, 311, 36, "title", WHITE, width=629)
        s.line(338, INNER_X, INNER_RIGHT, STEEL)

    def _departments(self, s, plan):
        factory = self.c.factory
        s.t("DEPARTMENT", 51, 263, 15, "code", DIM, spacing=1)
        s.t("ASSIGNED", 528, 263, 15, "code", DIM, "right", spacing=1)
        for i, (name, team) in enumerate(zip(DEPARTMENTS, factory.teams)):
            active = i == self.department
            y = 282 + 73 * i
            self._register_row(s, y, 65, i, name, self.c.factory_status(i), "department", active, 360, 360)
            s.t(team.count, 508, y + 18, 20, "code", WHITE if active else TEAL, "right", width=48)

        team = factory.teams[self.department]
        self._panel(s, "DEPARTMENT RECORD", DEPARTMENTS[self.department],
                    f"OUTPUT   {factory.rate(self.department)}%")
        for i, (label, value, col) in enumerate((
            ("KNOWLEDGE", team.knowledge, MINT),
            ("MORALE", team.morale, MINT),
            ("FATIGUE", team.fatigue, BRASS),
        )):
            x = INNER_X + 213 * i
            s.t(label, x, 359, 14, "code", WHITE, spacing=1)
            s.t(f"{value}%", x + 199, 359, 15, "code", col, "right")
            s.box(x, 377, 199, 5, STEEL)
            s.box(x, 377, round(199 * value / 100), 5, col)

        for i, (name, count) in enumerate(zip(GRADES, team.staff)):
            self._tab(s, f"grade-{i}", f"{name.upper()}   {count}",
                      (INNER_X + i * 213, 399, 203, 40), self.grade == i)
        for i, (kind, (name, shortcut, _)) in enumerate(OPERATIONS.items()):
            self._tab(s, kind, f"{name.upper()}   {shortcut}",
                      (INNER_X + i * 213, 451, 203, 36), self.operation == kind)

        if self.operation == "move":
            s.t("TRANSFER TO", INNER_X, 507, 14, "code", BRASS, spacing=1)
            for i, target in enumerate(self._targets):
                self._tab(s, f"target-{target}", DEPARTMENTS[target].upper(),
                          (INNER_X + i * 159, 521, 151, 31), self.target == target)
            self._quote(s, plan, 556)
        else:
            self._quote(s, plan, 506)


    def _facilities(self, s, plan):
        factory = self.c.factory
        s.t("FACILITY", 51, 263, 15, "code", DIM, spacing=1)
        s.t("LEVEL", 528, 263, 15, "code", DIM, "right", spacing=1)
        for i, (name, benefit, level) in enumerate(zip(FACILITIES, BENEFITS, factory.levels)):
            y = 282 + 53 * i
            active = i == self.facility
            self._register_row(s, y, 48, i, name, benefit, "facility", active, 330, 303)
            s.t(f"{level} / {MAX_LEVEL}", 508, y + 15, 16, "code", WHITE if active else TEAL, "right")
            for step in range(MAX_LEVEL):
                s.box(430 + step * 20, y + 32, 18, 5,
                      (MINT if active else TEAL) if step < level else LINE)

        level = factory.levels[self.facility]
        self._panel(s, "EQUIPMENT REGISTER", FACILITIES[self.facility], f"LEVEL   {level} / {MAX_LEVEL}")
        s.t(BENEFITS[self.facility], INNER_X, 364, 22, "strong", WHITE, width=629)
        for step in range(1, MAX_LEVEL + 1):
            x = INNER_X + (step - 1) * 159
            installed, next_level = step <= level, step == level + 1
            s.box(x, 396, 151, 79, TEAL if installed else DARK)
            s.box(x, 396, 151, 79, GOLD if next_level else STEEL, 1)
            s.t(step, x + 75, 425, 32, "title", WHITE if installed or next_level else MINT, "center")
            if installed:
                state = "INSTALLED"
            elif OPEN[step] > self.c.year:
                state = f"OPENS {OPEN[step]}"
            else:
                state = "NEXT UPGRADE" if next_level else "AVAILABLE LATER"
            s.t(state, x + 75, 454, 13, "code", BRASS if next_level else MINT, "center", width=135)
        self._quote(s, plan, 506)

    @staticmethod
    def _quote(s, plan, top):
        s.line(top, INNER_X, INNER_RIGHT, STEEL)
        s.t(plan.title, INNER_X, top + 19, 20, "strong", WHITE, width=443)
        s.t(f"{_money(plan.cost)} TODAY", INNER_RIGHT, top + 19, 17, "code", BRASS, "right", width=176)
        s.t(plan.detail, INNER_X, top + 43, 16, "strong", MINT, width=443)
        s.t(f"{_money(plan.annual)} / YR AFTER", INNER_RIGHT, top + 43, 15, "code",
            MINT, "right", width=176)
        if plan.forecast:
            s.t(plan.forecast, INNER_X, top + 65, 16, "code", MINT, width=629)
        if plan.issue:
            s.t(plan.issue, INNER_X, top + (84 if plan.forecast else 65), 16, "strong", BRASS, width=629)

    def _review(self, s, plan):
        s.box(51, PANEL_Y, 1170, PANEL_H, DARK)
        s.box(51, PANEL_Y, 1170, 4, GOLD)
        s.t("WORKS ORDER   /   FOR APPROVAL", 76, 280, 15, "code", BRASS, spacing=1)
        s.t(plan.title.upper(), 76, 318, 39, "title", WHITE, width=1119)
        s.t(plan.detail, 76, 351, 21, "strong", MINT, width=1119)
        s.line(377, 76, 1196, STEEL)
        factory = self.c.factory
        reserve = max(0, plan.annual - CORE_GRANT)
        remaining = self.c.available - plan.cost - (reserve - factory.overhead)
        rows = [
            ("One-time cost", _money(plan.cost)),
            ("Factory running cost", f"{_money(factory.annual)} → {_money(plan.annual)} / yr"),
            ("Additional annual reserve", f"{_money(factory.overhead)} → {_money(reserve)}"),
            ("Available after approval", _money(remaining)),
        ]
        if plan.forecast:
            rows.append(("Forecast", plan.forecast))
        for i, (label, value) in enumerate(rows):
            y = 402 + i * 43
            s.t(label, 76, y, 19, "strong", WHITE, width=484)
            s.t(value, 1196, y, 19, "code", MINT, "right", width=607)
            s.line(y + 21, 76, 1196, STEEL)
        if plan.issue:
            s.t(plan.issue, 76, 625, 18, "strong", BRASS, width=1119)
        else:
            s.act("factory:confirm", "APPROVE ORDER")

