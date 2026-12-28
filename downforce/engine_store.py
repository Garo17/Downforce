"""Weekend engine register, work orders and power settings for both cars."""

import pygame as pg

from .brake_board import HOT, MINT, SILVER
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    rule,
    text,
    toggle,
)
from .engine_pool import COSTS, JOBS, MODES, POWER, WEAR
from .garage import button
from .identity import current
from .internals import CRITICAL, WARN
from .internals_board import NAMES, _percent, _section

PARTS = (*NAMES, "Oil pump", "Engine block")
AMBER = (148, 79, 12)
SHADE = (38, 75, 73)
HISTORY_ROWS = 3
FIT = (48, 441, 284, 49)


def _clock(seconds):
    hours, rest = divmod(int(seconds), 3600)
    return f"{hours:02}:{rest // 60:02}:{rest % 60:02}"


def _colour(wear, dark=False):
    if wear >= CRITICAL:
        return HOT if dark else RED
    if wear >= WARN:
        return GOLD if dark else AMBER
    return MINT if dark else TEAL


def _service_box(index):
    return 1110, 224 + 34 * index, 111, 28


class EngineStore:
    """Inspect a spare without mounting it. Paid jobs need a separate confirmation."""

    def __init__(self, desk):
        self.review = desk.phase == "result"
        self.pool = desk.gp.engines if self.review else desk.engines
        era = getattr(desk, "era", None)
        self.deal = era.contracts[0] if era else None
        self.wear_rate = self.deal.wear if self.deal else 1
        self.i = 0
        self._inspect(self.pool.fitted[self.i])

    @property
    def unit(self):
        return self.pool.units[self.i][self.j]

    def _inspect(self, index):
        self.j = index
        worst = self.unit.worst
        self.part = worst if worst in JOBS else "Engine"
        self.page = 0
        self.pending = None
        self.notice = ""
        if worst not in JOBS:
            self.notice = f"{worst}   /   Inspect the fitted engine on F12 or order a full rebuild."

    def key(self, key):
        if self.pending:
            return {
                pg.K_RETURN: "stock-confirm", pg.K_KP_ENTER: "stock-confirm",
                pg.K_ESCAPE: "stock-cancel",
            }.get(key)
        return {
            pg.K_ESCAPE: "stock-close", pg.K_F8: "stock-close", pg.K_e: "stock-close",
            pg.K_7: "stock-driver-0", pg.K_8: "stock-driver-1",
            pg.K_UP: f"stock-unit-{(self.j - 1) % 3}", pg.K_DOWN: f"stock-unit-{(self.j + 1) % 3}",
            pg.K_LEFT: "stock-older", pg.K_RIGHT: "stock-newer",
            pg.K_f: "stock-fit" if not self.review else None,
            pg.K_TAB: f"stock-part-{(JOBS.index(self.part) + 1) % len(JOBS)}",
            pg.K_RETURN: f"stock-service-{JOBS.index(self.part)}" if not self.review else None,
        }.get(key)

    def buttons(self):
        if self.pending:
            return [
                ("stock-cancel", (805, 699, 170, 38), "CANCEL  ESC"),
                ("stock-confirm", (986, 699, 246, 38), "CONFIRM  ENTER"),
            ]
        return [("stock-close", (1024, 699, 208, 38), "BACK   ESC"), *self._controls()]

    def _controls(self):
        items = []
        for i in (0, 1):
            label = f"{7 + i:02}   {current().field[i].name.upper()}"
            items.append((f"stock-driver-{i}", (48 + 248 * i, 94, 238, 42), label))
        for j, unit in enumerate(self.pool.units[self.i]):
            items.append((f"stock-unit-{j}", (48, 190 + 80 * j, 284, 74), unit.serial))
        if (self.page + 1) * HISTORY_ROWS < len(self.unit.history):
            items.append(("stock-older", (457, 549, 38, 31), "<"))
        if self.page:
            items.append(("stock-newer", (501, 549, 38, 31), ">"))
        for k, job in enumerate(JOBS):
            items.append((f"stock-part-{k}", (575, 222 + 34 * k, 529, 32), PARTS[k]))
            if not self.review and not self.pool.issue(self.i, self.j, job):
                label = "REBUILD" if job == "Engine" else "REPLACE"
                items.append((f"stock-service-{k}", _service_box(k), label))
        if not self.review:
            if not self.pool.issue(self.i, self.j, "Fit"):
                items.append(("stock-fit", FIT, f"FIT {self.unit.serial}   F"))
            for index, mode in enumerate(MODES):
                items.append((f"stock-mode-{index}", (572 + 167 * index, 591, 159, 79), mode))
        return items

    def action(self, cmd):
        if not any(key == cmd for key, *_ in self.buttons()):
            return False
        if cmd == "stock-close":
            return True
        self.notice = ""
        if cmd.startswith("stock-driver-"):
            self.i = int(cmd[-1])
            self._inspect(self.pool.fitted[self.i])
        elif cmd.startswith("stock-unit-"):
            self._inspect(int(cmd[-1]))
        elif cmd.startswith("stock-mode-"):
            self.pool.modes[self.i] = int(cmd[-1])
            self.notice = f"Car {7 + self.i:02} will run in {MODES[self.pool.modes[self.i]]} mode."
        elif cmd.startswith(("stock-part-", "stock-service-")):
            self.part = JOBS[int(cmd[-1])]
            if cmd.startswith("stock-service-"):
                self.pending = self.part
        elif cmd == "stock-fit":
            self.pending = "Fit"
        elif cmd == "stock-confirm":
            job = self.pending
            self.pending = None
            self.notice = self.pool.issue(self.i, self.j, job)
            if not self.notice:
                self.pool.work(self.i, self.j, job)
                self.page = 0
                self.notice = f"{self.unit.serial}   /   {self.unit.history[-1]}"
        elif cmd == "stock-cancel":
            self.pending = None
        elif cmd == "stock-older":
            self.page += 1
        elif cmd == "stock-newer":
            self.page -= 1
        return False

    def _rack(self, dst, over):
        text(dst, "ENGINE RACK", 48, 170, 19, "title", INK)
        text(dst, f"CAR {7 + self.i:02}", 332, 170, 16, "code", DIM, "right", spacing=1)
        for j, unit in enumerate(self.pool.units[self.i]):
            top = 190 + 80 * j
            picked = j == self.j
            hover = over == f"stock-unit-{j}"
            ink = WHITE if picked else INK
            shade = DARK if picked else current().tint if hover else PAPER
            pg.draw.rect(dst, shade, (48, top, 284, 74))
            pg.draw.rect(dst, INK if hover or picked else LINE, (48, top, 284, 74), 1)
            if picked:
                pg.draw.rect(dst, GOLD, (48, top, 5, 74))
            text(dst, unit.serial, 63, top + 22, 23, "title", ink, max_w=57)
            role = f"SPEC {unit.spec}" if unit.revision else unit.role.upper()
            text(dst, role, 125, top + 22, 15, "code", ink)
            fitted = self.pool.fitted[self.i] == j
            state = "FITTED" if fitted else "SPARE"
            if unit.failure:
                state = "FITTED !" if fitted else "FAILED"
            if unit.serial in self.pool.away:
                state = "AWAY"
            colour = _colour(unit.severity, picked)
            text(dst, state, 317, top + 22, 15, "code", colour, "right", spacing=1)
            text(dst, f"{unit.km:.1f} KM", 63, top + 52, 16, "code", ink)
            text(dst, _percent(1 - unit.severity), 317, top + 52, 17, "code", colour, "right")
            pg.draw.rect(dst, LINE, (159, top + 48, 83, 8))
            pg.draw.rect(dst, colour, (159, top + 48, round(83 * (1 - unit.severity)), 8))
        if self.review:
            text(dst, "FINAL INSPECTION", 48, 461, 19, "title", INK)
            text(dst, "Engine changes are closed.", 48, 501, 17, "strong", DIM)
            return
        problem = self.pool.issue(self.i, self.j, "Fit")
        if problem:
            if self.pool.fitted[self.i] == self.j:
                label = "FITTED   /   FAILED" if self.unit.failure else "ON CAR"
            else:
                label = "UNAVAILABLE"
            toggle(dst, pg.Rect(FIT), label, False, inactive=True)
        price, minutes = COSTS["Fit"]
        note = f"Swap   £{price:,}   /   {minutes} min"
        blocked = problem and self.pool.fitted[self.i] != self.j
        text(dst, problem if blocked else note, 190, 511, 16, "code", RED if blocked else DIM, "center", 284)

    def _inspection(self, dst, over):
        unit = self.unit
        wear = unit.wear
        pg.draw.rect(dst, current().colours[0], (352, 150, 880, 45))
        text(dst, f"{unit.serial}   /   {unit.role.upper()}   /   SPEC {unit.spec}",
             368, 172, 21, "title", WHITE, max_w=249)
        text(dst, f"{unit.km:.1f} KM", 729, 172, 18, "code", WHITE, "right")
        text(dst, f"RUN  {_clock(unit.seconds)}", 967, 172, 17, "code", WHITE, "right")
        text(dst, f"OVER-REVS   {unit.overrevs}", 1215, 172, 17, "code", GOLD if unit.overrevs else WHITE, "right")
        pg.draw.rect(dst, DARK, (352, 195, 880, 338))
        _section(dst, 352, wear, self.part)
        mode = self.pool.modes[self.i]
        text(dst, "EST. LIFE LEFT", 462, 484, 14, "code", SILVER, "center", spacing=2)
        life = f"{unit.life_km / WEAR[mode] / self.wear_rate:.0f} KM" if not unit.failure else "FAILED"
        text(dst, life, 462, 512, 23, "title", _colour(unit.severity, True), "center")
        for x, label in ((587, "COMPONENT"), (722, "CONDITION"), (914, "PRICE"), (1011, "PREP"), (1118, "WORK")):
            text(dst, label, x, 209, 14, "code", SILVER, spacing=2)
        for k, job in enumerate(JOBS):
            value = wear[job]
            mid = 238 + 34 * k
            colour = _colour(value, True)
            active = self.part == job
            hover = over in (f"stock-part-{k}", f"stock-service-{k}")
            pg.draw.rect(dst, SHADE if active or hover else INK, (575, mid - 16, 653, 32))
            if active:
                pg.draw.rect(dst, GOLD, (575, mid - 16, 4, 32))
            text(dst, PARTS[k], 587, mid, 16, "strong", WHITE, max_w=127)
            for n in range(10):
                left = 722 + n * 10
                pg.draw.rect(dst, DARK, (left, mid - 4, 8, 8))
                fill = round(8 * max(0, min(1, 10 * (1 - value) - n)))
                pg.draw.rect(dst, colour, (left, mid - 4, fill, 8))
            text(dst, _percent(1 - value), 898, mid, 16, "code", colour, "right")
            price, minutes = COSTS[job]
            text(dst, f"£{price:,}", 914, mid, 16, "code", WHITE)
            text(dst, f"{minutes} min", 1011, mid, 16, "code", WHITE)
            if self.review or self.pool.issue(self.i, self.j, job):
                label = "FAILED" if value >= 1 else "AS NEW" if not value else "—"
                if not self.review and (value or (job == "Engine" and unit.severity)):
                    label = "NO FUNDS" if self.pool.funds[0] < price else "NO TIME"
                if unit.serial in self.pool.away:
                    label = "FACTORY"
                text(dst, label, 1165, mid, 14, "code", SILVER, "center", spacing=1)

    def _history(self, dst):
        text(dst, f"LOGBOOK    /    {self.unit.serial}", 48, 565, 16, "code", INK, spacing=2)
        rule(dst, 48, 584, 539, 584)
        end = len(self.unit.history) - HISTORY_ROWS * self.page
        if self.unit.history:
            for k, event in enumerate(reversed(self.unit.history[max(0, end - HISTORY_ROWS):end])):
                text(dst, f"{end - k:02}", 48, 603 + k * 29, 15, "code", DIM)
                text(dst, event, 82, 603 + k * 29, 16, "code", INK, max_w=457)
        else:
            text(dst, "No running or workshop orders yet.", 48, 615, 17, "strong", DIM)

    def _modes(self, dst, over):
        mode = self.pool.modes[self.i]
        text(dst, f"CAR {7 + self.i:02}    /    ENGINE MODE", 572, 565, 16, "code", INK, spacing=2)
        label = "FINAL SETTING" if self.review else "POWER   /   WEAR RATE"
        text(dst, label, 1232, 565, 15, "code", DIM, "right", spacing=1)
        for k, label in enumerate(MODES):
            x = 572 + 167 * k
            chosen = k == mode
            hover = over == f"stock-mode-{k}"
            ink = WHITE if chosen or hover else INK
            bg = TEAL if chosen else INK if hover else PAPER
            pg.draw.rect(dst, bg, (x, 591, 159, 79))
            pg.draw.rect(dst, bg if chosen else LINE, (x, 591, 159, 79), 1)
            text(dst, label.upper(), x + 79, 613, 16, "code", ink, "center", 148)
            text(dst, f"{POWER[k]:.0%}", x + 14, 647, 24, "title", ink)
            text(dst, f"{WEAR[k]:g}x", x + 145, 647, 17, "code", ink, "right")

    def _footer(self, dst, over):
        rule(dst, 22, 687, 1257, 687, INK)
        if self.pending:
            price, minutes = COSTS[self.pending]
            if self.pending == "Fit":
                label = f"Fit {self.unit.serial} to car {7 + self.i:02}"
            elif self.pending == "Engine":
                label = f"Rebuild {self.unit.serial} including the oil pump"
            else:
                label = f"Replace {PARTS[JOBS.index(self.pending)].lower()} on {self.unit.serial}"
            text(dst, f"{label} for £{price:,} and {minutes} min?", 48, 718, 19, "strong", RED, max_w=739)
            return
        reason = self.unit.internals.cause.get(self.part)
        label = PARTS[JOBS.index(self.part)]
        if over and over.startswith("stock-mode-"):
            k = int(over[-1])
            km = self.unit.life_km / WEAR[k] / self.wear_rate
            note = f"In {MODES[k]} mode, {self.unit.serial} has about {km:.0f} km left."
        elif self.notice:
            note = self.notice
        elif self.unit.failure:
            note = f"{self.unit.serial}   /   {self.unit.failure}"
        elif self.part == "Engine":
            note = "A full rebuild replaces the block, internals, bearings and oil pump."
        elif reason:
            note = f"{label}   /   {_percent(self.unit.wear[self.part])} wear   /   {reason}"
        else:
            note = "7 / 8  Switch car     Up / Down  Inspect engine     Tab  Next part     Left / Right  Log"
        text(dst, note, 48, 718, 17, "code", TEAL, max_w=950)

    def draw(self, dst, mouse):
        items = self.buttons()
        over = next((cmd for cmd, box, _ in items if pg.Rect(box).collidepoint(mouse)), None)
        title = f"{current().teams[0].upper()}   /   ENGINE STORE"
        if self.deal:
            title += f"   /   {self.deal.name.upper()} {self.deal.layout}"
        drawing_board(dst, "RESULT" if self.review else "BETWEEN SESSIONS", title)
        label = "SPEND LIMIT" if self.deal else "WEEKEND FUNDS"
        text(dst, label, 595, 115, 15, "code", DIM, spacing=1)
        text(dst, f"£{self.pool.funds[0]:,}", 869, 115, 25, "title", TEAL, "right")
        rule(dst, 896, 95, 896, 136)
        text(dst, "PREP TIME", 929, 115, 15, "code", DIM, spacing=1)
        text(dst, f"{self.pool.minutes[0]} MIN", 1232, 115, 25, "title", TEAL, "right")
        self._rack(dst, over)
        self._inspection(dst, over)
        self._history(dst)
        self._modes(dst, over)
        self._footer(dst, over)
        if self.pending:
            items.extend(self._controls())
        for cmd, box, label in items:
            hover = over == cmd
            if cmd.startswith("stock-driver-"):
                toggle(dst, pg.Rect(box), label, hover, self.i == int(cmd[-1]))
            elif cmd.startswith("stock-service-"):
                toggle(dst, pg.Rect(box), label, hover, self.pending == JOBS[int(cmd[-1])], dark=True)
            elif cmd.startswith(("stock-unit-", "stock-part-", "stock-mode-")):
                continue
            elif cmd in ("stock-fit", "stock-confirm"):
                pg.draw.rect(dst, RED if not hover else INK, box)
                text(dst, label, *pg.Rect(box).center, 20, "title", WHITE, "center", spacing=1)
            else:
                button(dst, box, label, hover)
        return over is not None
