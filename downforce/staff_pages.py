"""Race engineer assignments, recruitment dossiers and contract review."""

from textwrap import wrap

import pygame as pg

from .draw import DARK, DIM, GOLD, INK, LINE, RED, TEAL, WHITE

BRASS = (255, 210, 120)
MINT = (144, 235, 192)
STEEL = (64, 86, 83)
RATINGS = ("Technical", "Communication", "Strategy", "Composure", "Understanding", "Experience")


def _term(years):
    return f"{years} year{'s' if years != 1 else ''}"


class StaffDesk:
    def __init__(self, career):
        self.c = career
        self.seat = 0
        self.row = 0
        self.pending = None
        self._select(0)

    @property
    def engineer(self):
        return self.c.staff.candidates[self.row - 1] if self.row else self.c.staff.engineers[self.seat]

    @property
    def terms(self):
        return self.seat, self.engineer.uid, self.years

    def _select(self, row):
        self.row = row
        self.years = 1 if row else min(3, self.engineer.years + 1)

    def _issue(self):
        return self.c.staff_swap_issue() if self.pending == "swap" else self.c.staff_quote(*self.terms).issue

    def back(self):
        return ("staff:cancel", "ESC  CANCEL") if self.pending else ("office", "ESC  OFFICE")

    def key(self, key):
        if key == pg.K_ESCAPE:
            return self.back()[0]
        if key == pg.K_RETURN:
            if not self._issue():
                return "staff:confirm" if self.pending else "staff:review"
            return None
        if self.pending:
            return None
        if key in (pg.K_7, pg.K_8):
            return f"staff:seat-{key - pg.K_7}"
        if key in (pg.K_UP, pg.K_DOWN):
            direction = 1 if key == pg.K_DOWN else -1
            return f"staff:row-{(self.row + direction) % (len(self.c.staff.candidates) + 1)}"
        if self.c.winter and key in (pg.K_LEFT, pg.K_RIGHT):
            direction = 1 if key == pg.K_RIGHT else -1
            return f"staff:term-{min(3, max(1, self.years + direction))}"
        if key == pg.K_s and not self.c.staff_swap_issue():
            return "staff:swap"
        if key == pg.K_u:
            return "mechanics"
        if key == pg.K_i:
            return "strategists"
        return None

    def action(self, book, cmd):
        if cmd == "cancel":
            self.pending = None
        elif self.pending:
            if cmd == "confirm":
                self._confirm(book)
        elif cmd.startswith("seat-"):
            self.seat = int(cmd[-1])
            self._select(0)
        elif cmd.startswith("row-"):
            self._select(int(cmd[-1]))
        elif cmd.startswith("term-"):
            self.years = int(cmd[-1])
        elif cmd == "review" and not self._issue():
            self.pending = "deal"
        elif cmd == "swap" and not self.c.staff_swap_issue():
            self.pending = "swap"

    def _confirm(self, book):
        if self.pending == "swap":
            self.c.swap_engineers()
            notice = "Race engineers swapped between cars 07 and 08."
        else:
            engineer = self.engineer
            signing = bool(self.row)
            self.c.hire_engineer(*self.terms)
            notice = (
                f"{engineer.name} signed for car {7 + self.seat:02}."
                if signing
                else f"{engineer.name} extended for {_term(self.years)}."
            )
        self.pending = None
        self._select(0)
        book._commit("staff", notice)

    def render(self, s):
        c = self.c
        s.t("RACE ENGINEERS", 51, 124, 40, "title")
        season = "WINTER MARKET" if c.winter else "SEASON ROSTER"
        s.t(f"{c.year}   /   {season}", 1220, 113, 16, "code", TEAL, "right", spacing=1)
        s.t(f"£{c.available}k AVAILABLE", 1220, 142, 17, "code", INK, "right")
        for i, engineer in enumerate(c.staff.engineers):
            self._assigned(s, i, engineer)
        if self.pending:
            self._review(s)
        else:
            s.add("mechanics", 758, 102, 195, 43, "PIT CREW   U")
            s.add("strategists", 558, 102, 187, 43, "STRATEGIST   I")
            self._market(s)
            self._dossier(s)
            keys = "7 / 8   Car     ↑ / ↓   Engineer"
            s.hint(keys + "     ← / →   Term" if c.winter else keys)

    def _assigned(self, s, i, engineer):
        c = self.c
        x = 51 + i * 594
        active = i == self.seat
        ink = WHITE if active else INK
        accent = MINT if active else TEAL
        s.box(x, 164, 576, 120, TEAL if active else WHITE)
        s.box(x, 164, 6, 120, GOLD if active else LINE)
        deal = c.market.seats[i]
        driver = c.market.drivers[deal.driver].name if deal else "Vacant driver seat"
        s.t(f"CAR {7 + i:02}   /   {driver}", x + 22, 190, 17, "code", ink, width=401)
        s.t(engineer.name.upper(), x + 21, 225, 31, "title", ink, width=401)
        term = f"{_term(engineer.years)} left" if engineer.years else "Expired"
        pay = f"£{engineer.salary}k / yr" if engineer.salary else "In-house"
        s.t(f"{pay}   /   {term}", x + 22, 258, 16, "code", accent)
        s.t("CHEMISTRY", x + 553, 209, 15, "code", accent, "right")
        s.t(f"{c.staff.chemistry[i]:.0%}" if deal else "—", x + 553, 245, 31, "title", ink, "right")
        if not self.pending:
            s.add(f"staff:seat-{i}", x, 164, 576, 120, "")

    def _market(self, s):
        s.t("FREE AGENTS", 51, 320, 26, "title")
        s.t("ANNUAL ASK", 607, 322, 15, "code", DIM, "right", spacing=1)
        for row, engineer in enumerate(self.c.staff.candidates, 1):
            y = 343 + (row - 1) * 57
            active = row == self.row
            ink = WHITE if active else INK
            s.box(51, y, 576, 53, TEAL if active else WHITE)
            if active:
                s.box(51, y, 6, 53, GOLD)
            s.t(engineer.name.upper(), 72, y + 26, 24, "title", ink, width=420)
            s.t(f"£{engineer.salary}k", 607, y + 26, 18, "code", ink, "right")
            s.add(f"staff:row-{row}", 51, y, 576, 53, "")
        s.line(584, 51, 627)
        issue = self.c.staff_swap_issue()
        if issue:
            s.t("SWAP ENGINEERS", 51, 608, 16, "code", DIM, spacing=1)
            s.t(issue, 51, 636, 17, "strong", RED, width=576)
        else:
            s.add("staff:swap", 51, 597, 231, 45, "SWAP ENGINEERS  S")
            s.t("Exchange the two car assignments.", 299, 619, 17, "strong", DIM, width=328)

    def _dossier(self, s):
        e = self.engineer
        quote = self.c.staff_quote(*self.terms)
        s.box(645, 303, 576, 350, DARK)
        s.box(645, 303, 576, 4, GOLD)
        s.t("FREE AGENT" if self.row else "ASSIGNED ENGINEER", 665, 328, 15, "code", BRASS, spacing=1)
        s.t(f"CAR {7 + self.seat:02}", 1200, 328, 16, "code", MINT, "right")
        s.t(e.name.upper(), 665, 360, 35, "title", WHITE, width=534)
        s.t(f"MORALE {e.morale}     LOYALTY {e.loyalty}", 665, 390, 16, "code", MINT)
        s.line(404, 665, 1200, STEEL)
        for i, label in enumerate(RATINGS):
            col, row = divmod(i, 3)
            x, y = 665 + 272 * col, 423 + 26 * row
            value = getattr(e, label.lower())
            s.t(label, x, y, 16, "strong", WHITE)
            s.box(x + 138, y - 3, 77, 6, STEEL)
            s.box(x + 138, y - 3, round(77 * value / 100), 6, MINT)
            s.t(value, x + 244, y, 16, "code", WHITE, "right")
        s.line(491, 665, 1200, STEEL)
        if not self.c.winter:
            s.t("CONTRACTS CLOSED", 665, 531, 26, "title", BRASS)
            s.t(quote.issue, 665, 571, 18, "strong", WHITE, width=534)
            return
        s.t("TERM", 665, 519, 16, "code", BRASS)
        for n in range(1, 4):
            s.add(f"staff:term-{n}", 759 + 96 * (n - 1), 503, 89, 33, f"{n} YR")
        s.t("NEW ANNUAL PAY", 665, 561, 16, "code", WHITE)
        s.t("DUE ON SIGNING", 665, 587, 16, "code", WHITE)
        quoted = not quote.issue or quote.salary
        s.t(f"£{quote.salary}k" if quoted else "—", 1200, 561, 19, "code", MINT, "right")
        s.t(f"£{quote.cost}k" if quoted else "—", 1200, 587, 19, "code", MINT, "right")
        s.line(604, 665, 1200, STEEL)
        if quote.issue:
            for j, line in enumerate(wrap(quote.issue, width=55)):
                s.t(line, 665, 620 + 19 * j, 17, "strong", BRASS, width=534)
        else:
            if self.row:
                note = f"Replaces {self.c.staff.engineers[self.seat].name} on car {7 + self.seat:02}."
            elif not e.years:
                note = "Renew before registration to keep this engineer."
            else:
                note = "The new term includes this season."
            s.t(note, 665, 629, 17, "strong", WHITE, width=534)
            s.act("staff:review", "REVIEW HIRE" if self.row else "REVIEW EXTENSION")

    def _review(self, s):
        s.box(51, 303, 1170, 350, DARK)
        s.box(51, 303, 1170, 4, GOLD)
        if self.pending == "swap":
            title = "SWAP ENGINEERS?"
            subtitle = "Both engineers will move to the other car."
            rows = (
                ("Car 07", self.c.staff.engineers[1].name),
                ("Car 08", self.c.staff.engineers[0].name),
                ("Cost", "£0k"),
            )
            label = "CONFIRM SWAP"
        else:
            quote = self.c.staff_quote(*self.terms)
            title = "REVIEW HIRE" if self.row else "REVIEW EXTENSION"
            subtitle = f"{self.engineer.name}   /   Car {7 + self.seat:02}"
            rows = (
                ("Contract term", f"{_term(self.years)} including this season"),
                ("Annual pay", f"£{quote.salary}k"),
                ("Due on signing", f"£{quote.cost}k"),
                ("Available after signing", f"£{self.c.available - quote.cost}k"),
            )
            label = "CONFIRM HIRE" if self.row else "CONFIRM EXTENSION"
        s.t(title, 76, 344, 35, "title", WHITE)
        s.t(subtitle, 76, 387, 20, "strong", MINT)
        s.line(407, 76, 1196, STEEL)
        for i, (caption, value) in enumerate(rows):
            y = 433 + i * 43
            s.t(caption, 76, y, 19, "strong", WHITE)
            s.t(value, 1196, y, 19, "code", MINT, "right")
            s.line(y + 21, 76, 1196, STEEL)
        if issue := self._issue():
            s.t(issue, 76, 630, 17, "strong", BRASS, width=1120)
        else:
            if self.pending == "deal" and self.row:
                name = self.c.staff.engineers[self.seat].name
                s.t(f"{name} will leave the team.", 76, 630, 17, "strong", BRASS)
            s.hint("Confirm to apply and save.")
            s.act("staff:confirm", label)
