"""Career contracts and works orders, separate from the F8 weekend workshop."""

import pygame as pg

from .draw import DARK, DIM, GOLD, INK, LINE, RED, TEAL, WHITE, toggle
from .engine_lab import lab_locked
from .engine_specs import ENGINES
from .season_engines import GAPS, day_at
from .suppliers import lookup, offers
from .turbo_era import EraGrid

MINT = (144, 235, 192)
BRASS = (255, 210, 120)
STEEL = (53, 78, 76)


def _choice(s, cmd, x, w, label, active, y=171):
    if s.dst is not None:
        toggle(s.dst, pg.Rect(x, y, w, 38), label, False, active)
    s.add("supply:" + cmd, x, y, w, 38, "")


def _bank_plan(s, offer):
    """Top view of the heads with the firing order stamped on the bores."""
    spec = ENGINES[offer.layout]
    rows = len(spec.collectors)
    columns = spec.cylinders // rows
    spacing = min(27, 144 // columns)
    y = 304 - (rows - 1) * 11
    x = 1125 - columns * spacing // 2
    for row in range(rows):
        s.box(x - 3, y - 10, columns * spacing + 6, 20, STEEL)
        for n in range(columns):
            cx = x + n * spacing + spacing // 2
            if s.dst is not None:
                pg.draw.circle(s.dst, DARK, (cx, y), 9)
                pg.draw.circle(s.dst, MINT, (cx, y), 9, 1)
            s.t(spec.order[row * columns + n], cx, y, 12, "code", WHITE, "center")
        y += 22


def _tier(o):
    return "Works" if o.works else "Customer"


def _power(c, offer):
    grid = EraGrid(c.formula_year, offer.turbo, (offer.key, None, None))
    return grid.peak(0, c.designs[0].hp)


def _delivery(due):
    return next(n + 1 for n in range(len(GAPS)) if day_at(n) >= due)


class SupplyDesk:
    def __init__(self, c, origin):
        self.c = c
        self.origin = origin
        self.offers = offers(c.formula_year, False) + offers(c.formula_year, True)
        self.selected = c.supplier or next(o for o in self.offers if o.turbo == c.turbo)
        self.factory = bool(c.supplier or c.season.records or c.season.checkpoint)
        self.slot = 0
        self.pending = None
        self.log = None
        self.offset = 0

    @property
    def engines(self):
        current = [u for row in self.c.stock.pool.units[:2] for u in row]
        return current + [u for u in reversed(self.c.stock.retired) if u.serial[:2] in ("07", "08")]

    @property
    def bids(self):
        return [o for o in self.offers if o.works == self.selected.works]

    @property
    def lock(self):
        if self.c.season.complete:
            return "Season closed. New offers arrive in winter."
        if self.c.season.checkpoint is not None:
            return "Weekend in progress. Finish it to reopen the factory."
        return ""

    @property
    def sign_issue(self):
        if self.c.supplier:
            deal = self.c.supplier
            return f"Signed for {self.c.year}   /   {deal.name} {_tier(deal)}"
        if self.lock:
            return self.lock
        if lab_locked(self.c):
            return "Your approved specification fixes the supplier until winter."
        if self.c.season.records:
            return "Standard supply for this season. Contracts reopen in winter."
        if self.selected.fee > self.c.available:
            return "Insufficient funds after reserving driver pay."
        return ""

    @property
    def factory_lock(self):
        if self.lock:
            return self.lock
        if not (self.c.supplier or self.c.season.records):
            return "Sign a contract or run round one on standard supply."
        return ""

    def back(self):
        if self.pending:
            return "supply:cancel", "ESC  CANCEL"
        if self.log is not None:
            return "supply:close", "ESC  INVENTORY"
        return self.origin, "ESC  BACK"

    def key(self, key):
        if key == pg.K_ESCAPE:
            return self.back()[0]
        enter = key == pg.K_RETURN
        if self.pending:
            return "supply:confirm" if enter else None
        if self.log is not None:
            return {
                pg.K_LEFT: "supply:prev",
                pg.K_RIGHT: "supply:next",
                pg.K_UP: "supply:newer",
                pg.K_DOWN: "supply:older",
                pg.K_l: "supply:close",
            }.get(key)
        if key in (pg.K_TAB, pg.K_F8):
            return "supply:contract" if self.factory else "supply:factory"
        if self.factory and key == pg.K_l:
            return "supply:log"
        if key in (pg.K_UP, pg.K_DOWN):
            step = 1 if key == pg.K_DOWN else -1
            if self.factory:
                return f"supply:unit-{(self.slot + step) % 6}"
            return f"supply:bid-{(self.bids.index(self.selected) + step) % len(self.bids)}"
        if not self.factory:
            if key in (pg.K_LEFT, pg.K_RIGHT):
                return "supply:customer" if key == pg.K_LEFT else "supply:works"
            if enter and not self.sign_issue:
                return "supply:sign"
        elif not self.factory_lock:
            if key == pg.K_r:
                return "supply:Rebuild"
            if key == pg.K_n:
                return "supply:Replace"
            if pg.K_1 <= key <= pg.K_3:
                return f"supply:give-{key - pg.K_1}"
        return None

    def action(self, book, cmd):
        c, offer = self.c, self.selected
        i, j = divmod(self.slot, 3)
        if cmd == "cancel":
            self.pending = None
        elif cmd == "confirm" and self.pending:
            task, self.pending = self.pending, None
            unit = c.stock.pool.units[i][j]
            if task == "sign":
                c.sign_supplier(offer.key)
                notice = f"{offer.name} {_tier(offer)} signed for both cars."
            elif task.startswith("give-"):
                c.exchange_engines(i, j, int(task[-1]))
                notice = f"{unit.serial} transferred to car 0{8 - i}."
            else:
                c.order_engine(i, j, task)
                notice = f"{unit.serial}   /   Factory order placed."
            book._commit("supply", notice)
        elif self.pending:
            return
        elif cmd == "log":
            self.log, self.offset = self.slot, 0
        elif cmd == "close":
            self.log = None
        elif self.log is not None:
            if cmd in ("next", "prev"):
                self.log = (self.log + (1 if cmd == "next" else -1)) % len(self.engines)
                self.offset = 0
            elif cmd == "older" and len(self.engines[self.log].history) > self.offset + 8:
                self.offset += 8
            elif cmd == "newer":
                self.offset = max(0, self.offset - 8)
        elif cmd in ("contract", "factory"):
            self.factory = cmd == "factory"
        elif cmd.startswith("unit-"):
            self.slot = int(cmd[-1])
        elif cmd in ("works", "customer"):
            self.selected = next(
                o for o in self.offers if o.name == offer.name and o.works == (cmd == "works")
            )
        elif cmd.startswith("bid-"):
            self.selected = self.bids[int(cmd[-1])]
        elif cmd == "sign" and not self.sign_issue:
            self.pending = cmd
        elif self.factory and not self.factory_lock:
            if cmd in ("Rebuild", "Replace"):
                cost, _ = c.stock.quote(i, j, cmd, c.supplier)
                if cost > c.available:
                    raise ValueError("Insufficient funds after reserving driver pay.")
            elif cmd.startswith("give-"):
                reason = c.stock.exchange_issue(i, j, int(cmd[-1]))
                if reason:
                    raise ValueError(reason)
            else:
                return
            self.pending = cmd

    def render(self, s):
        if self.log is not None:
            return self._logbook(s)
        _choice(s, "contract", 51, 197, "CONTRACTS", not self.factory)
        _choice(s, "factory", 255, 197, "INVENTORY", self.factory)
        if self.factory:
            self._inventory(s)
        else:
            self._contracts(s)
        if self.pending:
            s.t(
                "REVIEW CONTRACT" if self.pending == "sign" else "REVIEW FACTORY ORDER",
                51,
                120,
                32,
                "title",
                INK,
            )
            s.t(self.c.teams[0].upper(), 964, 120, 18, "code", DIM, "right", 410)
            s.items = s.items[:1]
            s.act("supply:confirm", "CONFIRM")

    def _contracts(self, s):
        c, sel = self.c, self.selected
        _choice(s, "customer", 509, 141, "CUSTOMER", not sel.works)
        _choice(s, "works", 657, 126, "WORKS", sel.works)
        s.t(f"{c.year}   /   TWO CARS   /   ONE SEASON", 1219, 190, 17, "code", TEAL, "right")
        s.box(51, 225, 732, 36)
        for x, title in (
            (67, "SUPPLIER"),
            (232, "ENGINE"),
            (378, "PEAK"),
            (482, "WEAR"),
            (577, "DELIVERY"),
            (702, "FEE"),
        ):
            s.t(title, x, 243, 15, "code", WHITE, spacing=1)
        bids = self.bids
        h = 266 // len(bids)
        for j, o in enumerate(bids):
            top = 261 + h * j
            y = top + h // 2
            active = o == sel
            ink = WHITE if active else INK
            s.box(51, top, 732, h - 1, TEAL if active else WHITE)
            if active:
                s.box(51, top, 6, h - 1, GOLD)
            s.t(o.name.upper(), 67, y, 23, "title", ink)
            label = ENGINES[o.layout].name + (" T" if o.turbo else "")
            s.t(label.upper(), 232, y, 17, "code", ink, width=128)
            s.t(f"{_power(c, o)} hp", 378, y, 17, "code", ink)
            col = (BRASS if active else RED) if o.wear > 1 else (MINT if active else TEAL)
            s.t(f"{o.wear:.0%}", 482, y, 17, "code", col)
            s.t(f"{o.days} days", 577, y, 17, "code", ink)
            s.t(f"£{o.fee}k", 702, y, 18, "code", ink)
            s.add(f"supply:bid-{j}", 51, top, 732, h - 1, "")
        s.t("REGISTERED SUPPLIERS", 52, 556, 16, "code", DIM, spacing=1)
        for i, key in enumerate(c.supplier_keys):
            x = 51 + i * 245
            s.box(x, 579, 238, 71, WHITE)
            s.box(x, 579, 238, 3, TEAL if not i else LINE)
            s.t(c.teams[i], x + 11, 601, 17, "strong", width=216)
            signed = lookup(c.formula_year, key) if key else None
            name = f"{signed.name}  /  {_tier(signed)}" if signed else "Standard"
            s.t(name, x + 11, 631, 16, "code", TEAL, width=214)
        s.box(802, 225, 419, 425)
        s.box(802, 225, 419, 5, GOLD)
        s.t(
            _tier(sel).upper() + "    /    " + ("TURBO" if sel.turbo else "N/A"),
            823,
            259,
            15,
            "code",
            BRASS,
            spacing=1,
        )
        s.t(sel.name.upper(), 822, 304, 41, "title", WHITE, width=212)
        _bank_plan(s, sel)
        s.line(354, 823, 1199, STEEL)
        grid = EraGrid(c.formula_year, sel.turbo, (sel.key, None, None))
        unit = grid.engines[0]
        labels = (
            ("Specification", f"{unit.litres:.1f} L {unit.name}"),
            ("Redline", f"{unit.redline:,} rpm"),
            ("Replacement", f"£{sel.price}k   /   {sel.days} days"),
            ("Season fee", f"£{sel.fee}k"),
        )
        for j, (label, value) in enumerate(labels):
            s.t(label, 823, 381 + j * 35, 18, "strong", WHITE)
            s.t(value, 1198, 381 + j * 35, 18, "code", MINT, "right")
        s.line(512, 823, 1199, STEEL)
        if self.pending:
            s.t(f"Sign for both cars until {c.year} ends?", 823, 541, 18, "strong", BRASS)
            s.t(
                f"Pay £{sel.fee}k now. £{c.available - sel.fee}k remains available.",
                823,
                580,
                17,
                "code",
                WHITE,
                width=375,
            )
            s.t("You cannot change supplier this season.", 823, 618, 16, "code", WHITE)
            s.hint("Confirm to sign and save the contract.")
        else:
            s.t(
                "Works support cuts delivery times."
                if sel.works
                else "Lower wear extends engine life.",
                823,
                542,
                18,
                "strong",
                BRASS,
            )
            s.t("Workshop bills draw on team funds,", 823, 581, 17, "code", WHITE)
            s.t("up to £24k per race weekend.", 823, 615, 17, "code", WHITE)
            if self.sign_issue:
                s.hint(self.sign_issue)
                s.act("supply:factory", "INVENTORY", side="TAB")
            else:
                s.hint("Compare with arrows. Skip signing for standard supply.")
                s.act("supply:sign", "REVIEW DEAL")

    def _inventory(self, s):
        c = self.c
        stock = c.stock
        pool = stock.pool
        jobs = {job.serial: job for job in stock.jobs}
        n = len(c.season.records)
        header = f"DAY {stock.day:03}    /    " + (
            "SEASON CLOSED" if c.season.complete else f"ROUND {n + 1:02}"
        )
        if n < len(GAPS) - 1:
            header += f"    /    R{n + 2:02} ON DAY {day_at(n + 1):03}"
        deal = c.supplier
        s.t(
            (deal.name.upper() + " " + _tier(deal).upper()) if deal else "STANDARD SUPPLY",
            491,
            190,
            18,
            "code",
            TEAL,
        )
        s.t(header, 1219, 190, 17, "code", TEAL, "right")
        s.box(51, 225, 732, 36)
        for x, title in (
            (66, "CAR"),
            (133, "SERIAL"),
            (237, "SLOT"),
            (354, "KM"),
            (433, "CONDITION"),
            (602, "ORDER  /  DUE"),
        ):
            s.t(title, x, 243, 15, "code", WHITE, spacing=1)
        for row in range(6):
            i, j = divmod(row, 3)
            unit = pool.units[i][j]
            job = jobs.get(unit.serial)
            top = 261 + 51 * row + 5 * i
            y = top + 25
            active = row == self.slot
            ink = WHITE if active else INK
            s.box(51, top, 732, 50, TEAL if active else WHITE)
            if active:
                s.box(51, top, 6, 50, GOLD)
            s.t(f"0{7 + i}", 66, y, 18, "code", ink)
            s.t(f"{unit.serial}  {unit.spec}", 133, y, 23, "title", ink, width=91)
            slot = "FITTED" if pool.fitted[i] == j else "AWAY" if unit.serial in pool.away else "SPARE"
            s.t(slot, 237, y, 16, "code", ink)
            s.t(f"{unit.km:.1f}", 390, y, 16, "code", ink, "right", 75)
            level = 1 - unit.severity
            fill = (BRASS if active else RED) if level < 0.7 else (MINT if active else TEAL)
            s.box(433, y - 4, 77, 8, STEEL if active else LINE)
            s.box(433, y - 4, round(77 * level), 8, fill)
            s.t(f"{level:.1%}", 579, y, 16, "code", ink, "right")
            state = f"{job.kind}  /  D{job.due:03}" if job else "Failed" if unit.failure else "—"
            s.t(state, 602, y, 16, "code", ink)
            s.add(f"supply:unit-{row}", 51, top, 732, 50, "")
        i, j = divmod(self.slot, 3)
        unit = pool.units[i][j]
        job = jobs.get(unit.serial)
        s.t(f"{unit.serial}   /   LAST ENTRY", 53, 602, 15, "code", DIM, spacing=1)
        s.t(
            unit.history[-1] if unit.history else "No running recorded.",
            53,
            634,
            18,
            "code",
            TEAL,
            width=539,
        )
        if not self.pending:
            s.add("supply:log", 615, 596, 168, 48, "LOGBOOK   L")
        s.box(802, 225, 419, 425)
        s.box(802, 225, 419, 5, GOLD)
        s.t(f"CAR 0{7 + i}   /   {unit.role.upper()}   /   SPEC {unit.spec}", 823, 259, 16, "code", BRASS, spacing=1)
        s.t(unit.serial, 822, 302, 39, "title", WHITE)
        life = unit.life_km / (deal.wear if deal else 1)
        s.t(f"{life:.0f} KM EST. LIFE", 1198, 304, 17, "code", MINT, "right")
        s.t(f"{unit.seconds / 3600:.2f} h   /   {unit.overrevs} over-revs", 823, 346, 17, "code", WHITE)
        worn = f"{unit.worst}   /   {unit.severity:.1%} wear" if unit.severity else "New condition"
        s.t(unit.failure or worn, 823, 378, 17, "code", BRASS if unit.severity else MINT)
        s.line(404, 823, 1199, STEEL)
        if self.pending:
            self._review(s, i, j, unit)
        elif job:
            s.t(job.kind.upper() + " ORDERED", 823, 445, 27, "title", WHITE)
            s.t(f"Paid £{job.cost}k    /    Due day {job.due}", 823, 491, 17, "code", BRASS)
            s.t(
                f"{job.due - stock.day} days left    /    Ready R{_delivery(job.due):02}",
                823,
                531,
                17,
                "code",
                MINT,
            )
            s.t(
                "Away at the factory." if job.kind == "Rebuild" else "Run this engine until delivery.",
                823,
                589,
                17,
                "code",
                WHITE,
            )
        elif self.factory_lock:
            s.t("FACTORY CLOSED", 823, 461, 27, "title", WHITE)
            s.t(self.factory_lock, 823, 516, 17, "code", BRASS, width=374)
        else:
            self._work(s, i, j)
        if not self.pending:
            s.hint(self.factory_lock or "Up / down selects an engine. Factory days pass after races.")
            s.act("supply:contract", "CONTRACTS", side="TAB")

    def _work(self, s, i, j):
        c = self.c
        for k, (kind, label) in enumerate((("Rebuild", "REBUILD  R"), ("Replace", "REPLACE  N"))):
            y = 424 + k * 53
            try:
                cost, days = c.stock.quote(i, j, kind, c.supplier)
            except ValueError as e:
                s.t(str(e), 824, y + 20, 16, "code", BRASS, width=372)
                continue
            if cost <= c.available:
                s.add("supply:" + kind, 823, y, 142, 40, label)
                s.t(f"£{cost}k   /   {days} days", 1198, y + 20, 17, "code", WHITE, "right")
            else:
                s.t(f"{kind}   /   Need £{cost}k available.", 823, y + 20, 17, "code", BRASS)
        s.line(539, 823, 1199, STEEL)
        s.t(f"EXCHANGE WITH CAR 0{8 - i}", 823, 566, 16, "code", MINT, spacing=1)
        for k, target in enumerate(c.stock.pool.units[1 - i]):
            x = 823 + k * 128
            if c.stock.exchange_issue(i, j, k):
                s.t("LOCKED", x + 59, 610, 16, "code", BRASS, "center")
            else:
                s.add(f"supply:give-{k}", x, 590, 119, 40, f"{k + 1}   {target.serial}")

    def _review(self, s, i, j, unit):
        c = self.c
        task = self.pending
        if task.startswith("give-"):
            other = c.stock.pool.units[1 - i][int(task[-1])]
            title = "EXCHANGE ENGINES?"
            lines = (
                f"{unit.serial} to car 0{8 - i}   /   {other.serial} to car 0{7 + i}",
                "Both engines keep their wear and history.",
                "No charge.",
            )
        else:
            price, days = c.stock.quote(i, j, task, c.supplier)
            due = c.stock.day + days
            event = _delivery(due)
            title = f"{task.upper()} {unit.serial}?"
            lines = (
                f"£{price}k now. £{c.available - price}k remains available.",
                f"Due day {due}   /   Ready for round {event:02}",
                "Unavailable until the rebuild is complete."
                if task == "Rebuild"
                else "This unit retires when its replacement arrives.",
            )
        s.t(title, 823, 449, 27, "title", WHITE)
        for k, line in enumerate(lines):
            s.t(line, 823, 499 + 47 * k, 17, "code", BRASS if k == 2 else MINT, width=374)
        s.hint("Confirm to save this order.")

    def _logbook(self, s):
        engines = self.engines
        unit = engines[self.log]
        status = f"CAR 0{7 + self.log // 3}" if self.log < 6 else "RETIRED"
        s.add("supply:prev", 51, 177, 50, 41, "<")
        s.t(f"{unit.serial}   /   {status}", 120, 198, 30, "title")
        s.add("supply:next", 371, 177, 50, 41, ">")
        s.t(f"ENGINE {self.log + 1:02} / {len(engines):02}", 450, 198, 16, "code", TEAL)
        s.t(
            f"{len(engines) - 6} RETIRED   /   {self.c.year} ENGINE LOGBOOK",
            1219,
            198,
            17,
            "code",
            DIM,
            "right",
        )
        s.box(51, 238, 1170, 83)
        for n, (label, value) in enumerate(
            (
                ("DISTANCE", f"{unit.km:.1f} km"),
                ("RUN TIME", f"{unit.seconds / 3600:.2f} h"),
                ("OVER-REVS", str(unit.overrevs)),
                ("CONDITION", f"{1 - unit.severity:.1%}"),
                ("LIMITING PART", unit.worst if unit.severity else "None"),
            )
        ):
            x = 71 + n * 230
            s.t(label, x, 260, 15, "code", MINT, spacing=1)
            s.t(value, x, 295, 24, "title", WHITE, width=200)
        history = unit.history[::-1] or ["No entries recorded."]
        for n, line in enumerate(history[self.offset : self.offset + 8]):
            y = 349 + 40 * n
            s.t(f"{len(history) - n - self.offset:02}", 67, y, 17, "code", TEAL)
            s.t(line, 130, y, 18, "code", INK)
            s.line(y + 19)
        if self.offset:
            s.add("supply:newer", 865, 687, 171, 43, "NEWER")
        if len(history) > self.offset + 8:
            s.add("supply:older", 1050, 687, 171, 43, "OLDER")
        s.hint("Left / right changes engine. The newest entry comes first.")
