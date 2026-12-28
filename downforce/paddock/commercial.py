"""Cash book, ownership register and commercial negotiations."""

import pygame as pg

from ..car_art import draw_car
from ..draw import DARK, WHITE
from .coachworks import BUYERS
from .motors import MODES
from .sheet import BRASS, MINT
from .sponsors import BONUS, PANELS
from .treasury import FUNDS

TABS = ("Cash book", "Shareholders", "Acquisitions", "Sponsors", "Power units", "Customer cars")


def metrics(s, *pairs):
    for i, (name, value) in enumerate(pairs):
        s.metric(name, value, 317+i*305, 240, 294)


def ledgers(b, s, c, w):
    t = w.treasury
    s.title("Cash book", f"PAYROLL HELD   £{c.reserved}k")
    metrics(s, ("Bank balance", f"£{c.funds}k"), ("Capital reserve", f"£{t.reserve}k"),
            ("Debt / overdue", f"£{t.debt}k / £{t.arrears}k"))
    n = min(11, len(c.season.records))
    venue = c.season.calendar[n]
    travel, freight = t.travel(c, w.config.venues[venue])
    s.row(f"R{n+1:02}   {venue.replace('_',' ')}", f"Travel £{travel}k  /  Freight £{freight}k", 317, 358, 901)
    due = f"due in {t.years_due} yr" if t.debt else "£120k limit"
    s.row("Bank terms", f"{t.rate(c)}% p.a.   /   {due}", 317, 397, 901)
    locked = bool(c.season.checkpoint)
    for i, (cmd, title) in enumerate((("borrow", "BORROW   £40k"), ("repay", "REPAY UP TO £40k"),
                                     ("reserve", "DRAW RESERVE"))):
        s.button(cmd, 317+i*305, 432, 293, 43, title, locked=locked or
                 (cmd == "reserve" and not t.reserve) or (cmd == "repay" and not (t.debt+t.arrears)))
    for i, item in enumerate(reversed(c.journal[-4:])):
        s.write(item, 320, 509+30*i, 16, "code", s.theme.ink, width=893)
        s.line(317, 524+30*i, 1220, 524+30*i)
    s.write("£45k in overdue bills triggers bank rescue. Retained profit above £100k goes into reserves.",
            317, 641, 16, "code", s.theme.alert if t.arrears else s.theme.dim, width=902)


def equity(b, s, c, w):
    t = w.treasury
    s.title("Share register", "VOTING CONTROL   /   " + t.owner.upper())
    investor = b.knobs.get("backer", max(0, t.backer)) % len(FUNDS)
    s.switch("backer", FUNDS[investor], 317, 242, 502, keys=True)
    s.write(f"GOODWILL   {t.goodwill} / 100", 1220, 262, 17, "code", s.theme.accent, "right")
    s.box(317, 308, 901, 69, DARK)
    for i in range(20):
        s.box(333+43*i, 326, 39, 33, BRASS if i*5 < t.founder else MINT)
    s.write(f"FOUNDER   {t.founder}%", 317, 400, 17, "code")
    s.write(f"{FUNDS[t.backer].upper() if t.backer >= 0 else 'INVESTORS'}   {100-t.founder}%",
            1219, 400, 17, "code", s.theme.accent, "right")
    locked = bool(c.season.checkpoint)
    sell, price = t.equity_quote(investor, True)
    buy, cost = t.equity_quote(investor, False)
    s.button("sell", 317, 431, 293, 44, f"SELL {sell}%   +£{price}k", locked=locked or t.founder <= 10)
    s.button("purchase", 622, 431, 293, 44, f"BUY {buy}%   -£{cost}k", locked=locked or t.founder == 100)
    s.button("defend", 927, 431, 293, 44, "VOTE PACT   £12k" if not t.protection else "PROTECTED",
             locked=locked or t.protection)
    s.write("Below 75%, a creditor or investor can force a takeover if results or liquidity collapse.",
            317, 507, 18, "body", width=898)
    s.write("A voting pact lasts until winter. A minority founder loses acquisition rights.",
            317, 538, 18, "body", width=898)
    for i, item in enumerate(reversed(t.equity_log[-2:])):
        s.write(item, 317, 588+i*36, 16, "code", s.theme.accent, width=890)


def rivals(b, s, c, w):
    t = w.treasury
    s.title("Acquisitions", f"{t.bankruptcies} BANK RESCUES")
    team = b.knobs.get("firm", 0)%2
    firm = t.companies[team]
    s.switch("firm", c.teams[team+1], 317, 245, 420, keys=True)
    s.write(w.config.countries[firm.base].name.upper(), 1220, 265, 17, "code", s.theme.accent, "right")
    for j, (name, value) in enumerate((("Controlling owner", firm.owner), ("Cash", f"£{firm.capital}k"),
                                     ("Our holding", f"{firm.shares}%"), ("Recent wins", firm.successes))):
        s.row(name, value, 317, 329+j*42, 435)
    s.box(782, 306, 438, 184, DARK)
    if s.dst:
        draw_car(s.dst, (1001, 400), 73, 0, number=9+team*2, pigment=c.season.register.colours[team+1])
    s.write("A 60% holding merges the workshops. Each constructor keeps its licence and federation vote.",
            317, 516, 18, "body", width=902)
    s.write("End-of-year dividends depend on the team's cash. A hostile bid damages goodwill.",
            317, 545, 18, "body", width=902)
    for i, label in enumerate(("20% STAKE", "HOSTILE BID")):
        quote = t.bid(c, team, bool(i))
        caption = f"{label}   £{quote}k" if quote else "NO OFFER"
        s.button("buy-firm-"+str(i), 317+i*455, 588, 446, 50, caption,
                 locked=not quote or not c.winter or t.founder <= 50, primary=b.confirmation == "buy-firm-"+str(i))


def sponsorship(b):
    c = b.career
    w = c.world
    who = b.knobs.get("brand", 0) % len(w.config.sponsors)
    signed = next((x for x in w.sponsors.active if x.sponsor == who), None)
    offer = signed or w.sponsors.quote(c, who, b.knobs.get("panel", 0)%3,
        bool(b.knobs.get("exclusive")), b.knobs.get("bonus", 0)%3, bool(b.knobs.get("alternative")))
    return offer, bool(signed)


def advertising(b, s, c, w):
    group = w.sponsors
    deal, signed = sponsorship(b)
    buyer = w.config.sponsors[deal.sponsor]
    s.title("Livery rights", f"{len(group.active)} OF 3 PANELS LET")
    s.switch("brand", buyer.name, 317, 240, 441, keys=True)
    country = w.config.countries[buyer.nation].name
    sentiment = group.reputation.get(buyer.name, 0)
    s.write(f"{country}   /   {buyer.trade}   /   {sentiment:+}", 1220, 259, 17, "code",
            s.theme.accent, "right", 430)
    s.box(317, 305, 441, 186, DARK)
    if s.dst:
        draw_car(s.dst, (541, 400), 73, 0, number=7, pigment=c.season.register.colours[0],
                 sponsors=tuple(group.panels(c)))
    panels = group.panels(c)
    for i, x in enumerate((667, 550, 404)):
        top = i != 1
        y = 328 if top else 472
        s.line(x, y + (13 if top else -13), x, 374 if top else 427, BRASS if i==deal.panel else MINT)
        s.write(panels[i] or (buyer.name if i==deal.panel else PANELS[i]), x, y, 15, "code",
                BRASS if i==deal.panel else WHITE, "center", 155)
    for i, title in enumerate(PANELS):
        s.button(f"let-{i}", 317+149*i, 507, 143, 36, title.upper(), selected=deal.panel == i, locked=signed)
    if not signed:
        s.switch("bonus", BONUS[deal.bonus], 787, 305, 433)
        s.button("exclusive", 787, 356, 433, 37, "EXCLUSIVE TRADE" if deal.exclusive else "SHARED TRADE",
                 selected=deal.exclusive)
    else:
        s.row("Rights", "Exclusive" if deal.exclusive else "Shared", 787, 317, 431)
        s.row("Bonuses", BONUS[deal.bonus], 787, 369, 431)
    terms = ("No bonuses", "£1k per podium", "£4k per win")[deal.bonus]
    s.write(f"£{deal.retainer}k   /   {terms}", 785, 430, 26, "title", width=429)
    s.write(deal.demand, 787, 469, 19, "strong", s.theme.accent, width=432)
    if not signed:
        s.button("alternative", 787, 507, 433, 36, "ORIGINAL TERMS" if b.knobs.get("alternative")
                 else "REQUEST A DIFFERENT CLAUSE")
    else:
        met = deal.sponsor in group.fulfilled
        shown = f"{group.visits.count(deal.sponsor)} appearances"
        s.write("Fulfilled" if met else f"Pending   /   {shown}", 787, 524, 17, "code")
    issue = "" if signed else group.issue(c, deal)
    s.write(issue or "A missed obligation costs two thirds of the retainer and reputation.",
            317, 579, 16, "code", s.theme.alert if issue else s.theme.dim, width=904)
    if signed:
        s.button("appearance", 317, 604, 440, 43, "ATTEND PRESS DAY   £2k", pg.K_RETURN,
                 locked=bool(c.season.checkpoint) or c.season.complete or group.visits.count(deal.sponsor)>=2)
        s.write("CONTRACT SIGNED", 1220, 625, 17, "code", s.theme.accent, "right", spacing=2)
    else:
        s.button("accept-ad", 787, 604, 433, 43, "SIGN CONTRACT   ENTER", pg.K_RETURN,
                 primary=True, locked=bool(issue))


def power_offer(b):
    c = b.career
    engine = c.world.motors
    offers = engine.suppliers(c)
    offer = offers[b.knobs.get("engine", 0) % len(offers)]
    mode = MODES[1+b.knobs.get("motor", 0)%4]
    rights = bool(b.knobs.get("rights"))
    if engine.mode != "Standard":
        mode, rights = engine.mode, engine.sponsor_rights
        if c.supplier:
            offer = c.supplier
    return offer, mode, rights


def power(b, s, c, w):
    unit = w.motors
    offer, mode, rights = power_offer(b)
    signed = unit.mode != "Standard"
    s.title("Power units", f"{c.year}   /   {unit.mode.upper()}")
    for i, label in enumerate(MODES[1:]):
        s.button("engine-mode-"+str(i), 317+i*228, 240, 219, 41, label.upper(),
                 selected=label==mode, locked=signed and label!=mode)
    price = unit.price(c, mode, offer.key, rights)
    frozen = bool(c.season.checkpoint) or c.season.complete
    if mode == "In-house":
        industry = w.config.countries[w.base].industry
        s.metric("Our engine", f"Series {unit.development+1}", 317, 312, 430)
        s.metric("Design gain", f"+{industry*2 + 4*unit.development} hp", 775, 312, 445)
        s.write("Fund a works engine for the season. Development carries into later years.", 317, 431, 19, "body")
        if signed:
            s.button("tune-engine", 317, 463, 431, 44, f"DEVELOP   £{18 + unit.development*3}k   /   +4 hp",
                     locked=frozen or unit.development>=8)
            if unit.customer == -1:
                for team, name in enumerate(c.teams[1:], 1):
                    s.button("client-"+str(team), 317+(team-1)*458, 535, 445, 43, "SUPPLY   "+name.upper(),
                             locked=frozen or bool(c.season.records))
            else:
                s.write(f"Exclusive customer    {c.teams[unit.customer]}", 317, 546, 21, "strong")
            s.write(f"Customer fee   £{w.config.engines['customer_fee']+unit.development}k", 317, 617, 17, "code")
            return
    else:
        nation, allied = unit.partner(c, offer.key)
        if signed:
            s.write(unit.designation(c), 317, 326, 28, "title", width=403)
        else:
            s.switch("engine", f"{offer.name}   /   {offer.layout}", 317, 306, 431, keys=True)
        s.write(f"{nation.name}   /   Industry {nation.industry}   /   " + ("Ally" if allied else "Import"),
                1219, 326, 17, "code", s.theme.accent, "right", 438)
        deal = offer.factory() if mode=="Works" and not signed else offer
        s.row("Specification", f"{deal.layout} {'Turbo' if deal.turbo else 'Atmospheric'}", 317, 383, 431)
        s.row("Engine supply", f"{deal.power:.1%} power   /   {deal.wear:.1%} wear", 776, 383, 443)
        s.row("Replacement", f"£{deal.price}k", 317, 428, 431)
        s.row("Delivery", f"{deal.days} days", 776, 428, 443)
        if mode == "Lease":
            s.write(f"£{2+offer.fee//20}k per round. Conservative tune   /   -3 hp, 6% less engine wear.",
                    317, 491, 18, "strong", width=900)
        elif mode == "Works":
            s.button("rights", 317, 469, 430, 43, "SUPPLIER ON TAIL" if rights else "NO ADVERTISING RIGHTS",
                     locked=signed, selected=rights)
            s.write(f"Works   +{w.config.engines['works_hp']} hp. Branding saves £12k.", 777, 490, 18, "body", width=439)
        else:
            s.write("You own the power units and pay for replacement engines.", 317, 491, 18, "body")
    if signed:
        s.write("Signed for both cars. Open F8 in the team office to manage engine stock.",
                317, 609, 18, "strong", s.theme.accent, width=895)
    else:
        s.write("Up-front fee", 317, 598, 18, "body")
        s.write(f"£{price}k", 498, 598, 34, "title", s.theme.accent)
        s.button("sign-motor", 776, 571, 444, 53, "SIGN FOR THE SEASON   ENTER", pg.K_RETURN,
                 primary=True, locked=frozen or bool(c.season.records))


def customers(b, s, c, w):
    club = BUYERS[b.knobs.get("buyer", 0)%len(BUYERS)]
    shop = w.chassis
    s.title("Customer cars", f"{shop.deliveries} DELIVERED THIS SEASON")
    s.switch("buyer", club, 317, 245, 436, keys=True)
    supplied = shop.delivered.get(club)
    locked = bool(c.season.checkpoint) or c.season.complete
    s.write("CHASSIS   /   ENGINE", 1219, 265, 16, "code", s.theme.accent, "right", spacing=2)
    for i in range(2):
        frame = shop.frames[shop.fleet[i]]
        x = 317 + i*458
        s.metric(f"Works   /   0{7+i}", f"{frame.serial}    {frame.condition}%", x, 302, 445)
        s.button(f"overhaul-{i}", x+290, 331, 143, 37, "REBUILD",
                 locked=locked or frame.condition == 100)
        price = shop.sale_price(c, frame)
        s.button(f"sell-car-{i}", x, 405, 445, 43, f"SELL £{price}k   /   REPLACE £{shop.kit_cost(c)}k",
                 locked=locked or club in shop.supplied)
    if supplied is not None:
        frame = shop.frames[supplied]
        s.write(f"{frame.serial}   /   {frame.alias}   /   {frame.condition}%", 317, 500, 21, "strong")
        s.button("rebuild-client", 317, 540, 299, 44, "REBUILD CAR", locked=locked or frame.condition==100)
    else:
        s.write("You can sell a race chassis and engine package. A replacement is built immediately.",
                317, 494, 18, "body", width=897)
    s.button("invite-client", 776, 540, 444, 44, "INVITE FOR NEXT ROUND   ENTER", pg.K_RETURN,
             primary=True, locked=locked or c.winter)
    s.write("An independent entrant can use another manufacturer's car until you supply one.",
            317, 627, 17, "body", width=898)


def render(b, s, page):
    c = b.career
    (ledgers, equity, rivals, advertising, power, customers)[TABS.index(page)](b, s, c, c.world)


def action(b, cmd, page):
    c = b.career
    w = c.world
    bank = w.treasury
    if cmd.endswith(("+", "-")):
        k = cmd[:-1]
        default = max(0, bank.backer) if k=="backer" else 0
        b.knobs[k] = b.knobs.get(k, default) + (1 if cmd.endswith("+") else -1)
        b.confirmation = ""
    elif cmd in ("borrow", "repay", "defend", "reserve"):
        return bank.bank(c, cmd)
    elif cmd in ("sell", "purchase"):
        return bank.trade(c, b.knobs.get("backer", max(0, bank.backer))%len(FUNDS), cmd=="sell")
    elif cmd.startswith("buy-firm-"):
        if b.confirmation != cmd:
            b.confirmation = cmd
            b.notice = "Confirm by pressing the bid again. Change selection to cancel."
            return
        b.confirmation = ""
        return bank.acquire(c, b.knobs.get("firm", 0)%2, cmd.endswith("1"))
    elif cmd in ("alternative", "exclusive", "rights"):
        b.knobs[cmd] = not b.knobs.get(cmd, False)
    elif cmd.startswith("let-"):
        b.knobs["panel"] = int(cmd[-1])
    elif cmd.startswith("engine-mode-"):
        b.knobs["motor"] = int(cmd[-1])
    elif cmd == "sign-motor":
        offer, mode, rights = power_offer(b)
        return w.motors.install(c, mode, offer.key, rights)
    elif cmd == "tune-engine":
        return w.motors.tune(c)
    elif cmd.startswith("client-"):
        return w.motors.supply(c, int(cmd[-1]))
    elif cmd == "accept-ad":
        return w.sponsors.sign(c, sponsorship(b)[0])
    elif cmd == "appearance":
        return w.sponsors.attend(c, sponsorship(b)[0].sponsor)
    elif page == "Customer cars":
        club = BUYERS[b.knobs.get("buyer", 0)%len(BUYERS)]
        if cmd.startswith("overhaul-"):
            return w.chassis.overhaul(c, w.chassis.fleet[int(cmd[-1])])
        if cmd.startswith("sell-car-"):
            return w.chassis.sell(c, int(cmd[-1]), club)
        if cmd == "rebuild-client":
            return w.chassis.overhaul(c, w.chassis.delivered[club])
        if cmd == "invite-client":
            from .team import action as file_entry
            file_entry(b, "lic-2", "Race entries")
            w.invitation.privateer = club
            return f"Number 12 reserved for {club}. Review the entry before qualifying."
