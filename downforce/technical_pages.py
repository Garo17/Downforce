"""Technical Office appointments, recruitment comparisons and hire review."""

import pygame as pg

from .draw import DARK, DIM, GOLD, INK, LINE, TEAL, WHITE
from .staff_pages import BRASS, MINT, STEEL
from .technical import SKILLS, TITLES

ROLES = ("director", "designer")
EFFECTS = {
    "director": (
        "Fast-track premium",
        "Fast and twin-step costs",
        "Twin-step cost and wings",
        "Cohesion recovery",
        "Fast-track premium",
    ),
    "designer": (
        "Engine twin-step cost",
        "Chassis twin-step cost",
        "Reliability twin-step cost",
        "Wing quality",
        "Twin-step cost and wings",
    ),
}


def _money(amount):
    return f"{'-' if amount < 0 else ''}£{abs(amount)}k"


class TechnicalDesk:
    def __init__(self, career):
        self.c = career
        self.review = False
        self._select_role(ROLES[0])

    def _select_role(self, role):
        self.role = role
        self.recruits = self.c.technical_market(role)
        self.row = 0

    @property
    def offer(self):
        return self.recruits[self.row - 1] if self.row else None

    @property
    def incumbent(self):
        return getattr(self.c.technical, self.role)

    def back(self):
        return ("technical:cancel", "ESC  CANCEL") if self.review else ("office", "ESC  OFFICE")

    def key(self, key):
        if key == pg.K_ESCAPE:
            return self.back()[0]
        if key == pg.K_RETURN and self.offer and not self.c.technical_issue(self.role, self.offer):
            return "technical:confirm" if self.review else "technical:review"
        if self.review:
            return None
        if key == pg.K_d:
            return "works"
        if key in (pg.K_1, pg.K_LEFT):
            return "technical:role-director"
        if key in (pg.K_2, pg.K_RIGHT):
            return "technical:role-designer"
        if key in (pg.K_UP, pg.K_DOWN):
            step = 1 if key == pg.K_DOWN else -1
            return f"technical:row-{(self.row + step) % (len(self.recruits) + 1)}"
        return None

    def action(self, book, cmd):
        if self.review:
            if cmd == "cancel":
                self.review = False
            elif cmd == "confirm" and not self.c.technical_issue(self.role, self.offer):
                name = self.offer.person.name
                self.c.hire_technical(self.role, name)
                self.review = False
                self._select_role(self.role)
                book._commit("technical", f"{name} joined as {TITLES[self.role].lower()}.")
        elif cmd.startswith("role-"):
            self._select_role(cmd.removeprefix("role-"))
        elif cmd.startswith("row-"):
            self.row = int(cmd.removeprefix("row-"))
        elif cmd == "review" and self.offer and not self.c.technical_issue(self.role, self.offer):
            self.review = True

    def render(self, s):
        c = self.c
        s.t("TECHNICAL OFFICE", 51, 120, 42, "title")
        s.t("Technical leadership for both cars", 53, 151, 18, "strong", DIM)
        s.t("WORKS COHESION", 692, 111, 15, "code", DIM, spacing=1)
        s.box(692, 137, 151, 7, LINE)
        s.box(692, 137, round(151 * c.technical.cohesion / 100), 7, TEAL)
        s.t(f"{c.technical.cohesion}%", 897, 140, 19, "code", TEAL, "right")
        phase = "FOUNDING MARKET" if c.winter and not c.history else "WINTER MARKET"
        if not c.winter:
            phase = "SEASON ROSTER"
        s.t(f"{c.year}   /   {phase}", 1221, 111, 16, "code", TEAL, "right", spacing=1)
        s.t(f"{_money(c.available)} AVAILABLE", 1221, 140, 19, "code", INK, "right")
        for i, role in enumerate(ROLES):
            self._assigned(s, i, role)
        if self.review:
            self._review(s)
            return
        self._market(s)
        self._dossier(s)
        s.hint("1 / 2   Role     ↑ / ↓   Profile", width=400)
        s.add("works", 642, 687, 186, 43, "DEVELOPMENT   D")

    def _assigned(self, s, i, role):
        x = 51 + i * 594
        person = getattr(self.c.technical, role)
        active = self.role == role
        ink = WHITE if active else INK
        accent = MINT if active else TEAL
        s.box(x, 174, 576, 105, TEAL if active else WHITE)
        s.box(x, 174, 6, 105, GOLD if active else LINE)
        s.t(TITLES[role].upper(), x + 22, 195, 15, "code", accent, spacing=1)
        s.t(person.name.upper(), x + 21, 228, 32, "title", ink, width=532)
        top = sorted(zip(SKILLS[role], person.ratings), key=lambda skill: skill[1], reverse=True)[:2]
        s.t("   /   ".join(f"{skill} {value}" for skill, value in top), x + 22, 260, 16, "code", ink)
        if not self.review:
            s.box(x + 527, 183, 26, 23, accent, 1)
            s.t(i + 1, x + 540, 195, 15, "code", accent, "center")
            s.add(f"technical:role-{role}", x, 174, 576, 105, "")

    def _market(self, s):
        closed = self.c.technical_issue(self.role)
        s.t("SHORTLIST", 51, 309, 24, "title")
        s.t("SIGNING FEE", 470, 311, 15, "code", DIM, "right", spacing=1)
        for i, offer in enumerate(self.recruits, 1):
            y = 331 + 64 * (i - 1)
            active = i == self.row
            ink = WHITE if active else INK
            accent = MINT if active else TEAL
            person = offer.person
            value, skill = max(zip(person.ratings, SKILLS[self.role]), key=lambda rating: rating[0])
            s.box(51, y, 440, 56, TEAL if active else WHITE)
            s.box(51, y, 6, 56, GOLD if active else LINE)
            s.t(person.name.upper(), 73, y + 18, 22, "title", ink, width=307)
            s.t(f"{skill} {value}", 74, y + 41, 15, "code", accent)
            s.t(_money(offer.fee), 470, y + 27, 18, "code", ink, "right")
            s.add(f"technical:row-{i}", 51, y, 440, 56, "")
        s.line(599, 51, 491)
        s.t("RECRUITMENT CLOSED" if closed else "RECRUITMENT OPEN", 51, 620, 15, "code", TEAL, spacing=1)
        s.t("Hiring at founding and in winter", 51, 644, 17, "strong", DIM)

    def _dossier(self, s):
        offer = self.offer
        incumbent = self.incumbent
        person = offer.person if offer else incumbent
        s.box(509, 294, 712, 358, DARK)
        s.box(509, 294, 712, 4, GOLD)
        s.t("CANDIDATE" if offer else "APPOINTED LEAD", 531, 317, 15, "code", BRASS, spacing=1)
        s.t(person.name.upper(), 530, 350, 34, "title", WHITE, width=484)
        s.t(f"PROJECTS LED   {person.projects}", 1198, 350, 15, "code", MINT, "right", width=164)
        s.line(372, 531, 1198, STEEL)
        self._ratings(s, incumbent, person, bool(offer))
        s.line(573, 531, 1198, STEEL)
        if issue := self.c.technical_issue(self.role, offer):
            s.t(issue, 531, 609, 18, "strong", BRASS, width=667)
        elif offer:
            s.t(
                f"Replaces {incumbent.name} as {TITLES[self.role].lower()}.",
                531,
                598,
                18,
                "strong",
                WHITE,
                width=667,
            )
            s.t(
                f"{_money(self.c.available - offer.fee)} available after signing",
                531,
                627,
                17,
                "code",
                MINT,
            )
            s.act("technical:review", "REVIEW HIRE")
        else:
            s.t(
                "Cohesion and experience improve project quotes and wing quality.",
                531,
                609,
                18,
                "strong",
                WHITE,
            )

    def _ratings(self, s, incumbent, person, comparing):
        s.t("SKILL", 531, 394, 15, "code", MINT)
        s.t("WORKS EFFECT", 669, 394, 15, "code", MINT)
        s.t(
            "ASSIGNED" if comparing else "RATING / 100",
            967 if comparing else 1198,
            394,
            15,
            "code",
            MINT,
            "right",
        )
        if comparing:
            s.t("CANDIDATE", 1107, 394, 15, "code", MINT, "right")
            s.t("CHANGE", 1198, 394, 15, "code", MINT, "right")
        labels = (*SKILLS[self.role], "Experience")
        current = (*incumbent.ratings, incumbent.experience)
        selected = (*person.ratings, person.experience)
        for i, (label, effect, old, new) in enumerate(
            zip(labels, EFFECTS[self.role], current, selected)
        ):
            y = 424 + i * 32
            s.t(label, 531, y, 18, "strong", WHITE)
            s.t(effect, 669, y, 16, "strong", MINT, width=178 if comparing else 219)
            if comparing:
                self._rating(s, y, 967, 68, old, WHITE)
                self._rating(s, y, 1107, 68, new, MINT)
                diff = new - old
                s.t(
                    f"{diff:+d}" if diff else "—",
                    1198,
                    y,
                    17,
                    "code",
                    BRASS if diff < 0 else MINT,
                    "right",
                )
            else:
                self._rating(s, y, 1198, 265, new, MINT)

    @staticmethod
    def _rating(s, y, end, width, value, col):
        x = end - width - 39
        s.box(x, y - 3, width, 6, STEEL)
        s.box(x, y - 3, round(width * value / 100), 6, col)
        s.t(value, end, y, 17, "code", WHITE, "right")

    def _review(self, s):
        offer = self.offer
        office = self.c.technical
        new_cohesion = office.hire(offer.person).cohesion
        s.box(51, 294, 1170, 358, DARK)
        s.box(51, 294, 1170, 4, GOLD)
        s.t("REVIEW HIRE", 76, 332, 34, "title", WHITE)
        s.t(f"{offer.person.name}   /   {TITLES[self.role]}", 76, 374, 23, "strong", MINT)
        s.line(399, 76, 1196, STEEL)
        rows = (
            ("Assignment", "Works leadership for both cars"),
            ("Replaces", self.incumbent.name),
            ("One-time signing fee", _money(offer.fee)),
            ("Available after signing", _money(self.c.available - offer.fee)),
            ("Works cohesion after handover", f"{office.cohesion}% → {new_cohesion}%"),
        )
        for i, (label, value) in enumerate(rows):
            y = 422 + i * 40
            s.t(label, 76, y, 19, "strong", WHITE)
            s.t(value, 1196, y, 19, "code", MINT, "right")
            s.line(y + 20, 76, 1196, STEEL)
        issue = self.c.technical_issue(self.role, offer)
        s.t(issue or "Completed projects rebuild cohesion.", 76, 627, 18, "strong", BRASS)
        if not issue:
            s.act("technical:confirm", "CONFIRM HIRE")
