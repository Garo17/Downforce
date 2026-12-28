"""Freight, competition numbers and the principal's junior programme."""

from dataclasses import replace

import pygame as pg

from . import rubber
from .entries import KIND
from .founding import TERMS, map_plate
from .records import require
from .ruleset import AMBITIONS

TABS = ("Home & freight", "Race entries", "Junior team", "Junior results", "Tyre suppliers")


def render(b, s, page):
    c = b.career
    w = c.world
    cfg = w.config
    if page == "Tyre suppliers":
        return rubber.render(b, s, page)
    if page == "Home & freight":
        country = cfg.countries[w.base]
        n = min(11, len(c.season.records))
        stem = c.season.calendar[n]
        host = cfg.venues[stem]
        s.title(country.capital, f"{country.name.upper()}   /   {country.bloc.upper()} BLOC")
        map_plate(s, cfg, w.base, host, (317, 242, 537, 305))
        s.metric(f"R{n+1:02}   {stem.replace('_',' ')}", f"{cfg.distance(w.base, host):,} km", 870, 242, 351)
        s.row("Host club", cfg.countries[host].name, 870, 358, 350, accent=True)
        s.row("Manufacturing", f"{country.industry} / 5", 870, 398, 350)
        s.row("Racing tradition", f"{country.tradition} / 5", 870, 438, 350)
        s.row("Founder", TERMS[c.origin][0], 870, 478, 350)
        s.row("Save policy", "Ironman" if w.ironman else "Open slots", 870, 518, 350)
        s.write(AMBITIONS[w.ambition], 317, 588, 27, "title", width=892)
        s.write(TERMS[c.origin][1], 317, 627, 19, "body", s.theme.accent, width=892)
    elif page == "Race entries":
        entries(b, s)
    elif page == "Junior team":
        juniors(b, s)
    else:
        results(b, s, w.academy, "Junior Cup")


def editable(c):
    return not (c.winter or c.season.checkpoint or c.season.complete)


def can_nominate(c):
    cp = c.season.checkpoint or {}
    return (not c.winter and not c.season.complete and c.world.invitation.kind == "Guest"
            and not ("race" in cp or "grid" in cp or cp.get("timed", {}).get("qualifying")))


def entries(b, s):
    c = b.career
    season = c.season
    reg = season.register
    request = c.world.invitation
    sheet = reg.filed
    n = min(11, len(season.records))
    s.title("Grid licences", f"R{n+1:02}   /   {season.calendar[n].upper().replace('_', ' ')}")
    if c.winter:
        s.write("Register your two drivers to open the entry book.", 317, 289, 25, "strong")
        s.write("Number 12 can be leased for one race to a third car or an independent entrant.", 317, 343, 18, "body")
        s.button("return-market", 317, 396, 271, 49, "DRIVER MARKET", pg.K_RETURN)
        return
    locked = not editable(c)
    for i, kind in enumerate(KIND):
        s.button("lic-"+str(i), 317+i*182, 241, 173, 39, kind.upper(),
                 locked=locked, selected=kind == sheet.kind)
    s.write("NO.     DRIVER", 317, 309, 15, "code", s.theme.accent, spacing=1)
    s.write("ENTRANT", 671, 309, 15, "code", s.theme.accent, spacing=1)
    s.write("CONSTRUCTORS", 1002, 309, 15, "code", s.theme.accent, spacing=1)
    for i, (person, owner, counts) in enumerate(zip(sheet.people, sheet.owners, sheet.nominated, strict=True)):
        y = 345+i*38
        s.box(317, y-12, 6, 24, reg.colours[owner])
        s.write(f"{7+i:02}", 336, y)
        s.write(reg.names[person], 393, y, 18, "strong", width=257)
        s.write(reg.teams[owner], 671, y, width=309)
        if request.kind == "Guest" and owner == 0 and can_nominate(c):
            s.button(f"omit-{i}", 1002, y-15, 218, 31, "NOMINATED" if counts else "DRIVER ONLY",
                     selected=counts)
        else:
            s.write("NOMINATED" if counts else "DRIVER ONLY", 1002, y,
                    colour=s.theme.accent if counts else s.theme.alert)
        s.line(317, y+18, 990, y+18)
    if locked:
        status = ("Select the car to omit from constructor scoring." if can_nominate(c)
                  else "Entry closed. The scoring cars cannot be changed.")
        s.write(status, 317, 604, 18, "strong")
    elif sheet.kind == "Regular":
        s.write("Lease number 12 to invite a guest or approve a one-off entrant.", 317, 604, 18, "body")
    else:
        s.write("NO. 12", 317, 597, 16, "code", s.theme.accent)
        s.switch("guest", reg.names[sheet.people[5]], 397, 577, 404, keys=True)
        if sheet.kind == "Guest":
            s.write("Click a nomination to omit that car.", 822, 597, 17, "body", width=397)
        if sheet.kind == "Customer":
            s.write("Customer chassis and power unit.", 822, 597, 17, "body", width=397)
    s.write("Nominations close when qualifying starts. Every driver keeps their own points.",
            317, 642, 16, "code", s.theme.accent, width=904)


def juniors(b, s):
    c = b.career
    cup = c.world.academy
    cfg = c.world.config
    i = b.knobs.get("club", max(0, cup.patron)) % 3
    club = cup.clubs[i]
    s.title("Junior programme", f"{cup.year}   /   {cup.slot} OF 3 HEATS")
    s.switch("club", club.name, 317, 240, 414, keys=True)
    s.write(cfg.countries[club.country].name.upper(), 1220, 260, 18, "code", s.theme.accent, "right")
    s.metric("Team balance", f"£{club.cash}k", 317, 300, 284)
    s.metric("Principal", club.manager, 620, 300, 284)
    s.metric("Engineer", club.engineer, 923, 300, 298)
    for j, uid in enumerate(club.members):
        p = cup.people[uid]
        y = 420+j*43
        s.write(p.name, 317, y, 19, "strong", width=228)
        s.write(cfg.countries[p.country].name, 560, y, width=140)
        s.write(f"{cup.year - p.born} yr    {p.starts} starts    {p.wins} wins    {club.contract[j]} yr deal",
                713, y, width=503)
        s.line(317, y+19, 1221, y+19)
    cost = academy_fee(c, club)
    s.write("Heats before rounds 2, 6 and 10. Champions can graduate into the GP1 market.",
            317, 518, 17, "body", width=905)
    s.write(f"A partnership funds the workshop and its two young drivers. £{cost}k to establish, £9k per year.",
            317, 552, 17, "body", width=905)
    s.button("sponsor-junior", 317, 591, 373, 47, "END PARTNERSHIP" if cup.patron == i else
             f"SPONSOR CLUB    £{cost}k", pg.K_RETURN, primary=cup.patron != i,
             locked=cup.patron not in (-1, i) or bool(c.season.checkpoint) or cup.year > c.year)
    s.write("No active programme" if cup.patron < 0 else f"Partner    {cup.clubs[cup.patron].name}",
            1220, 615, 17, "code", s.theme.accent, "right", 493)


def academy_fee(c, club):
    cfg = c.world.config
    return 20 - cfg.countries[club.country].tradition - 3 * cfg.neighbours(c.world.base, club.country)


def _opening_books(s, cfg, cup, k):
    grid = cup.grids[k // cup.rounds]
    s.write("OPENING ACCOUNTS     /     PERSONNEL AND DRIVER CONTRACTS", 317, 310, 15, "code",
            s.theme.accent, width=900, spacing=1)
    for i, club in enumerate(grid):
        x = 317 + 306*i
        s.line(x, 331, x+287, 331, s.theme.ink, 2)
        s.write(club.name, x, 359, 25, "title", width=276)
        s.write(f"{club.partner}   /   {cfg.countries[club.country].name}", x, 389, 16, "code",
                s.theme.accent, width=276)
        for j, (key, value) in enumerate((("Balance", f"£{club.cash}k"), ("Principal", club.manager),
                                           ("Engineer", club.engineer))):
            y = 433+33*j
            s.write(key, x, y, 16, "body", s.theme.dim)
            s.write(value, x+282, y, 17, "strong", align="right", width=189)
        s.line(x, 523, x+287, 523)
        for j, uid in enumerate(club.members):
            y = 551 + 36*j
            s.write(cup.people[uid].name, x, y, 18, "strong", width=206)
            s.write(f"{club.contract[j]} yr", x+282, y, 17, "code", s.theme.accent, "right")
    s.write("Terms and cash at the first heat of the season. Balances are before race income.", 317, 633,
            16, "body", width=904)


def results(b, s, cup, title):
    ref = "academy-race" if cup.junior else "historic-race"
    if not cup.races:
        s.title(title, "ENTRY OPEN")
        s.write("The first junior heat precedes round 2.", 317, 267, 20, "strong")
        s.write("Each junior runs a full car on the Grand Prix circuit.", 317, 315, 18, "body")
        return
    k = b.knobs.get(ref, -1) % len(cup.races)
    e = cup.races[k]
    s.title(title, f"{k+1} OF {len(cup.races)} HEATS")
    s.switch(ref, f"{e.year}    /    {e.track.replace('_',' ')}", 317, 241, 518, keys=True)
    papers = b.knobs.get("cup-entries", False)
    s.button("cup-entries", 944, 241, 276, 40, "E   CLASSIFICATION" if papers else "E   ENTRY PAPERS", pg.K_e)
    if papers:
        return _opening_books(s, b.career.world.config, cup, k)
    for x, label in ((317, "POS"), (385, "DRIVER"), (668, "TEAM"), (940, "TIME"), (1140, "POINTS")):
        s.write(label, x, 310, 15, "code", s.theme.dim, spacing=1)
    for p, i in enumerate(e.order):
        y = 348+40*p
        s.write(f"{p+1:02}", 317, y, 20, "title")
        s.write(e.names[i], 385, y, 19, "strong", width=255)
        s.write(e.teams[i//2], 668, y, width=245)
        s.write(f"{e.times[i]:.3f} s" if e.times[i] else "Retired", 940, y)
        s.write(e.scores[i], 1181, y, align="center")
        s.line(317, y+19, 1220, y+19)
    if e.titles:
        s.write("CHAMPIONS     " + "    /    ".join(e.titles), 317, 618, 20, "strong", s.theme.accent, width=903)
    else:
        s.write(f"{e.contacts} contacts recorded by the stewards.   /   {e.clocks:,} physics steps",
                317, 618, 18, "body")


def action(b, cmd, page):
    c = b.career
    w = c.world
    if page == "Tyre suppliers":
        return rubber.action(b, cmd, page)
    if cmd == "return-market":
        b.show("market")
    elif cmd == "cup-entries":
        b.knobs[cmd] = not b.knobs.get(cmd, False)
    elif cmd[:-1] in ("academy-race", "historic-race", "club"):
        key = cmd[:-1]
        default = max(0, w.academy.patron) if key == "club" else -1
        b.knobs[key] = b.knobs.get(key, default) + (1 if cmd.endswith("+") else -1)
    elif cmd == "sponsor-junior":
        cup = w.academy
        i = b.knobs.get("club", max(0, cup.patron)) % 3
        club = cup.clubs[i]
        require(not c.season.checkpoint and cup.year == c.year)
        if i == cup.patron:
            cup.patron = -1
            c.journal.append(f"Junior contract released   {club.name}")
        else:
            require(cup.patron < 0, "End the existing partnership first.")
            cost = academy_fee(c, club)
            require(c.available >= cost, "Insufficient uncommitted funds.")
            cup.patron = i
            c.funds -= cost
            club.cash += cost
            cup.proteges.extend(cup.people[uid].name for uid in club.members if cup.people[uid].name not in cup.proteges)
            c.journal.append(f"Junior team   {club.name}   -£{cost}k")
        return c.journal[-1]
    elif cmd.startswith("omit-"):
        require(can_nominate(c), "Nominations closed at qualifying.")
        seat = int(cmd[5:])
        require(seat in (0, 1, 5))
        reg = c.season.register
        sheet = replace(reg.filed, nominated=[i != seat for i in range(6)])
        reg.check(sheet)
        w.invitation.omitted = seat
        reg.filed = sheet
        return f"Car {7+seat:02} scores for the driver only."
    elif cmd.startswith(("lic-", "guest")):
        require(editable(c), "The entry book is closed.")
        plan = replace(w.invitation)
        cfg = w.config
        host = cfg.venues[c.season.calendar[len(c.season.records)]]
        if cmd.startswith("lic-"):
            plan.kind = KIND[int(cmd[4:])]
            plan.privateer = "Palmer Sport" if plan.kind == "Customer" else ""
            plan.omitted = 5
        if plan.kind == "Regular":
            plan.driver = -1
        else:
            people = [p.id for p in plan.candidates(c)]
            if plan.kind == "Local":
                people = [i for i in people if c.world.nation(c, i) == host]
            require(people, "The host club has no eligible local driver." if plan.kind == "Local"
                    else "No driver is available.")
            if plan.driver not in people:
                plan.driver = people[0]
            if cmd.startswith("guest"):
                delta = 1 if cmd.endswith("+") else -1
                plan.driver = people[(people.index(plan.driver)+delta) % len(people)]
        w.invitation = plan
        return "Provisional entry filed. Amend it before the weekend."
