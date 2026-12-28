"""Driver dossiers and the principal's negotiating desk."""

from dataclasses import dataclass, replace

import pygame as pg

from . import profiles
from .contracts import (
    EQUIPMENT,
    INTERESTS,
    STARTS,
    STATUS,
    TARGETS,
    TESTING,
    Clauses,
    agent,
)
from .records import require

TABS = (*profiles.TABS, "Contract offer", "Duty roster", "Rival bids", "Disputes")
CHOICES = {
    "salary": range(12, 85), "bonus": range(4), "years": range(1, 4),
    "starts": STARTS, "status": range(4), "tests": TESTING, "first": (False, True), "target": range(4),
}


@dataclass
class Draft:
    year: int
    seat: int
    uid: int
    salary: int
    bonus: int
    years: int
    terms: Clauses

    def values(self):
        return self.seat, self.uid, self.salary, self.bonus, self.years

    def change(self, key, delta):
        options = CHOICES[key]
        editing = self if key in ("salary", "bonus", "years") else self.terms
        now = options.index(getattr(editing, key))
        where = max(0, min(len(options)-1, now+delta)) if key == "salary" else (now+delta) % len(options)
        if editing is self:
            setattr(self, key, options[where])
        else:
            self.terms = replace(self.terms, **{key: options[where]})


def select(b, seat, driver):
    c = b.career
    old = c.market.seats[seat]
    pay = (old.salary, old.bonus, old.years) if old and old.driver == driver.id else (driver.ask, 0, 1)
    terms = c.world.contracts.terms_for(seat, driver.id)
    b.knobs["agent"] = Draft(c.year, seat, driver.id, *pay, terms)
    return b.knobs["agent"]


def _draft(b):
    c = b.career
    offer = b.knobs.get("agent")
    if not offer or offer.year != c.year or c.market.drivers[offer.uid].retired:
        seat = next((i for i in range(2) if not c.market.seats[i]), b.seat)
        d = c.market.seats[seat]
        p = c.market.drivers[d.driver] if d and not c.market.drivers[d.driver].retired else c.market.active[0]
        offer = select(b, seat, p)
    return offer


def _terms(b, s):
    c = b.career
    if not c.winter:
        s.title("Contract offer", "REGISTRATION CLOSED")
        s.write("Negotiations reopen in winter.", 317, 300, 25, "strong")
        s.write("Check the crew and their guarantees on Duty roster.", 317, 351, 18, "body")
        s.button("tab-4", 317, 403, 280, 44, "DUTY ROSTER", pg.K_RETURN, primary=True)
        return
    offer = _draft(b)
    t = offer.terms
    person = c.market.drivers[offer.uid]
    employer = c.market.seat(offer.uid)
    employer = c.teams[employer//2] if employer is not None else "Free agent"
    name, priority = agent(c, person)
    s.title("Contract offer", f"{name}   /   {INTERESTS[priority]}")
    s.switch("deal-seat", f"Car 0{7+offer.seat}", 317, 237, 232)
    s.switch("deal-driver", f"{person.name}   /   {employer}", 571, 237, 650, keys=True)
    for row, (key, title, value) in enumerate((
            ("salary", "Annual pay", f"£{offer.salary}k"),
            ("bonus", "Win bonus", f"£{offer.bonus}k"),
            ("years", "Duration", f"{offer.years} yr"),
            ("starts", "Race guarantee", f"{t.starts} starts"),
            ("status", "Status", STATUS[t.status]),
            ("tests", "Test time", f"{t.tests} laps"),
            ("first", "Equipment", EQUIPMENT[t.first]),
            ("target", "Performance", TARGETS[t.target]),
    )):
        x, y = 317+455*(row//4), 300+(row%4)*51
        s.write(title, x, y+20, 17, "strong", width=139)
        s.switch("deal-"+key, value, x+141, y, 293 if x == 317 else 308)
    q = c.driver_quote(*offer.values(), clauses=t)
    available = c.balance_after(offer.seat, q)
    block = c.future_issue(offer.seat, q, offer.years) if q.accepted else q.message
    if not block and available < 0:
        block = "Insufficient funds after allowing for the other seat."
    s.line(317, 506, 1221, 506, s.theme.ink)
    s.write(f"Buyout   £{q.buyout}k        Release   £{q.severance}k        Budget left   £{available}k",
            317, 536, 18, "code", s.theme.accent, width=900)
    s.write(block or q.message, 317, 578, 18, "strong", s.theme.alert if block else s.theme.accent, width=901)
    s.button("deal-file", 317, 611, 224, 42, "DRIVER FILE")
    s.button("deal-match", 554, 611, 301, 42, f"AGENT ASK   £{q.counter}k",
             locked=q.counter > 84 or q.counter == offer.salary)
    s.button("deal-sign", 870, 611, 351, 42, "SIGN CONTRACT", pg.K_RETURN, primary=True, locked=bool(block))


def _agreement(b):
    reg = b.career.world.contracts
    seat = b.knobs.get("deal-car", 0)
    return reg.active(seat), seat


def _duty(b, s):
    c = b.career
    w = c.world
    agency = w.contracts
    a, seat = _agreement(b)
    s.title("Duty roster", f"{c.year}   /   WORKS DRIVERS")
    for i in range(2):
        d = agency.active(i)
        s.button(f"deal-car-{i}", 317+i*456, 244, 447, 42, f"0{7+i}   /   {d.name if d else 'Vacant'}",
                 selected=i == seat)
    if not a:
        s.write("Sign a driver to open this schedule.", 317, 345, 22, "strong")
        s.button("deal-offer", 317, 390, 294, 42, "NEGOTIATE", pg.K_RETURN, primary=True)
        return
    t = a.terms
    s.metric("Starts made / guaranteed", f"{a.starts}  /  {t.starts}", 317, 306, 286)
    s.metric("Test laps / guaranteed", f"{agency.test_laps(c, a)}  /  {t.tests}", 620, 306, 286)
    s.metric("Medical absences", a.excused, 923, 306, 298)
    s.row("Team status", STATUS[t.status], 317, 425, 428)
    s.row("Equipment", EQUIPMENT[t.first], 317, 464, 428)
    s.row("Performance", TARGETS[t.target], 317, 503, 428)
    s.row("Retainer", f"£{a.salary}k / {a.years} yr left", 778, 425, 443)
    s.row("Per victory", f"£{a.bonus}k", 778, 464, 443)
    s.row("Agent", a.agent, 778, 503, 443)
    if c.winter:
        s.write("Test laps count in practice and matched engineering trials.", 317, 562, 18, "body")
        s.button("deal-offer", 317, 602, 334, 44, "RENEGOTIATE", pg.K_RETURN, primary=True)
        s.button("deal-market", 670, 602, 298, 44, "DRIVER MARKET")
        return
    if c.season.complete or c.season.checkpoint:
        s.write("The grid is locked. Any outstanding claims are listed under Disputes.", 317, 577, 18, "body")
        return
    uid = agency.substitutes[seat]
    entry = c.season.register
    number = entry.filed.people[seat]
    s.write("NEXT RACE", 317, 570, 16, "code", s.theme.accent)
    s.switch("deal-rotate", entry.names[number], 463, 550, 464, keys=True)
    s.button("deal-regular", 945, 550, 276, 40, "RESTORE CONTRACT", locked=uid < 0)
    s.write("Reserves cost £3k a race. Medical absences are excused from start guarantees.", 317, 631,
            16, "code", s.theme.accent, width=903)


def _item(b, tag):
    agency = b.career.world.contracts
    rows = agency.claims if tag == "claim" else agency.bids
    return rows[-1-b.knobs.get("deal-"+tag, 0) % len(rows)] if rows else None


def _bids(b, s):
    c = b.career
    book = c.world.contracts
    s.title("Rival offers", f"{sum(x.state == 'Open' for x in book.bids)} AWAITING REPLY")
    bid = _item(b, "bid")
    if not bid:
        s.write("No offers on file.", 317, 304, 25, "strong")
        s.write("Rivals may try to buy out a driver with time left on a multi-year contract.", 317, 357,
                18, "body", width=897)
        return
    d = c.market.drivers[bid.driver]
    teams = c.history[bid.year-1967].season.register.teams if bid.year < c.year else c.teams
    s.switch("deal-bid", f"{bid.year}   /   {d.name}   /   {bid.state}", 317, 245, 904, keys=True)
    s.write(f"{teams[bid.destination//2]}   /   Car {bid.destination+7:02}", 317, 331, 26, "title", width=880)
    for i, (key, value) in enumerate((("Transfer payment", f"£{bid.fee}k"), ("Annual pay", f"£{bid.salary}k"),
                                      ("New term", f"{bid.years} years" if bid.years != 1 else "1 year"))):
        s.metric(key, value, 317+305*i, 376, 294)
    s.write("Accepting releases your driver immediately. The buyer pays its own outgoing driver.",
            317, 510, 18, "body", width=892)
    s.write("You may ask once for £6k more. The other team can withdraw its offer.", 317, 551,
            18, "body", width=892)
    for i, (cmd, text) in enumerate((("reject", "REFUSE"), ("counter", "ASK FOR £6k MORE"), ("accept", "SELL CONTRACT"))):
        s.button("deal-"+cmd, 317+305*i, 603, 294, 43, text, locked=bid.state != "Open" or i == 1 and bid.countered,
                 primary=i == 2)


def _disputes(b, s):
    book = b.career.world.contracts
    s.title("Contract disputes", f"{sum(x.state == 'Pending' for x in book.claims)} PENDING")
    q = _item(b, "claim")
    if not q:
        s.write("No claims have been filed.", 317, 303, 24, "strong")
        s.write("A driver can seek compensation for a broken guarantee.", 317, 361, 18, "body")
        s.write("Check the signed terms on Duty roster before allocating a new prototype.", 317, 410, 18, "body")
        return
    a = book.agreements[q.agreement]
    s.switch("deal-claim", f"{a.year} R{q.round:02}   /   {a.name}   /   {q.reason}", 317, 243, 904, keys=True)
    s.row("Claimed by", a.agent, 317, 332, 442)
    s.row("Compensation", f"£{q.amount}k", 780, 332, 441)
    s.row("Status", q.state, 317, 385, 442)
    s.row("Paid", f"£{q.paid}k", 780, 385, 441)
    s.write(a.terms.summary(), 317, 441, 17, "code", s.theme.accent, width=897)
    s.write("Settlement repairs trust. Mediation costs £3k and may halve the award.", 317, 508, 19, "body")
    s.write("The accounts office pays unresolved claims in full when the season closes.", 317, 548, 19, "body")
    lock = bool(b.career.season.checkpoint) or q.state != "Pending"
    s.button("deal-mediate", 317, 604, 438, 44, "SEEK MEDIATION   £3k", locked=lock)
    s.button("deal-pay", 775, 604, 446, 44, f"SETTLE    £{q.amount}k", primary=True, locked=lock)


def render(b, s, page):
    if page in profiles.TABS:
        return profiles.render(b, s, page)
    (_terms, _duty, _bids, _disputes)[TABS.index(page)-len(profiles.TABS)](b, s)


def action(b, cmd, page):
    if page in profiles.TABS:
        return profiles.action(b, cmd, page)
    if not cmd.startswith("deal-"):
        return
    c, key = b.career, cmd[5:]
    agency = c.world.contracts
    step = 1 if key.endswith("+") else -1
    if key[:-1] in ("bid", "claim"):
        b.knobs[cmd[:-1]] = b.knobs.get(cmd[:-1], 0) + step
    elif key in ("car-0", "car-1"):
        b.knobs["deal-car"] = int(key[-1])
    elif key == "market":
        b.show("market")
    elif key == "offer":
        a, seat = _agreement(b)
        d = c.market.drivers[a.driver] if a else c.world.invitation.candidates(c)[0]
        select(b, seat, d)
        b.tab = TABS.index("Contract offer")
    elif key == "regular" or key[:-1] == "rotate":
        _, seat = _agreement(b)
        current = agency.substitutes[seat]
        values = [-1] + [d.id for d in agency.relief(c, seat)]
        uid = -1 if key == "regular" else values[(values.index(current)+step) % len(values)]
        return agency.rotate(c, seat, uid)
    elif key in ("accept", "reject", "counter"):
        b.knobs.pop("agent", None)
        return agency.answer(c, _item(b, "bid"), key)
    elif key in ("pay", "mediate"):
        return agency.resolve(c, _item(b, "claim"), key == "mediate")
    elif page == "Contract offer":
        require(c.winter)
        d = _draft(b)
        person = c.market.drivers[d.uid]
        if key == "file":
            b.knobs["profile-role"] = int(c.market.seat(d.uid) is None)
            b.knobs["profile-driver"] = profiles.key(person)
            b.tab = 0
        elif key[:-1] == "driver":
            options = c.market.active
            p = options[(options.index(person)+step) % len(options)]
            slot = c.market.seat(p.id)
            select(b, slot if slot in (0, 1) else d.seat, p)
        elif key[:-1] == "seat":
            select(b, 1-d.seat, person)
        elif key == "match":
            d.salary = min(84, c.driver_quote(*d.values(), clauses=d.terms).counter)
        elif key == "sign":
            c.sign(*d.values(), clauses=d.terms)
            b.knobs["deal-car"] = d.seat
            b.tab = TABS.index("Duty roster")
            b.knobs.pop("agent", None)
            return f"{person.name} signed for car 0{7+d.seat}. Review the guarantees before registration."
        elif key[:-1] in CHOICES:
            d.change(key[:-1], step)
