"""Constructor's research register, prototype drawings and matched test laps."""

import pygame as pg

from . import research_art
from .draw import DARK, DIM, INK, LINE, RED, TEAL, WHITE
from .factory import DEPARTMENTS, STUDIES
from .research import METHODS, RESULTS, TEST_FEE, brief, closed, propose
from .staff_pages import BRASS, MINT


class ResearchDesk:
    def __init__(self, c, origin):
        self.c, self.origin = c, origin
        self.lab = c.research
        self.i = next((i for i, s in enumerate(self.lab.studies) if s), 0)
        self.method = 0
        self.pending = self.trial = None

    @property
    def study(self):
        return self.lab.studies[self.i]

    @property
    def plan(self):
        return self.study.plan if self.study else propose(self.c, self.i, self.method)

    def back(self):
        if self.pending or self.trial:
            return "research:cancel", "ESC  CANCEL"
        return self.origin, "ESC  BACK"

    def _target(self, seat):
        return None if self.lab.fitted[seat] == self.i else self.i

    def key(self, key):
        if key == pg.K_ESCAPE:
            return self.back()[0]
        if self.trial:
            return None
        if key == pg.K_RETURN and self.pending:
            return "research:confirm"
        if self.pending:
            return None
        if key == pg.K_F6:
            return "materials"
        if key == pg.K_F7:
            return "parts"
        if key == pg.K_f:
            return "factory"
        if key == pg.K_d:
            return "works"
        if pg.K_1 <= key <= pg.K_5:
            return f"research:topic-{key - pg.K_1}"
        if key in (pg.K_UP, pg.K_DOWN):
            return f"research:topic-{(self.i + (1 if key == pg.K_DOWN else -1)) % 5}"
        if not self.study:
            if key in (pg.K_LEFT, pg.K_RIGHT, pg.K_TAB):
                return f"research:route-{1 - self.method}"
            if key == pg.K_RETURN and not self.lab.issue(self.c, self.plan):
                return "research:review"
        elif self.study.ready:
            if key == pg.K_t and not self.lab.test_issue(self.c, self.i):
                return "research:test"
            if key in (pg.K_7, pg.K_8):
                seat = key - pg.K_7
                if not self.lab.fit_issue(self.c, seat, self._target(seat)):
                    return f"research:fit-{seat}"
        return None

    def action(self, book, cmd):
        c = self.c
        if cmd == "cancel":
            if self.trial:
                self.trial.cancel()
            self.trial = self.pending = None
        elif self.trial:
            return
        elif self.pending:
            if cmd == "confirm":
                self.lab.fund(c, self.pending)
                self.pending = None
                book._commit("research", "Prototype ready to test." if c.winter else "Factory order signed.")
        elif cmd in (f"topic-{i}" for i in range(5)):
            self.i = int(cmd[-1])
        elif not self.study:
            if cmd in ("route-0", "route-1"):
                self.method = int(cmd[-1])
            elif cmd == "review" and not self.lab.issue(c, self.plan):
                self.pending = self.plan
        elif self.study.ready:
            if cmd == "test" and not self.lab.test_issue(c, self.i):
                self.trial = self.lab.track_test(c, self.i, book.assets)
            elif cmd in ("fit-0", "fit-1"):
                seat = int(cmd[-1])
                target = self._target(seat)
                self.lab.fit(c, seat, target)
                name = brief(c.year, self.i)[0] if target is not None else "Standard build"
                book._commit("research", f"Car 0{seat + 7}   /   {name}")

    def update(self, book):
        if self.trial is None:
            return
        try:
            if not self.trial.run_slice():
                return
            self.lab.validate(self.c, self.i, self.trial)
        except (ValueError, OSError, pg.error):
            self.trial = None
            book.notice = "Test interrupted. No fee charged."
            return
        self.trial = None
        book._commit("research", "Test complete. Wear reduced by 4 points.")


    def render(self, s):
        c = self.c
        frozen = self.pending or self.trial
        phase = "WINTER" if c.winter else f"ROUND {min(len(c.season.records) + 1, 12):02}"
        s.t("RESEARCH", 51, 122, 47, "title")
        s.t(f"{c.year}   /   {phase}", 52, 155, 16, "code", TEAL, spacing=2)
        for seat, i in enumerate(self.lab.fitted):
            x = 389 + seat * 275
            s.t(f"CAR  0{seat + 7}", x, 111, 14, "code", DIM, spacing=2)
            title = brief(c.year, i)[0] if i is not None else "Standard build"
            s.t(title, x, 145, 23, "strong", TEAL if i is not None else INK, width=250)
        s.t("AVAILABLE", 1221, 111, 14, "code", DIM, "right", spacing=1)
        s.t(f"£{c.available}k", 1221, 144, 33, "title", TEAL, "right")
        s.line(175, col=INK)
        s.t("DESIGN BRIEFS", 51, 203, 15, "code", DIM, spacing=2)
        s.t("1 – 5", 395, 203, 15, "code", DIM, "right")
        for i, department in enumerate(DEPARTMENTS):
            row = self.lab.studies[i]
            y = 222 + i * 87
            focus = self.i == i
            s.box(51, y, 345, 80, TEAL if focus else WHITE)
            s.t(str(i + 1), 72, y + 41, 25, "title", BRASS if focus else DIM)
            s.t(department.upper(), 105, y + 22, 13, "code", MINT if focus else DIM, spacing=1)
            s.t(brief(c.year, i)[0], 104, y + 52, 22, "strong", WHITE if focus else INK, width=267)
            if row:
                state = "PROVEN" if row.proven else "READY" if row.ready else "IN BUILD"
                s.t(state, 381, y + 22, 13, "code", BRASS if focus else TEAL, "right")
            if not frozen:
                s.add(f"research:topic-{i}", 51, y, 345, 80, "")
        s.box(415, 191, 806, 459, WHITE)
        s.box(415, 191, 806, 3, INK)
        name, goal = brief(c.year, self.i)
        s.t(name.upper(), 437, 228, 34, "title", width=531)
        s.t(goal, 438, 262, 19, "strong", DIM, width=540)
        study = self.study
        ready = study and study.ready
        plan = self.plan
        tag = (RESULTS[plan.outcome(c)] if ready else "In build" if study else
               "Review order" if self.pending else "Proposal")
        s.box(998, 210, 202, 39, DARK)
        s.t(tag.upper(), 1099, 230, 16, "code", BRASS, "center", 191, 1)
        if s.dst is not None:
            research_art.draw(s.dst, 438, 289, self.i)
        delta = study.modification(c) if ready else plan.target(c.year)
        s.t("PROTOTYPE  /  VS STANDARD" if ready else "DESIGN TARGET", 826, 299, 15, "code", TEAL, spacing=1)
        stats = (
            ("Base power", f"{delta.hp:+} hp", delta.hp),
            ("Dry mass", f"{delta.kg:+} kg", -delta.kg),
            ("Grip", f"{delta.grip / 10:+.1f}%", delta.grip),
            ("Wear factor", f"{delta.wear:+} pts", -delta.wear),
        )
        for j, (caption, value, sign) in enumerate(stats):
            y = 336 + 36 * j
            s.line(y - 18, 826, 1198)
            s.t(caption, 826, y, 18, "strong")
            colour = TEAL if sign > 0 else RED if sign < 0 else DIM
            s.t(value if sign else "—", 1197, y, 20, "code", colour, "right")
        s.line(480, 437, 1199, INK)
        if self.trial:
            self._running(s)
        elif ready:
            self._release(s)
        elif study:
            self._building(s)
        else:
            self._proposal(s, plan)


    def _proposal(self, s, plan):
        c = self.c
        n = c.project_rounds(STUDIES[self.i], plan.rounds)
        delivery = "Winter build" if c.winter else f"Ready R{len(c.season.records) + n + 1:02}"
        for j, method in enumerate(METHODS):
            x = 438 + 182 * j
            on = j == self.method
            s.box(x, 496, 175, 44, TEAL if on else WHITE)
            s.box(x, 496, 175, 44, TEAL if on else LINE, 1)
            s.t(method.upper(), x + 87, 518, 16, "code", WHITE if on else DIM, "center", spacing=1)
            if not self.pending:
                s.add(f"research:route-{j}", x, 496, 175, 44, "")
        s.t(f"{delivery}   /   £{plan.cost}k", 439, 569, 24, "strong", width=360)
        s.t(f"Design skill  {plan.skill}/100", 826, 511, 17, "code", DIM)
        s.t(f"Setback        {plan.risk:2}%", 826, 542, 17, "code", RED)
        s.t(f"Breakthrough   {plan.upside:2}%", 826, 573, 17, "code", TEAL)
        s.line(594, 438, 1198)
        issue = self.lab.issue(c, plan)
        note = "Allow 7 extra wear points until tested and race proven."
        if self.pending:
            note = f"£{c.available - plan.cost}k will remain. No second research brief here this year."
        s.t(issue or note, 439, 620, 17, "code", RED if issue else INK, width=760)
        if self.pending:
            s.hint("One prototype per department each season.")
            s.act("research:confirm", f"FUND DESIGN   £{plan.cost}k")
        else:
            s.hint("1–5  Brief   ← →  Approach   F  Factory   F7  Parts")
            if not issue:
                s.act("research:review", "REVIEW PROPOSAL")

    def _building(self, s):
        c = self.c
        part = STUDIES[self.i]
        job = c.factory.active(self.i)
        pct = job.done * 100 // job.work
        s.t(f"{METHODS[self.plan.method]}   /   Factory progress", 438, 516, 22, "strong")
        s.t(f"{pct}%   /   DUE R{c.due_round(part):02}", 1198, 516, 19, "code", TEAL, "right")
        s.box(438, 547, 760, 11, LINE)
        s.box(438, 547, round(760 * pct / 100), 11, TEAL)
        s.t("Record a Grand Prix to advance the build.", 438, 606, 17, "code", DIM)
        s.act("factory", "VIEW FACTORY", side="F")

    def _running(self, s):
        trial = self.trial
        s.t(f"TRACK TEST   /   {trial.track_name.replace('_', ' ').upper()}", 438, 519, 23, "title")
        s.t(trial.status, 1197, 519, 18, "code", TEAL, "right")
        s.box(438, 547, 760, 11, LINE)
        s.box(438, 547, round(760 * trial.progress), 11, TEAL)
        label = f"Reference   {trial.bare.lap:.3f} s" if trial.bare else "Setting reference time"
        s.t(label, 438, 603, 18, "code")
        s.t(f"{trial.progress:.0%}", 1198, 603, 20, "code", TEAL, "right")
        s.hint("Same driver, fuel, tyres and dry track. Cancel free.")

    def _release(self, s):
        c, row = self.c, self.study
        if row.test:
            t = row.test
            track = self.c.season.calendar[t.circuit].replace("_", " ")
            s.t(f"{track}   /   Test", 437, 509, 19, "strong", width=222)
            s.t(f"{t.delta:+.3f} s", 798, 509, 21, "code", TEAL if t.delta <= 0 else RED, "right")
            s.t(f"Base  {t.reference_ms/1000:.3f} s   Test  {t.candidate_ms/1000:.3f} s",
                438, 551, 17, "code", DIM, width=361)
        else:
            s.t("Track validation", 438, 509, 21, "strong")
            s.t("Measure lap time and cut wear by 4 pts.", 438, 550, 16, "code", DIM, width=361)
            if not self.lab.test_issue(c, self.i):
                s.act("research:test", f"RUN TRACK TEST   £{TEST_FEE}k", side="T")
        for seat in range(2):
            x = 826 + seat * 191
            target = self._target(seat)
            title = ("REMOVE" if target is None else "FIT") + f"   0{seat + 7}"
            if self.lab.fit_issue(c, seat, target):
                s.box(x, 506, 180, 49, LINE, 1)
                s.t(f"0{seat + 7}   LOCKED", x + 90, 531, 16, "code", DIM, "center")
            else:
                s.add(f"research:fit-{seat}", x, 506, 180, 49, title)
        s.line(578, 438, 1198)
        if row.proven:
            status = f"Proven by 0{7 + row.tester} at R{row.proven:02}. Both cars can use this design."
        else:
            status = "Finish a GP with this part to unlock a second copy and cut wear by 3 pts."
        s.t(closed(c) or status, 438, 612, 17, "code", TEAL, width=760)
        hint = "7 / 8   Fit or remove    One experimental part per car"
        if not row.test and not closed(c):
            hint = self.lab.test_issue(c, self.i) or hint
        s.hint(hint)

