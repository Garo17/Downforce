"""Pit crew assignments, readiness and between-race training."""

from textwrap import wrap

import pygame as pg

from .draw import DARK, DIM, GOLD, INK, LINE, PAPER, RED, TEAL, WHITE
from .mechanics import COSTS, ROLES, ability

BRASS = (255, 210, 120)
MINT = (144, 235, 192)
STEEL = (64, 86, 83)
TINT = (215, 232, 217)
ACTIVE = len(ROLES) - 2
SESSIONS = {
    "drill": ("Stop drills", "Builds speed and cohesion. Adds fatigue."),
    "checks": ("Procedure checks", "Builds precision and composure. Adds fatigue."),
    "rest": ("Recovery day", "Reduces fatigue and lifts morale."),
}
RATINGS = (
    "Speed",
    "Precision",
    "Composure",
    "Fitness",
    "Fatigue",
    "Morale",
    "Experience",
)


def _cost(job):
    cost = COSTS[job]
    return f"£{cost}k" if cost else "Free"


class MechanicsDesk:
    def __init__(self, career, origin):
        self.c = career
        self.origin = origin
        self.row = 0
        self.source = None
        self.pending = None

    def back(self):
        if self.pending:
            return "mechanics:cancel", "ESC  CANCEL"
        if self.source is not None:
            return "mechanics:clear", "ESC  CLEAR"
        return (
            self.origin,
            "ESC  PERSONNEL" if self.origin == "staff" else "ESC  OFFICE",
        )

    def key(self, key):
        if key == pg.K_ESCAPE:
            return self.back()[0]
        if self.pending:
            if key == pg.K_RETURN and not self.c.crew_issue(self.pending):
                return "mechanics:confirm"
            return None
        if key in (pg.K_UP, pg.K_DOWN):
            offset = 1 if key == pg.K_DOWN else -1
            return f"mechanics:row-{(self.row + offset) % len(ROLES)}"
        if key == pg.K_RETURN and not self.c.crew_issue():
            return "mechanics:swap"
        if pg.K_1 <= key <= pg.K_3:
            job = tuple(SESSIONS)[key - pg.K_1]
            if not self.c.crew_issue(job):
                return f"mechanics:train-{job}"
        if key == pg.K_p:
            return "staff"
        return None

    def action(self, book, cmd):
        if self.pending:
            if cmd == "cancel":
                self.pending = None
            elif cmd == "confirm":
                job = self.pending
                self.c.train_crew(job)
                self.pending = self.source = None
                book._commit("mechanics", SESSIONS[job][0] + " completed.")
            return
        if cmd == "clear":
            self.source = None
        elif cmd.startswith("row-"):
            self.row = int(cmd.removeprefix("row-"))
        elif cmd == "swap":
            self._swap(book)
        elif cmd.startswith("train-"):
            job = cmd.removeprefix("train-")
            if not self.c.crew_issue(job):
                self.pending = job

    def _swap(self, book):
        if self.row == self.source:
            self.source = None
        elif self.source is not None:
            self.c.swap_mechanics(self.source, self.row)
            notice = f"{ROLES[self.source]} and {ROLES[self.row]} exchanged."
            self.source = None
            book._commit("mechanics", notice)
        elif not self.c.crew_issue():
            self.source = self.row

    def render(self, s):
        crew = self.c.mechanics
        active = crew.members[:ACTIVE]
        s.t("PIT CREW", 51, 120, 46, "title")
        s.t("Six on duty · Two reserves", 52, 159, 18, "strong", DIM)
        summaries = (
            ("COHESION", f"{crew.cohesion}/100"),
            ("ON-DUTY FATIGUE", f"{sum(m.fatigue for m in active) / ACTIVE:.0f}/100"),
            ("STOP PACE", crew.mode.upper()),
        )
        for i, (label, value) in enumerate(summaries):
            x = 639 + i * 196
            s.box(x, 100, 190, 67, DARK)
            s.box(x, 100, 190, 3, GOLD if i == 2 else TEAL)
            s.t(label, x + 13, 121, 14, "code", BRASS, spacing=1)
            s.t(value, x + 12, 147, 25, "title", WHITE)
        if self.pending:
            self._review(s)
            return
        swap_issue = self.c.crew_issue()
        training_issues = {job: self.c.crew_issue(job) for job in SESSIONS}
        self._roster(s)
        self._profile(s, swap_issue)
        self._training(s, training_issues)
        keys = ["↑ / ↓  Inspect"]
        if not swap_issue:
            keys.append("ENTER  Mark or swap")
        if not all(training_issues.values()):
            keys.append("1–3  Train")
        s.hint("     ".join(keys))
        if not self.c.winter and not self.c.season.complete:
            s.add("calendar", 1052, 687, 169, 43, "SEASON DESK")
            s.t("Weekend  /  Pit crew [8]", 1036, 710, 16, "code", TEAL, "right")
        else:
            s.t(
                "Set pace at the race weekend · Pit crew [8]",
                1221,
                710,
                16,
                "code",
                TEAL,
                "right",
                386,
            )

    def _roster(self, s):
        s.box(51, 185, 700, 34, DARK)
        for x, label, align in (
            (66, "DUTY", "left"),
            (239, "MECHANIC", "left"),
            (523, "FATIGUE", "right"),
            (609, "MORALE", "right"),
            (734, "ROLE FIT", "right"),
        ):
            s.t(label, x, 202, 14, "code", WHITE, align, spacing=1)
        for i, member in enumerate(self.c.mechanics.members):
            y = 220 + i * 36
            focused = i == self.row
            marked = i == self.source
            ink = WHITE if focused else INK
            accent = MINT if focused else TEAL
            bg = (
                TEAL if focused else TINT if marked else PAPER if i >= ACTIVE else WHITE
            )
            s.box(51, y, 700, 34, bg)
            if focused or marked:
                s.box(51, y, 5, 34, GOLD)
            if i == ACTIVE:
                s.line(y - 1, 51, 751)
            s.t(ROLES[i], 66, y + 17, 16, "code", ink)
            s.t(member.name, 239, y + 17, 20, "strong", ink, width=207)
            s.t(
                member.fatigue,
                523,
                y + 17,
                17,
                "code",
                RED if member.fatigue >= 60 and not focused else ink,
                "right",
            )
            s.t(member.morale, 609, y + 17, 17, "code", ink, "right")
            fit = (
                "MARKED"
                if marked
                else "Reserve"
                if i >= ACTIVE
                else "Specialist"
                if i == member.specialty
                else "Cross-duty"
            )
            s.t(fit, 734, y + 17, 15, "code", accent, "right")
            s.add(f"mechanics:row-{i}", 51, y, 700, 34, "")

    def _profile(self, s, issue):
        m = self.c.mechanics.members[self.row]
        s.box(772, 185, 449, 321, DARK)
        s.box(772, 185, 449, 4, GOLD)
        s.t(ROLES[self.row].upper(), 790, 211, 15, "code", BRASS, spacing=1)
        readiness = (
            f"READINESS {ability(m, self.row)}/100"
            if self.row < ACTIVE
            else "ON STANDBY"
        )
        s.t(readiness, 1202, 211, 15, "code", MINT, "right")
        s.t(m.name.upper(), 789, 240, 31, "title", WHITE, width=416)
        s.t(f"Specialty · {ROLES[m.specialty]}", 790, 271, 17, "strong", MINT)
        s.line(288, 790, 1202, STEEL)
        for i, label in enumerate(RATINGS):
            col, row = divmod(i, 4)
            x, y = 790 + 213 * col, 308 + 24 * row
            value = getattr(m, label.lower())
            s.t(label, x, y, 16, "strong", WHITE)
            s.box(x + 98, y - 3, 70, 6, STEEL)
            s.box(
                x + 98,
                y - 3,
                round(70 * value / 100),
                6,
                BRASS if label == "Fatigue" else MINT,
            )
            s.t(value, x + 190, y, 16, "code", WHITE, "right")
        s.line(397, 790, 1202, STEEL)
        s.t(
            f"STOPS  {m.stops}   /   ERRORS  {m.errors}",
            790,
            418,
            16,
            "code",
            WHITE,
            width=408,
        )
        s.line(438, 790, 1202, STEEL)
        if issue:
            s.t("DUTY SWAPS LOCKED", 790, 470, 17, "code", BRASS, spacing=1)
            return
        if self.source is None:
            label = "MARK FOR SWAP"
        elif self.row == self.source:
            label = "CLEAR MARK"
        else:
            label = "SWAP DUTIES"
        s.add("mechanics:swap", 790, 451, 412, 39, label, "ENTER")

    def _training(self, s, issues):
        s.t("CREW TRAINING", 51, 534, 24, "title")
        common_issue = (
            next(iter(issues.values())) if len(set(issues.values())) == 1 else ""
        )
        status = (
            common_issue
            or f"ONE SESSION BETWEEN RACES     /     £{self.c.available}k AVAILABLE"
        )
        s.t(status, 1221, 534, 15, "code", RED if common_issue else DIM, "right")
        for i, (job, (name, description)) in enumerate(SESSIONS.items()):
            x = 51 + i * 393
            issue = issues[job]
            s.box(x, 554, 384, 99, PAPER if issue else WHITE)
            s.box(x, 554, 384, 3, LINE if issue else TEAL)
            s.t(
                name.upper(), x + 13, 577, 23, "title", DIM if issue else INK, width=265
            )
            s.t(_cost(job), x + 370, 577, 17, "code", DIM if issue else TEAL, "right")
            s.t(description, x + 13, 603, 17, "strong", DIM, width=357)
            if not issue:
                s.t(
                    f"REVIEW SESSION  {i + 1}", x + 13, 632, 15, "code", TEAL, spacing=1
                )
                s.add(f"mechanics:train-{job}", x, 554, 384, 99, "")
            elif not common_issue:
                lines = wrap(issue, 45)
                for j, line in enumerate(lines):
                    s.t(
                        line,
                        x + 13,
                        627 + 16 * j if len(lines) > 1 else 632,
                        15,
                        "strong",
                        RED,
                        width=357,
                    )

    def _review(self, s):
        job = self.pending
        name, description = SESSIONS[job]
        s.box(51, 185, 1170, 468, DARK)
        s.box(51, 185, 1170, 4, GOLD)
        s.t("CONFIRM CREW TRAINING", 80, 222, 16, "code", BRASS, spacing=1)
        s.t(name.upper(), 79, 276, 46, "title", WHITE)
        s.t(description, 80, 326, 22, "strong", MINT)
        s.line(354, 80, 1193, STEEL)
        rows = (
            ("Participants", "All eight mechanics"),
            ("Cost", _cost(job)),
            ("Available after training", f"£{self.c.available - COSTS[job]}k"),
        )
        for i, (caption, value) in enumerate(rows):
            y = 388 + 54 * i
            s.t(caption, 80, y, 20, "strong", WHITE)
            s.t(value, 1192, y, 20, "code", MINT, "right")
            s.line(y + 27, 80, 1193, STEEL)
        s.t(
            "This uses your one crew session between races.",
            80,
            585,
            20,
            "strong",
            WHITE,
        )
        if issue := self.c.crew_issue(job):
            s.t(issue, 80, 620, 18, "strong", BRASS, width=1113)
        else:
            s.act("mechanics:confirm", "CONFIRM TRAINING", x=798, w=423)
            s.hint("Confirm to train and save.")
