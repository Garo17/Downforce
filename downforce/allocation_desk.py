"""One driver's physical tyre rack and the last inspection of each set."""

import pygame as pg

from . import rubber_art
from .allocation import CODES
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    rule,
    text,
    toggle,
)
from .garage import button
from .identity import current
from .pressure import cold_psi
from .set_plan import project
from .stint import TYRES
from .strategy_sheet import badge

MINT = (144, 231, 183)
SILVER = (183, 208, 199)
COLOUR = (69, 94, 91)
PALE = (217, 229, 213)
WHEELS = ("FL", "FR", "RL", "RR")
HOLDS = {"hold-free": "", "hold-qualifying": "qualifying", "hold-race": "race"}


class TyreStore:
    """Selection belongs to the open run card, grid or pit draft."""

    def __init__(self, desk, driver=None):
        self.desk = desk
        self.editor = desk.editor
        self.weekend = desk.weekend
        self.brief = desk.phase == "briefing"
        self.review = desk.phase == "result"
        self.stock = desk.gp.allocation if self.review else (
            self.editor.allocation if self.editor else self.weekend.allocation
        )
        self.session = "race"
        if self.brief:
            self.session = "qualifying" if self.weekend.is_q else "practice"
        self.i = self.editor.i if self.editor else self.weekend.trim_driver
        if driver is not None:
            self.i = driver
        self._inspect()

    @property
    def index(self):
        return self.editor.j if self.editor else 0

    @property
    def rows(self):
        return self.editor.stops if self.editor else self.desk.plans[self.i]

    @property
    def live(self):
        return self.editor is not None and self.editor.gp is not None

    def _inspect(self):
        self.rack = self.stock.sets[self.i].copy()
        self.on_car = self.stock.fitted[self.i]
        if self.on_car:
            self.rack[self.on_car] = self.stock.current(self.i, self.desk.gp.stints[self.i])
        self._bookings()
        self.code = self.pick or next(t.code for t in self.rack.values() if t.compound == self.compound)

    def _bookings(self):
        self.booked = {}
        if self.review:
            self.pick = self.explicit = self.on_car
            self.compound = self.desk.gp.stints[self.i].compound
            return
        if self.brief:
            w = self.weekend
            self.compound = w.settings[self.i][0]
            self.explicit = w.picks[self.i]
            chosen = self.stock.choose(
                self.i, self.compound, self.session, code=self.explicit,
                laps=4 if w.is_q else w.laps + 1,
            )
        else:
            row = self.rows[self.index]
            self.compound = row.compound
            if self.compound is None:
                self.compound = next(
                    r.compound for r in reversed(self.rows[:self.index]) if r.compound is not None
                )
            self.explicit = row.set_id
            for j, other in enumerate(self.rows):
                if j != self.index and other.set_id:
                    self.booked[other.set_id] = f"PIT {other.lap}" if j else "GRID"
            if self.editor:
                chosen = self.editor.projected()[self.index]
            else:
                chosen = project(self.stock, self.i, self.rows, self.desk.laps)[0]
        self.pick = chosen.code if chosen else None

    def _reason(self):
        if self.review:
            return "Final readings at the end of the race."
        t = self.rack[self.code]
        if self.live and not self.index:
            return "Choose a pit stop to fit replacement tyres."
        if t.code == self.on_car:
            return "Already fitted. Select Keep to stay on this set."
        if t.code in self.booked:
            return f"Already assigned to {self.booked[t.code].lower()}."
        if not t.usable:
            return f"{t.damage}. This set cannot be refitted."
        if not t.available(self.session):
            return f"Reserved for {t.reserve}. Release it to use it now."
        if self.brief and sum(v.usable for v in self.rack.values()) <= 1:
            return "The last usable set is needed for the race."
        return ""

    def _change(self, code):
        if self.brief:
            self.weekend.trim_driver = self.i
            self.weekend.picks[self.i] = code
            if code:
                self.weekend.settings[self.i][0] = self.rack[code].compound
        else:
            row = self.rows[self.index]
            row.set_id = code
            if code:
                row.compound = self.rack[code].compound
            if self.editor:
                self.editor.message = ""

    def key(self, key):
        if key in (pg.K_UP, pg.K_DOWN):
            pos = CODES.index(self.code) + (1 if key == pg.K_DOWN else -1)
            return "rack-" + CODES[pos % len(CODES)]
        return {
            pg.K_7: "driver-0", pg.K_8: "driver-1",
            pg.K_q: "hold-qualifying", pg.K_r: "hold-race", pg.K_f: "hold-free",
            pg.K_a: "store-auto", pg.K_RETURN: "fit-set",
            pg.K_ESCAPE: "close-store", pg.K_i: "close-store",
        }.get(key)

    def buttons(self):
        items = [("close-store", (51, 671, 166, 52), "CLOSE   ESC")]
        for i in (0, 1):
            if not self.editor or self.editor.available(i):
                label = f"0{7+i}   {current().field[i].name.upper()}"
                items.append((f"driver-{i}", (354 + 262 * i, 99, 251, 49), label))
        for j, code in enumerate(CODES):
            items.append((f"rack-{code}", (51, 201 + 34 * j, 677, 33), code))
        if self.review:
            return items
        if not self.live and not self.weekend.grid and self.rack[self.code].usable:
            for j, (cmd, label) in enumerate(zip(HOLDS, ("FREE  F", "QUALIFY  Q", "RACE  R"))):
                items.append((cmd, (774 + 151 * j, 600, 146, 38), label))
        if not (self.live and self.index == 0) and (self.brief or self.rows[self.index].compound is not None):
            items.append(("store-auto", (229, 671, 160, 52), "AUTO   A"))
        if not self._reason():
            items.append(("fit-set", (912, 667, 310, 59), f"USE {self.code}", "ENTER"))
        return items

    def action(self, cmd):
        if cmd == "close-store":
            return True
        if cmd not in {b[0] for b in self.buttons()}:
            return False
        if cmd.startswith("rack-"):
            self.code = cmd[5:]
        elif cmd.startswith("driver-"):
            i = int(cmd[-1])
            if self.i != i:
                self.i = i
                if self.editor:
                    self.editor.action(f"car-{i}")
                self._inspect()
        elif cmd in HOLDS:
            item = self.rack[self.code]
            item.reserve = HOLDS[cmd]
            if self.brief and self.explicit == self.code and not item.available(self.session):
                self._change(None)
            self._bookings()
        elif cmd in ("fit-set", "store-auto"):
            self._change(self.code if cmd == "fit-set" else None)
            return True
        return False

    def _assignment(self, item):
        if item.code == self.on_car:
            return "ON CAR", TEAL
        if item.damage:
            return item.damage.upper(), RED
        if item.code in self.booked:
            return self.booked[item.code], TEAL
        if item.reserve and not self.review:
            return "HOLD " + ("Q" if item.reserve == "qualifying" else "RACE"), RED
        if item.code == self.pick:
            return "SELECTED" if self.explicit else "AUTO", TEAL
        return item.status.upper(), DIM

    def _row(self, dst, r, item, over):
        active = item.code == self.code
        y = r.centery
        pg.draw.rect(dst, PALE if active else WHITE if over else PAPER, r)
        if active:
            pg.draw.rect(dst, TEAL, (r.x, r.y, 5, r.h))
        rule(dst, r.x, r.bottom, r.right, r.bottom, LINE)
        text(dst, item.code, 68, y, 18, "code", TEAL if active else INK)
        badge(dst, (142, y), item.compound, 13)
        text(dst, TYRES[item.compound], 164, y, 16, "strong")
        text(dst, f"{item.age:.1f}", 321, y, 17, "code", INK, "right", 55)
        pg.draw.rect(dst, LINE, (351, y - 4, 72, 8))
        ink = RED if item.life < 0.25 else TEAL
        pg.draw.rect(dst, ink, (351, y - 4, round(72 * item.life), 8))
        text(dst, f"{item.life:.0%}", 476, y, 17, "code", ink, "right")
        text(dst, item.cycles, 533, y, 17, "code", INK, "center")
        name, shade = self._assignment(item)
        text(dst, name, 582, y, 16, "code", shade)
        if over:
            pg.draw.rect(dst, TEAL, r, 1)

    def draw(self, dst, mouse):
        drawing_board(dst, self.desk.name, f"{current().teams[0].upper()}   /   WEEKEND ALLOCATION")
        text(dst, "TYRE STORE", 51, 123, 44, "title")
        if self.review:
            context = "FINAL SETS"
        elif self.brief:
            context = self.session.upper()
        elif self.index:
            context = f"PIT STOP   /   LAP {self.rows[self.index].lap}"
        else:
            context = "CURRENT STINT" if self.live else "STARTING GRID"
        text(dst, context, 1221, 123, 20, "code", RED, "right", 323, 1)
        pg.draw.rect(dst, INK, (51, 164, 677, 37))
        for x, title in ((68, "SET"), (130, "COMPOUND"), (277, "LAPS"), (353, "LIFE LEFT"), (504, "CYCLES"), (582, "STATUS")):
            text(dst, title, x, 182, 15, "code", WHITE, spacing=1)
        item = self.rack[self.code]
        setup = self.weekend.settings[self.i][1] if self.brief else self.rows[self.index].setup
        _inspection(dst, item, self.live and self.code == self.on_car, setup)
        if self.review:
            text(dst, "Final set on car and all sets used this weekend.", 998, 619, 17, "strong", TEAL, "center")
        elif self.live or self.weekend.grid or not item.usable:
            note = self._reason() or "Cold pressures are set on the strategy sheet."
            text(dst, note, 998, 619, 17, "strong", TEAL, "center", 443)
        pointer = False
        tip = self._reason()
        for cmd, box, label, *side in self.buttons():
            r = pg.Rect(box)
            over = r.collidepoint(mouse)
            pointer |= over
            if cmd.startswith("rack-"):
                self._row(dst, r, self.rack[label], over)
            elif cmd.startswith("driver-"):
                toggle(dst, r, label, over, int(cmd[-1]) == self.i)
            elif cmd in HOLDS:
                toggle(dst, r, label, over, item.reserve == HOLDS[cmd])
                if over:
                    tip = {
                        "hold-free": "Release this set for any session.",
                        "hold-qualifying": "Keep this set out of practice.",
                        "hold-race": "Keep this set for the Grand Prix.",
                    }[cmd]
            else:
                button(dst, r, label, over, bool(side), *side)
                if over and cmd == "store-auto":
                    tip = "Let the crew pick a set of the planned compound."
        rule(dst, 23, 655, 1255, 655, INK)
        if self.review:
            text(dst, "7 / 8   CAR     UP / DOWN   INSPECT SET", 253, 697, 17, "code", DIM)
            text(dst, f"{len([t for t in self.rack.values() if t.history])} OF 13 SETS USED", 1220, 697, 18, "code", TEAL, "right")
            return pointer
        plan = self.pick or ("KEEP" if not self.brief and self.rows[self.index].compound is None else "NO SET")
        text(dst, f"7 / 8   CAR     UP / DOWN   SET     PLAN   {plan}", 409, 685, 16, "code", INK, max_w=484)
        note = "Apply the pit plan to confirm changes." if self.editor else "Holds apply when selected. Enter chooses a set."
        text(dst, tip or note, 409, 713, 16, "strong", TEAL, max_w=484)
        if self._reason():
            text(dst, "UNAVAILABLE", 1067, 697, 20, "code", RED, "center", 301, 2)
        return pointer


def _inspection(dst, item, fitted, setup):
    pg.draw.rect(dst, DARK, (758, 164, 478, 423))
    pg.draw.rect(dst, TEAL, (758, 164, 478, 51))
    text(dst, item.code, 776, 190, 30, "title", WHITE)
    text(dst, TYRES[item.compound].upper(), 866, 190, 18, "code", MINT)
    text(dst, item.status.upper(), 1218, 190, 17, "code", GOLD, "right", 132, 1)
    psi = item.pressure.psi if item.history or fitted else cold_psi(setup)
    for k, name in enumerate(WHEELS):
        x = 913 + k * 87
        rubber_art.tyre(dst, (x - 40, 221), item, k, item.pressure.psi[k] == 0)
        text(dst, name, x, 340, 17, "code", MINT, "center", spacing=1)
        for band in range(3):
            worn = item.tread.wear[k * 3 + band]
            text(dst, f"{worn:.1%}", x, 367 + band * 24, 16, "code", GOLD if worn > .75 else WHITE, "center")
        text(dst, f"{psi[k]:.1f}", x, 444, 17, "code", MINT, "center")
    text(dst, "WEAR", 776, 340, 15, "code", SILVER, spacing=1)
    for j, name in enumerate(("INNER", "MIDDLE", "OUTER")):
        text(dst, name, 776, 367 + j * 24, 15, "code", SILVER)
    label = "LIVE PSI" if fitted else "LAST PSI" if item.history else "COLD PSI"
    text(dst, label, 776, 444, 15, "code", SILVER)
    text(dst, f"{item.km:.1f}", 776, 253, 27, "title", WHITE, max_w=88)
    text(dst, "KM RUN", 776, 281, 14, "code", SILVER, spacing=1)
    for y in (353, 429, 462):
        rule(dst, 775, y, 1219, y, COLOUR)
    r = item.rubber
    for n, (label, values) in enumerate((("GRAIN", r.grain), ("BLISTER", r.blister), ("FLAT SPOT", r.spots), ("CASING", r.risk))):
        x = 775 + n * 114
        peak = max(values)
        text(dst, label, x, 480, 14, "code", SILVER)
        wheel = WHEELS[values.index(peak) // (3 if n < 2 else 1)]
        value = f"{wheel} {peak:.0%}" if peak else "0%"
        text(dst, value, x, 503, 17, "code", GOLD if peak >= .2 else WHITE)
    rule(dst, 775, 520, 1219, 520, COLOUR)
    history = "   /   ".join(
        f"{label} {item.history.count(session)}"
        for label, session in (("FP", "practice"), ("Q", "qualifying"), ("GP", "race"))
        if session in item.history
    )
    text(dst, history or "UNUSED SET", 776, 543, 16, "code", MINT, max_w=257)
    loss = f"PEAK GRIP  -{item.grip_loss:.2%}" if item.grip_loss else "NO CYCLE LOSS"
    text(dst, loss, 1217, 543, 15, "code", WHITE, "right")
    note = "Scrubbed rubber loses less grip when cold." if item.scrubbed else "Life is limited by the most worn tread section."
    text(dst, note, 776, 567, 16, "strong", SILVER, max_w=438)
