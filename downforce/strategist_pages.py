"""Career office strategist ratings and recruitment review."""

import pygame as pg

from .draw import DARK, DIM, GOLD, INK, LINE, TEAL, WHITE
from .staff_pages import BRASS, MINT, STEEL
from .strategists import RATINGS

EFFECTS = (
    "Pit timing and gap estimates",
    "Rain and drying forecasts",
    "Remaining tyre life",
    "Attack threshold",
    "Advice under pressure",
    "Timing and gap estimates",
    "Response to changing conditions",
)


class StrategistDesk:
    def __init__(self, career):
        self.c = career
        self.recruits = career.strategist_market
        self.row = 0
        self.review = False

    @property
    def offer(self):
        return self.recruits[self.row - 1] if self.row else None

    @property
    def incumbent(self):
        return self.c.season.strategist

    def back(self):
        return ("strategists:cancel", "ESC  CANCEL") if self.review else ("office", "ESC  OFFICE")

    def key(self, key):
        if key == pg.K_ESCAPE:
            return self.back()[0]
        if key == pg.K_RETURN and self.offer and not self.c.strategist_issue(self.offer):
            return "strategists:confirm" if self.review else "strategists:review"
        if not self.review and key in (pg.K_UP, pg.K_DOWN):
            direction = 1 if key == pg.K_DOWN else -1
            return f"strategists:row-{(self.row + direction) % (len(self.recruits) + 1)}"
        return None

    def action(self, book, cmd):
        if cmd == "cancel":
            self.review = False
        elif self.review:
            if cmd == "confirm":
                name = self.offer.strategist.name
                self.c.hire_strategist(name)
                self.recruits = self.c.strategist_market
                self.row = 0
                self.review = False
                book._commit("strategists", f"{name} joined as race strategist.")
        elif cmd.startswith("row-"):
            self.row = int(cmd.removeprefix("row-"))
        elif cmd == "review" and self.offer and not self.c.strategist_issue(self.offer):
            self.review = True

    def render(self, s):
        s.t("RACE STRATEGISTS", 51, 124, 40, "title")
        period = "WINTER MARKET" if self.c.winter else "SEASON ROSTER"
        s.t(f"{self.c.year}   /   {period}", 1221, 111, 16, "code", TEAL, "right", spacing=1)
        s.t(f"£{self.c.available}k AVAILABLE", 1221, 142, 17, "code", INK, "right")
        if self.review:
            self._review(s)
            return
        self._roster(s)
        self._dossier(s)
        s.hint("↑ / ↓   Select strategist")

    def _roster(self, s):
        self._person(s, 0, 164, 94, self.incumbent.name, "ASSIGNED TO BOTH CARS")
        s.t("WINTER SHORTLIST", 51, 289, 24, "title")
        s.t("RECRUITMENT FEE", 551, 289, 15, "code", DIM, "right", spacing=1)
        for row, offer in enumerate(self.recruits, 1):
            self._person(s, row, 311 + 72 * (row - 1), 64,
                         offer.strategist.name, offer.specialty.upper(), offer.fee)

    def _person(self, s, row, y, height, name, note, fee=None):
        active = row == self.row
        ink = WHITE if active else INK
        accent = MINT if active else TEAL
        s.box(51, y, 522, height, TEAL if active else WHITE)
        s.box(51, y, 6, height, GOLD if active else LINE)
        if row == 0:
            s.t(note, 74, y + 24, 15, "code", accent, spacing=1)
            s.t(name.upper(), 73, y + 59, 33, "title", ink, width=472)
        else:
            s.t(name.upper(), 73, y + 22, 24, "title", ink, width=362)
            s.t(note, 74, y + 47, 15, "code", accent, width=362)
            s.t(f"£{fee}k", 550, y + 25, 20, "code", ink, "right")
        s.add(f"strategists:row-{row}", 51, y, 522, height, "")

    def _dossier(self, s):
        offer = self.offer
        person = offer.strategist if offer else self.incumbent
        s.box(591, 164, 630, 488, DARK)
        s.box(591, 164, 630, 4, GOLD)
        s.t(offer.specialty.upper() if offer else "LEAD STRATEGIST", 615, 192, 15, "code", BRASS, spacing=1)
        s.t(person.name.upper(), 615, 233, 38, "title", WHITE, width=580)
        s.line(265, 615, 1197, STEEL)
        for row, (rating, effect) in enumerate(zip(RATINGS, EFFECTS)):
            y = 291 + 41 * row
            value = getattr(person, rating)
            s.t(rating.title(), 615, y, 18, "strong", WHITE)
            s.box(752, y - 4, 111, 8, STEEL)
            s.box(752, y - 4, round(111 * value / 100), 8, MINT)
            s.t(value, 907, y, 18, "code", WHITE, "right")
            s.t(effect, 932, y, 17, "strong", MINT, width=265)
        s.line(562, 615, 1197, STEEL)
        issue = self.c.strategist_issue(offer)
        if issue:
            s.t(issue, 615, 602, 19, "strong", BRASS, width=582)
        elif offer:
            s.t(f"Recruitment fee   £{offer.fee}k", 615, 593, 19, "strong", WHITE)
            s.t(f"Replaces {self.incumbent.name} on the pit wall.", 615, 624, 17, "strong", MINT, width=582)
            s.act("strategists:review", "REVIEW HIRE")
        else:
            s.t("Experience grows after each completed round.", 615, 601, 18, "strong", WHITE)

    def _review(self, s):
        offer = self.offer
        s.box(51, 164, 1170, 488, DARK)
        s.box(51, 164, 1170, 4, GOLD)
        s.t("REVIEW HIRE", 76, 216, 36, "title", WHITE)
        s.t(offer.strategist.name, 76, 264, 25, "strong", MINT)
        s.line(301, 76, 1196, STEEL)
        rows = (
            ("Assignment", "Lead strategist for both cars"),
            ("Replaces", self.incumbent.name),
            ("Recruitment fee", f"£{offer.fee}k"),
            ("Available after signing", f"£{self.c.available - offer.fee}k"),
        )
        for row, (label, value) in enumerate(rows):
            y = 333 + row * 62
            s.t(label, 76, y, 21, "strong", WHITE)
            s.t(value, 1196, y, 21, "code", MINT, "right")
            s.line(y + 31, 76, 1196, STEEL)
        if issue := self.c.strategist_issue(offer):
            s.t(issue, 76, 620, 19, "strong", BRASS, width=1120)
        else:
            s.act("strategists:confirm", "CONFIRM HIRE")
