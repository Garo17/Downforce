"""Printed test sheets, crankshaft traces and serial-by-serial factory fitting."""

from dataclasses import replace
from math import ceil

import pygame as pg

from . import engine_lab
from .combustion import FUEL_STEP, SPARK_STEP
from .draw import DARK, DIM, GOLD, INK, LINE, RED, TEAL, WHITE, rule, toggle
from .engine_pool import MODES
from .engine_tuning import Tune

MINT = (147, 236, 197)
BRASS = (255, 206, 119)
STEEL = (54, 78, 76)
PALE = (164, 188, 177)
TABS = ("TEST BED", "TEST LOG", "SPECIFICATIONS")
SETTINGS = (
    ("cam", "Cam timing", "Mid-range", "Top end"),
    ("compression", "Compression", "Cooler", "More power"),
    ("friction", "Moving parts", "Endurance", "Low friction"),
    ("mixture", "Fuel mixture", "Leaner", "Richer"),
    ("ignition", "Ignition timing", "Retard", "Advance"),
)
HARDWARE = range(3)
COMBUSTION = range(3, len(SETTINGS))
SWEEP = 6.0


def _signed(n):
    return f"{n:+d}" if n else "0"


def _setting(field, step):
    if field == 3:
        return f"{_signed(round(step * 100 * FUEL_STEP))}%"
    if field == 4:
        return f"{_signed(step * SPARK_STEP)}°"
    return _signed(step)


def _choice(s, cmd, x, y, w, h, label, selected):
    if s.dst is not None:
        toggle(s.dst, pg.Rect(x, y, w, h), label, False, selected)
    s.add("lab:" + cmd, x, y, w, h, "")


class DevelopmentDesk:
    """A completed sweep is saved before its replay begins, even when it fails."""

    def __init__(self, c, origin):
        self.c, self.origin = c, origin
        self.tab = self.field = self.slot = 0
        self.mode = 1
        self.tune = Tune()
        self.revision = len(c.lab.specs) - 1
        self.index = len(c.lab.tests) - 1
        self.pending = None
        self.progress = 1.0
        self.mouse = (-1, -1)

    @property
    def running(self):
        return self.progress < 1

    @property
    def fields(self):
        return COMBUSTION if self.field in COMBUSTION else HARDWARE

    @property
    def point(self):
        if self.running:
            rows = self.test.report.points
            return rows[int(self.progress * len(rows))]

    @property
    def test(self):
        if self.index >= 0:
            tested = self.c.lab.tests[self.index]
            design = self.c.designs[0]
            if self.tab == 1 or (
                self.tune == tested.tune and self.mode == tested.mode
                and tested.engine == design.engine and tested.reliability == design.reliability
                and tested.era.turbo == self.c.turbo and tested.era.suppliers[0] == self.c.supplier_keys[0]
            ):
                return tested

    def tick(self, dt):
        if self.running:
            self.progress = min(1.0, self.progress + max(0, dt) / SWEEP)

    def skip(self):
        self.progress = 1.0

    def back(self):
        if self.pending:
            return "lab:cancel", "ESC  CANCEL"
        if self.running:
            return "lab:skip", "ESC  SKIP"
        return self.origin, "ESC  BACK"

    def _primary(self):
        c = self.c
        if self.tab == 2:
            i, j = divmod(self.slot, 3)
            return "fit", engine_lab.fit_issue(c, i, j, self.revision)
        if self.test:
            return "build", engine_lab.build_issue(c, self.test)
        if self.tab == 1:
            return "tab-0", ""
        return "run", engine_lab.test_issue(c, self.tune, self.mode)

    def key(self, key):
        if key == pg.K_ESCAPE:
            return self.back()[0]
        if self.running:
            return "lab:skip" if key in (pg.K_RETURN, pg.K_SPACE) else None
        if self.pending:
            return "lab:confirm" if key == pg.K_RETURN else None
        if key == pg.K_TAB:
            return f"lab:tab-{(self.tab + 1) % 3}"
        if key == pg.K_F8:
            return "supply"
        if key == pg.K_RETURN:
            action, reason = self._primary()
            return None if reason else "lab:" + action
        if key in (pg.K_UP, pg.K_DOWN):
            step = 1 if key == pg.K_DOWN else -1
            if self.tab == 2:
                return f"lab:unit-{(self.slot + step) % 6}"
            if self.tab == 1:
                if self.index >= 0:
                    return f"lab:log-{(self.index - step) % len(self.c.lab.tests)}"
            else:
                fields = self.fields
                return f"lab:field-{fields[(self.field - fields.start + step) % len(fields)]}"
        if key in (pg.K_LEFT, pg.K_RIGHT):
            step = 1 if key == pg.K_RIGHT else -1
            if self.tab == 2:
                return f"lab:rev-{(self.revision + step) % len(self.c.lab.specs)}"
            if self.tab == 0:
                val = getattr(self.tune, SETTINGS[self.field][0])
                return f"lab:set-{self.field}-{max(0, min(4, val + 2 + step))}"
        if self.tab == 1 and self.test and key == pg.K_e:
            return "lab:edit"
        if self.tab == 0:
            if pg.K_1 <= key <= pg.K_4:
                return f"lab:map-{key - pg.K_1}"
            if key == pg.K_c:
                return "lab:calibration"
            if key == pg.K_r:
                return "lab:reset"
            if key == pg.K_t and self.test and not engine_lab.test_issue(self.c, self.tune, self.mode):
                return "lab:repeat"

    def action(self, book, cmd):
        if self.running:
            if cmd == "skip":
                self.skip()
            return
        if self.pending:
            if cmd == "cancel":
                self.pending = None
            elif cmd == "confirm":
                self._accept(book)
            return
        if cmd == "repeat" and self.tab == 0 and self.test:
            if not engine_lab.test_issue(self.c, self.tune, self.mode):
                self.pending = "run"
        elif cmd in ("run", "fit", "build"):
            if self._primary() == (cmd, ""):
                self.pending = cmd
        elif cmd.startswith("tab-"):
            self.tab = int(cmd[-1])
        elif cmd.startswith("field-"):
            self.field = int(cmd[-1])
        elif cmd.startswith("set-"):
            _, field, value = cmd.split("-")
            self.field = int(field)
            self.tune = replace(self.tune, **{SETTINGS[self.field][0]: int(value) - 2})
        elif cmd.startswith("map-"):
            self.mode = int(cmd[-1])
        elif cmd.startswith("log-"):
            self.index = int(cmd[4:])
        elif cmd == "calibration" and self.tab == 0:
            self.field = HARDWARE.start if self.field in COMBUSTION else COMBUSTION.start
        elif cmd == "reset":
            self.tune, self.mode, self.field = Tune(), 1, self.fields.start
        elif cmd == "edit":
            self.tune, self.mode = self.test.tune, self.test.mode
            self.field = COMBUSTION.start if self.tune.mixture or self.tune.ignition else HARDWARE.start
            self.tab = 0
        elif cmd.startswith("unit-"):
            self.slot = int(cmd[-1])
        elif cmd.startswith("rev-"):
            self.revision = int(cmd[-1])

    def _accept(self, book):
        c = self.c
        task, self.pending = self.pending, None
        if task == "run":
            c.test_engine(self.tune, self.mode)
            self.index = len(c.lab.tests) - 1
            self.progress = 0.0
            notice = ""
        elif task == "build":
            c.commission_engine(self.test)
            self.revision = len(c.lab.specs) - 1
            self.tab = 2
            notice = "Factory order placed." if c.lab.pending else "Select a serial to fit the new specification."
        else:
            i, j = divmod(self.slot, 3)
            c.fit_spec(i, j, self.revision)
            notice = f"{c.stock.pool.units[i][j].serial} now carries specification {engine_lab.letter(self.revision)}."
        book._commit("lab", notice)

    def render(self, s):
        c = self.c
        for i, (x, w) in enumerate(((51, 163), (221, 162), (390, 202))):
            _choice(s, f"tab-{i}", x, 171, w, 38, TABS[i], i == self.tab)
        grid = self.test.era if self.tab == 1 and self.test else c.era
        engine = grid.engines[0]
        name = grid.contracts[0].name if grid.contracts[0] else c.teams[0]
        desc = f"{name.upper()}   /   {engine.litres:.1f} L {engine.name.upper()}"
        desc += " TURBO" if engine.turbo else " N/A"
        s.t(f"{desc}   /   {engine.redline:,} RPM", 1218, 190, 17, "code", TEAL, "right", 604)
        if self.tab == 2:
            self._stock(s)
        else:
            if self.tab == 0:
                self._adjust(s)
            else:
                self._history(s)
            if s.dst is not None:
                self._chart(s)
        if self.pending or self.running:
            s.items = s.items[:1]
            if self.running:
                s.t("FULL THROTTLE SWEEP", 51, 120, 31, "title")
                s.box(382, 112, 616, 16, LINE)
                s.box(382, 112, int(616 * self.progress), 16, TEAL)
                s.hint("The test is saved. Skip to see the completed trace.")
                s.act("lab:skip", "RESULTS", side="SPACE")
            else:
                self._review(s)
            return
        self._footer(s)

    def _adjust(self, s):
        s.box(51, 225, 364, 425, WHITE)
        s.box(51, 225, 364, 40)
        s.t("PROTOTYPE", 68, 245, 16, "code", WHITE, spacing=2)
        label = "HARDWARE  C" if self.field in COMBUSTION else "COMBUSTION  C"
        s.add("lab:calibration", 170, 231, 131, 28, label)
        s.add("lab:reset", 305, 231, 103, 28, "RESET R")
        for row, i in enumerate(self.fields):
            key, title, low, high = SETTINGS[i]
            y = 265 + row * 97
            if i == self.field:
                s.box(51, y, 5, 97, GOLD)
            s.t(title, 68, y + 19, 18, "strong", TEAL if i == self.field else INK)
            s.t(f"{low}  /  {high}", 398, y + 19, 14, "code", DIM, "right", 188)
            for k in range(5):
                _choice(s, f"set-{i}-{k}", 68 + k * 67, y + 39, 62, 40,
                        _setting(i, k - 2), getattr(self.tune, key) == k - 2)
            s.line(y + 96, 68, 399)
        if self.field in COMBUSTION:
            s.t("Fuel trim applies to the selected test mode.", 68, 484, 16, "body", DIM, width=331)
            s.t("Positive timing fires the spark earlier.", 68, 512, 16, "body", DIM, width=331)
            s.line(555, 68, 399)
        s.t("Test mode", 68, 575, 18, "strong")
        s.t(MODES[self.mode].upper(), 398, 575, 15, "code", TEAL, "right")
        for k, label in enumerate(("SAVE", "STD", "PUSH", "QUAL")):
            _choice(s, f"map-{k}", 68 + k * 84, 594, 79, 40, label, self.mode == k)

    def _history(self, s):
        tests = self.c.lab.tests
        s.box(51, 225, 364, 425, WHITE)
        s.box(51, 225, 364, 38)
        for x, label in ((67, "RUN"), (121, "MAP"), (196, "POWER"), (278, "VERDICT")):
            s.t(label, x, 244, 15, "code", WHITE)
        if not tests:
            s.t("No test runs yet", 233, 372, 28, "title", TEAL, "center")
            s.t("Design your first prototype", 233, 419, 17, "strong", DIM, "center")
            s.t("on the test bed.", 233, 444, 17, "strong", DIM, "center")
            return
        total = len(tests)
        first = ((total - self.index - 1) // 6) * 6
        for pos, idx in enumerate(range(total - first - 1, max(-1, total - first - 7), -1)):
            t = tests[idx]
            chosen = idx == self.index
            y = 264 + 41 * pos
            if chosen:
                s.box(51, y, 364, 40, TEAL)
                s.box(51, y, 5, 40, GOLD)
            ink = WHITE if chosen else INK
            s.t(f"{idx + 1:02}", 68, y + 20, 18, "code", ink)
            s.t(("SAVE", "STD", "PUSH", "QUAL")[t.mode], 121, y + 20, 15, "code", ink)
            s.t(f"{t.report.peak.hp:.0f} hp", 196, y + 20, 16, "code", ink)
            ink = (MINT if chosen else TEAL) if t.report.safe else (BRASS if chosen else RED)
            s.t("PASS" if t.report.safe else "FAIL", 279, y + 20, 16, "code", ink)
            s.line(y + 40, 51, 415)
            s.add(f"lab:log-{idx}", 51, y, 315, 40, "")
        if first > 0:
            s.add(f"lab:log-{total - first}", 369, 268, 37, 29, "<")
        if total - first > 6:
            s.add(f"lab:log-{total - first - 7}", 369, 475, 37, 29, ">")
        test = self.test
        s.t(f"R{test.round_no:02}  /  {test.layout}  /  {test.base_hp:.0f} hp base", 68, 533, 16, "code", DIM)
        for i, title in enumerate(("CAM", "COMP", "PARTS")):
            x = 68 + 57 * i
            s.t(title, x, 562, 14, "code", DIM)
            s.t(_setting(i, getattr(test.tune, SETTINGS[i][0])), x, 585, 16, "code", TEAL)
        s.t(f"Fuel trim {_setting(3, test.tune.mixture)}   /   Spark {_setting(4, test.tune.ignition)}",
            68, 608, 15, "code", TEAL)
        s.add("lab:edit", 247, 556, 150, 45, "EDIT    E")
        s.t("Up / down to browse test runs", 68, 627, 15, "code", DIM)

    def _chart(self, s):
        test = self.test
        ref = test.baseline if test else engine_lab.reference(self.c, self.mode)
        report = test.report if test else ref
        top = max(ref.peak.hp, report.peak.hp, ref.torque.nm, report.torque.nm)
        limit = ceil(1.04 * top / 100) * 100
        s.box(432, 225, 789, 253, DARK)
        s.box(432, 225, 789, 4, GOLD)
        for x, label, colour in ((455, "POWER   hp", MINT), (605, "TORQUE   Nm", BRASS)):
            s.box(x, 248, 24, 3, colour)
            s.t(label, x + 34, 249, 15, "code", colour)
        if test:
            for x in range(778, 806, 11):
                s.box(x, 248, 7, 2, PALE)
            s.t("SPEC A", 817, 249, 14, "code", PALE)
        rows = report.points
        x0, x1, y0, y1 = 502, 1186, 275, 442
        last = min(len(rows) - 1, int(self.progress * len(rows)))
        cursor = last
        mx, my = self.mouse
        hover = test and not self.running and not self.pending and x0 <= mx <= x1 and y0 <= my <= y1
        if hover:
            cursor = round((mx - x0) * last / (x1 - x0))
        live = self.running or hover
        status = (f"{rows[cursor].rpm:,} RPM" if live else
                  f"RUN {self.index + 1:02}   /   {MODES[test.mode].upper()}" if test else "SPEC A    /    REFERENCE")
        s.t(status, 1196, 249, 16, "code", WHITE, "right", 289)

        def point(i, v):
            return (round(x0 + (x1 - x0) * i / (len(rows) - 1)), round(y1 - (y1 - y0) * v / limit))

        for step in range(21):
            y = point(0, step * limit / 20)[1]
            rule(s.dst, x0, y, x1, y, STEEL if step % 5 == 0 else (25, 50, 52))
            if not step % 5:
                s.t(f"{step * limit / 20:.0f}", 487, y, 14, "code", PALE, "right")
        for n, row in enumerate(rows):
            x = point(n, 0)[0]
            rule(s.dst, x, y0, x, y1, STEEL if n % 4 == 0 else (25, 50, 52))
            if not n % 4:
                s.t(f"{row.rpm:,}", x, 460, 14, "code", PALE, "center")
        s.t("RPM", 451, 460, 14, "code", PALE)
        if live:
            x = point(cursor, 0)[0]
            rule(s.dst, x, y0, x, y1, WHITE)
        for attr, colour in (("nm", BRASS), ("hp", MINT)):
            if test:
                for n, row in enumerate(ref.points[:-1]):
                    a = pg.Vector2(point(n, getattr(row, attr)))
                    b = pg.Vector2(point(n + 1, getattr(ref.points[n + 1], attr)))
                    for start in (0.0, 0.5):
                        pg.draw.aaline(s.dst, PALE, a.lerp(b, start), a.lerp(b, start + 0.32))
            path = [point(n, getattr(row, attr)) for n, row in enumerate(rows[:last + 1])]
            if len(path) > 1:
                pg.draw.lines(s.dst, colour, False, path, 3)
                pg.draw.aalines(s.dst, colour, False, path)
            if live:
                x, y = path[cursor]
                pg.draw.circle(s.dst, DARK, (x, y), 6)
                pg.draw.circle(s.dst, colour, (x, y), 5)
        s.box(432, 478, 789, 172, WHITE)
        here = rows[cursor]
        hp, tq = (here, here) if live else (report.peak, report.torque)
        ref_at_power = ref.points[cursor] if live else next(p for p in ref.points if p.rpm == hp.rpm)
        burn, stock = hp.combustion, ref_at_power.combustion
        metrics = (
            ("POWER" if live else "PEAK POWER", f"{hp.hp:.1f} hp",
             f"{hp.hp - ref.points[cursor].hp:+.1f} hp" if live else
             f"{hp.rpm:,} rpm" if not test else f"{hp.hp - ref.peak.hp:+.1f} hp"),
            ("TORQUE" if live else "PEAK TORQUE", f"{tq.nm:.1f} Nm",
             f"{tq.nm - ref.points[cursor].nm:+.1f} Nm" if live else
             f"{tq.rpm:,} rpm" if not test else f"{tq.nm - ref.torque.nm:+.1f} Nm"),
            ("FUEL FLOW" if live else "FUEL AT PEAK", f"{hp.fuel:.1f} kg/h",
             f"{hp.boost:.2f} bar" if hp.boost else "Atmospheric"),
            ("OIL / COOLANT", f"{here.oil:.0f} / {here.coolant:.0f} °C",
             f"Test wear {report.wear:.2%}" if not live else f"Hold {cursor + 1:02} / {len(rows)}"),
            ("AIR / FUEL (AFR)", f"{burn.afr:.2f}",
             f"Spec A {stock.afr:.2f}" if test else "Air / fuel by mass"),
            ("SPARK TIMING", f"{burn.advance:.1f}° BTDC",
             f"A {stock.advance:.1f}°  Target {burn.target:.1f}°" if test else f"Target {burn.target:.1f}°"),
            ("COMB. EFFICIENCY", f"{burn.efficiency:.1%}",
             f"Spec A {stock.efficiency:.1%}" if test else "Charge energy burnt"),
            ("KNOCK INDEX", f"{burn.knock:.1%}",
             f"Spec A {stock.knock:.1%}" if test else "Knock severity"),
        )
        for j, (title, value, sub) in enumerate(metrics):
            row, column = divmod(j, 4)
            x, y = 451 + 193 * column, 495 + 65 * row
            if column:
                rule(s.dst, x - 15, y - 4, x - 15, y + 49, LINE)
            s.t(title, x, y, 14, "code", DIM, spacing=1)
            s.t(value, x, y + 21, 25, "title", INK)
            s.t(sub, x, y + 41, 15, "code", TEAL, width=165)
        s.line(548, 451, 1202)
        s.line(613, 451, 1202)
        if self.running:
            msg = f"SWEEP    /    Full load at {here.rpm:,} rpm    /    Spec A at the same speed"
        elif test:
            if hover or report.safe:
                status = "PASS" if report.safe else "FAIL"
                msg = f"{status}    /    Combustion at {hp.rpm:,} rpm    /    Spec A at the same speed"
            else:
                msg = f"FAIL    /    {report.warning}"
        else:
            msg = (f"PROTOTYPE    /    Fuel trim {_setting(3, self.tune.mixture)}    "
                   f"/    Spark {_setting(4, self.tune.ignition)}    /    Test to measure")
        failed = test and not self.running and not report.safe
        s.t(msg, 451, 633, 16, "code", RED if failed else TEAL, width=747)

    def _stock(self, s):
        c = self.c
        pool = c.stock.pool
        s.box(51, 225, 610, 39)
        for x, label in ((67, "CAR"), (135, "SERIAL"), (240, "STATUS"), (355, "KM"), (446, "WEAR"), (577, "SPEC")):
            s.t(label, x, 245, 15, "code", WHITE, spacing=1)
        for row in range(6):
            i, j = divmod(row, 3)
            u = pool.units[i][j]
            top = 264 + 51 * row + (8 if i else 0)
            selected = row == self.slot
            ink = WHITE if selected else INK
            s.box(51, top, 610, 50, TEAL if selected else WHITE)
            if selected:
                s.box(51, top, 5, 50, GOLD)
            state = "FITTED" if j == pool.fitted[i] else "SPARE"
            if u.failure:
                state = "FAILED"
            if u.serial in pool.away:
                state = "AWAY"
            for x, val in ((67, f"0{7 + i}"), (240, state), (355, f"{u.km:.1f}"), (446, f"{u.severity:.1%}")):
                s.t(val, x, top + 25, 17, "code", ink)
            s.t(u.serial, 135, top + 25, 24, "title", ink)
            s.t(engine_lab.letter(u.revision), 597, top + 25, 25, "title", GOLD if selected else TEAL, "center")
            s.add(f"lab:unit-{row}", 51, top, 610, 50, "")
        build = c.lab.pending
        if build:
            s.t(f"SPEC {engine_lab.letter(len(c.lab.specs))} IN PRODUCTION", 51, 608, 22, "title", RED)
            s.t(f"Ready for round {build.due + 1:02}", 659, 608, 17, "code", TEAL, "right")
        else:
            s.t("Changing specification keeps all existing mileage and wear.", 51, 611, 16, "code", DIM)
        s.t("Up / down selects an engine. Left / right selects a specification.", 51, 639, 16, "code", DIM, width=605)
        s.box(678, 225, 543, 425)
        s.box(678, 225, 543, 5, GOLD)
        s.t("RELEASED SPECIFICATIONS", 701, 259, 16, "code", BRASS, spacing=1)
        specs = c.lab.specs
        for rev in range(engine_lab.MAX_SPECS):
            x = 702 + 84 * rev
            r = pg.Rect(x, 284, 75, 43)
            if s.dst is not None:
                toggle(s.dst, r, engine_lab.letter(rev), False, rev == self.revision, dark=True, inactive=rev >= len(specs))
            if rev < len(specs):
                s.add(f"lab:rev-{rev}", *r, "")
        tune = specs[self.revision]
        s.t(f"SPEC {engine_lab.letter(self.revision)}", 702, 366, 36, "title", WHITE)
        proof = c.lab.proofs[self.revision - 1] if self.revision else None
        label = f"R{proof.round_no:02}   /   {MODES[proof.mode].upper()} TEST" if proof else "FACTORY STANDARD"
        s.t(label, 1198, 367, 16, "code", MINT, "right")
        s.line(401, 702, 1198, STEEL)
        for j, (key, name, low, high) in enumerate(SETTINGS):
            v = getattr(tune, key)
            y = 420 + 25 * j
            s.t(name, 702, y, 17, "strong", WHITE)
            s.t(low if v < 0 else high if v else "Standard", 1092, y, 16, "code", MINT, "right")
            s.t(_setting(j, v), 1197, y, 17, "code", BRASS, "right")
        s.line(537, 702, 1198, STEEL)
        if s.dst is not None:
            report = proof.report if proof else engine_lab.reference(c)
            burn = report.peak.combustion
            labels = (
                ("TEST POWER", f"{report.peak.hp:.1f} hp"),
                ("TORQUE", f"{report.torque.nm:.1f} Nm"),
                ("TEST WEAR", f"{report.wear:.2%}"),
                ("AFR AT PEAK", f"{burn.afr:.2f}"),
                ("SPARK AT PEAK", f"{burn.advance:.1f}° BTDC"),
                ("EFF. AT PEAK", f"{burn.efficiency:.1%}"),
            )
            for i, (name, val) in enumerate(labels):
                row, column = divmod(i, 3)
                x, y = 702 + 173 * column, 553 + 53 * row
                s.t(name, x, y, 14, "code", PALE)
                s.t(val, x, y + 23, 24, "title", WHITE)

    def _review(self, s):
        c = self.c
        if self.pending == "run":
            title, fee = "RUN DYNO TEST", engine_lab.TEST_COST
            line = "25 full-load readings on a dedicated test engine."
        elif self.pending == "build":
            fee, delay = engine_lab.build_terms(c, self.test.tune)
            title = f"BUILD SPEC {engine_lab.letter(len(c.lab.specs))}"
            when = f"Ready for round {len(c.season.records) + delay + 1:02}" if delay else "Available immediately"
            line = (f"{when}. Locks this engine until winter." if c.supplier else
                    f"{when}. Locks standard supply and induction for the year.")
        else:
            i, j = divmod(self.slot, 3)
            serial = c.stock.pool.units[i][j].serial
            title = f"FIT SPEC {engine_lab.letter(self.revision)} TO {serial}"
            fee = engine_lab.FIT_COST
            line = f"Only {serial} changes. Existing mileage and wear remain."
        s.t(title, 51, 120, 30, "title", width=431)
        s.t(f"COST    £{fee}k     /     REMAINING    £{c.available - fee}k", 1007, 120,
            17, "code", TEAL, "right", 503)
        s.hint(line)
        s.act("lab:confirm", "CONFIRM")

    def _footer(self, s):
        action, reason = self._primary()
        if self.tab == 0 and self.test and not engine_lab.test_issue(self.c, self.tune, self.mode):
            s.add("lab:repeat", 692, 687, 135, 43, "RETEST  T")
        if reason:
            if self.test and self.test.report.warning == reason:
                reason = "Adjust the settings and test again."
            s.hint(reason, 436 if self.tab == 0 else 579)
            if self.tab == 2:
                s.act("lab:tab-0", "TEST BED", side="TAB")
            elif self.tab == 1:
                s.act("lab:tab-2", "SPECIFICATIONS", side="TAB")
            else:
                s.act("lab:tab-1", "TEST LOG", side="TAB")
        elif action == "run":
            s.hint("Arrows tune   /   C switches controls   /   1–4 selects test mode")
            s.act("lab:run", f"TEST   /   £{engine_lab.TEST_COST}k")
        elif action == "build":
            cost, wait = engine_lab.build_terms(self.c, self.test.tune)
            note = (f"Ready for round {len(self.c.season.records) + wait + 1:02}"
                    if wait else "Point at the graph to read each test speed.")
            s.hint(note, 433)
            s.act("lab:build", f"BUILD   /   £{cost}k")
        elif action == "fit":
            i, j = divmod(self.slot, 3)
            unit = self.c.stock.pool.units[i][j]
            s.hint(f"Change {unit.serial} to specification {engine_lab.letter(self.revision)}.")
            s.act("lab:fit", f"FIT   /   £{engine_lab.FIT_COST}k")
        else:
            s.act("lab:tab-0", "TEST BED")
