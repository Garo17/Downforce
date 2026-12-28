"""Historic engine regulations and constructor entries for the selected year."""

from dataclasses import replace
from functools import lru_cache
from math import cos, sin, tau

import pygame as pg

from . import floor_desk
from .boost import TurboState
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    rule,
    text,
    toggle,
)
from .garage import button
from .gear_setup import for_year as gears_for_year
from .ground_effect import BAN as FLAT_BOTTOM
from .ground_effect import DEBUT as FIRST_FLOOR
from .ground_effect import FloorGrid
from .identity import current, identity
from .suspension_link import for_year
from .turbo_era import BAN, DEBUT, EraGrid, rules

MINT = (134, 232, 190)
STEEL = (157, 190, 183)
GRID = (32, 57, 59)
NOTES = {
    1977: (
        "THE FIRST TURBO",
        "Renault brings the 1.5 L turbo to Silverstone.",
        "Expect long lag and fragile early hardware.",
    ),
    1978: (
        "DEVELOPMENT YEAR",
        "A little more pressure and a quicker response.",
        "Keep an eye on the engine and clutch.",
    ),
    1979: (
        "FIRST VICTORY",
        "A turbo wins its first Grand Prix at Dijon.",
        "A faster spool helps on corner exits.",
    ),
    1980: (
        "BUILDING PRESSURE",
        "Long straights reward a sustained throttle.",
        "A lift dumps pressure but the shaft keeps turning.",
    ),
    1981: (
        "GROWING COMPETITION",
        "Higher targets make the fuel mix more important.",
        "A lean mixture can stretch a stint.",
    ),
    1982: (
        "THE FOUR JOINS IN",
        "A second rival brings a turbo to the GP1 grid.",
        "Compare its inline four with the V6.",
    ),
    1983: (
        "A TURBO CHAMPION",
        "A turbo powers a driver to the title for the first time.",
        "This is the last year to refuel until 1994.",
    ),
    1984: (
        "ONE TANK",
        "Refuelling ends. Every car starts with 220 litres.",
        "Tyres and repairs are still available in the pits.",
    ),
    1985: (
        "THE FUEL RACE",
        "Boost rises but the fuel allowance stays flat.",
        "Check your range before ordering a push.",
    ),
    1986: (
        "TURBOS ONLY",
        "All six cars run a 1.5 L turbo. Fuel falls to 195 L.",
        "Watch for heat and clutch wear under boost.",
    ),
    1987: (
        "THE POP-OFF VALVE",
        "A 4.0 bar absolute ceiling limits turbo pressure.",
        "Atmospheric engines return with a 3.5 L limit.",
    ),
    1988: (
        "THE LAST TURBOS",
        "Turbo teams get 150 litres and 2.5 bar absolute.",
        "The 3.5 L alternative escapes the fuel cap.",
    ),
    1989: (
        "THE TURBO BAN",
        "The whole grid now runs atmospheric engines.",
        "The 3.5 L grid includes a new V10.",
    ),
}


@lru_cache(maxsize=3)
def _diagram(turbo, cylinders):
    """Draw a section of the compressor or an atmospheric inlet bank."""
    surface = pg.Surface((540, 456), pg.SRCALPHA)
    center = pg.Vector2(266, 243)

    def point(radius, angle):
        return center + pg.Vector2(cos(angle), sin(angle)) * radius

    def ring(r, colour, width=0):
        pg.draw.circle(surface, colour, center, r, width)

    outline = (68, 112, 112)
    if turbo:
        # Increasing scroll radius and a tangent discharge at the upper right.
        scroll = [point(138 + i * 0.345, (i / 200 - 0.25) * tau) for i in range(201)]
        scroll += [pg.Vector2(501, 36), pg.Vector2(501, 122), pg.Vector2(266, 122)]
        pg.draw.polygon(surface, (35, 74, 74), scroll)
        pg.draw.lines(surface, STEEL, False, scroll, 4)
        pg.draw.rect(surface, INK, (487, 22, 22, 115))
        pg.draw.rect(surface, WHITE, (487, 22, 22, 115), 4)
        for r in (153, 170, 189):
            pg.draw.lines(
                surface,
                outline,
                False,
                [point(r, -i * 0.02 - 1.57) for i in range(int((208 - r) * 5))],
                2,
            )
        ring(143, DARK)
        ring(143, WHITE, 4)
        ring(128, STEEL, 4)
        ring(114, outline, 2)
        for n in range(12):
            a = tau * n / 12
            blade = [point(37 + i * 4, a + 0.77 * (i / 21) ** 1.3) for i in range(22)]
            back = [
                point(37 + i * 4, a + 0.24 + 0.59 * (i / 21) ** 1.3) for i in range(22)
            ]
            pg.draw.polygon(surface, (74, 141, 132), blade + back[::-1])
            pg.draw.lines(surface, MINT, False, blade, 4)
            if n % 2:
                pg.draw.circle(surface, WHITE, point(135, a), 5)
        ring(42, DARK)
        ring(40, WHITE, 3)
        pg.draw.polygon(surface, GOLD, [point(28, tau * i / 6) for i in range(6)], 5)
        ring(10, GOLD)
        for a in range(0, 360, 15):
            rule(
                surface,
                *point(213, a * tau / 360),
                *point(221, a * tau / 360),
                STEEL,
                2,
            )
    else:
        # Paired banks of trumpets seen from above.
        for dx in (-86, 86):
            x = int(center.x + dx)
            pg.draw.rect(
                surface, (32, 67, 67), (x - 75, 21, 150, 414), border_radius=18
            )
            pg.draw.rect(surface, STEEL, (x - 75, 21, 150, 414), 3, border_radius=18)
            count = cylinders // 2
            for j in range(count):
                p = x, 28 + round(400 * (j + 0.5) / count)
                for radius, colour, width in (
                    (46, DARK, 0),
                    (46, WHITE, 4),
                    (39, STEEL, 5),
                    (29, MINT, 2),
                    (20, outline, 1),
                ):
                    pg.draw.circle(surface, colour, p, round(radius * 4 / count), width)
                rule(surface, x - 24, p[1], x + 24, p[1], GOLD, 4)
                pg.draw.circle(surface, GOLD, p, 6)
        for x in (69, 462):
            rule(surface, x, 25, x, 426, STEEL, 3)
            for y in range(40, 430, 47):
                rule(surface, x - 10, y, x + 10, y, STEEL, 3)
    return pg.transform.smoothscale(surface, (270, 228))


@lru_cache(maxsize=20)
def _trace(unit):
    """Four seconds of the physics model at fixed 85% revs, with a lift at 3 s."""
    rotor = TurboState(unit)
    line = []
    for i in range(481):
        if not i % 3:
            line.append((i * 2 / 3, -rotor.boost * 28))
        rotor.step(1 / 120, 0.85, float(i < 360))
    return line


class EraDesk:
    def __init__(self, career=None, year=1977, *, floor=False, suspension=None, brake_setup=None, gear_setup=None):
        self.career = career
        self.grid = career.era if career else EraGrid(year, year != BAN)
        self.floor = floor
        self.speed = 180
        self.ground = career.ground if career else FloorGrid(year, FIRST_FLOOR <= year < FLAT_BOTTOM)
        self.suspension = career.suspension if career else for_year(suspension, self.ground)
        self.brake_setup = career.brake_setup if career else brake_setup
        self.gear_setup = career.gear_setup if career else gears_for_year(gear_setup, year)
        self.locked = bool(
            career and (career.season.complete or career.season.checkpoint is not None)
        )

    @property
    def entry(self):
        return self.ground if FIRST_FLOOR <= self.grid.year <= FLAT_BOTTOM else None

    @property
    def changed(self):
        return self.career and (
            self.grid != self.career.era or self.ground != self.career.ground
            or self.suspension != self.career.suspension
            or self.brake_setup != self.career.brake_setup
            or self.gear_setup != self.career.gear_setup
        )

    def buttons(self):
        buttons = [
            ("era-back", (52, 688, 164, 42), "ESC  BACK"),
            ("engines", (597, 31, 114, 37), "Y  ENGINES"),
            ("floors", (718, 31, 176, 37), "F  GROUND EFFECT"),
        ]
        if not self.locked:
            buttons.append(("suspension", (304, 31, 87, 37), "S  SUSP."))
            buttons.append(("brake-setup", (397, 31, 96, 37), "F2 BRAKES"))
            buttons.append(("gear-setup", (499, 31, 91, 37), "F3 GEARS"))
        if not self.career:
            buttons.extend(
                (f"year-{y}", (52 + (y - DEBUT) * 91, 100, 84, 44), str(y))
                for y in range(DEBUT, BAN + 1)
            )
        law = self.grid.rules
        if self.floor:
            buttons.extend(floor_desk.buttons(self))
        elif not self.locked and not self.fixed_engine:
            if law.allowed:
                buttons.append(("induction", (746, 394, 229, 45), "T   1.5 L TURBO"))
            if not law.mandatory:
                buttons.append(
                    (
                        "atmospheric",
                        (984, 394, 237, 45),
                        f"N   {law.na_litres:.1f} L N/A",
                    )
                )
        if not self.career:
            buttons.append(("era-season", (431, 685, 194, 49), "C  CHAMPIONSHIP"))
            buttons.append(("era-quick", (638, 685, 159, 49), "3   DRY RACE"))
            buttons.append(
                ("era-weekend", (810, 680, 411, 59), "RACE WEEKEND", "ENTER")
            )
        elif not self.locked and self.changed:
            buttons.append(("era-fit", (810, 680, 411, 59), "FIT BOTH CARS", "ENTER"))
        return buttons

    @property
    def fixed_engine(self):
        from .engine_lab import lab_locked

        return self.career and (self.career.supplier or lab_locked(self.career))

    def key(self, key):
        y = self.grid.year
        if not self.career and key in (pg.K_LEFT, pg.K_RIGHT):
            y = DEBUT + (y - DEBUT + (1 if key == pg.K_RIGHT else -1)) % 13
            return f"year-{y}"
        if key in (pg.K_RETURN, pg.K_KP_ENTER):
            return "era-fit" if self.career else "era-weekend"
        return {
            pg.K_ESCAPE: "era-back",
            pg.K_y: "engines",
            pg.K_f: "floors",
            pg.K_v: "venturi",
            pg.K_b: "plain",
            pg.K_7: f"ride-0-{(self.ground.ride[0] + 1) % 3}",
            pg.K_8: f"ride-1-{(self.ground.ride[1] + 1) % 3}",
            pg.K_MINUS: "slower",
            pg.K_EQUALS: "faster",
            pg.K_t: "induction",
            pg.K_n: "atmospheric",
            pg.K_3: "era-quick",
            pg.K_c: "era-season",
        }.get(key)

    def select(self, cmd):
        if cmd.startswith("year-"):
            year = int(cmd[5:])
            law = rules(year)
            turbo = law.mandatory or (
                law.allowed and (self.grid.turbo or self.grid.year == BAN)
            )
            allowed = FIRST_FLOOR <= year < FLAT_BOTTOM
            carry = FIRST_FLOOR <= self.grid.year < FLAT_BOTTOM and allowed
            self.ground = (
                FloorGrid(year, self.ground.tunnels, self.ground.ride)
                if carry
                else FloorGrid(year, allowed)
            )
            self.grid = EraGrid(year, turbo)
            self.gear_setup = gears_for_year(self.gear_setup, year)
            self.suspension = for_year(self.suspension, self.ground)
        elif cmd in ("floors", "engines"):
            self.floor = cmd == "floors"
        elif cmd in ("induction", "atmospheric") and not self.fixed_engine:
            self.grid = EraGrid(self.grid.year, cmd == "induction")
        elif cmd in ("slower", "faster"):
            self.speed += 20 if cmd == "faster" else -20
        elif cmd.startswith("ride-"):
            _, car, trim = cmd.split("-")
            ride = list(self.ground.ride)
            ride[int(car)] = int(trim)
            self.ground = FloorGrid(self.grid.year, True, tuple(ride))
            if self.suspension and self.suspension[int(car)]:
                pair = list(self.suspension)
                tune = pair[int(car)]
                height = self.ground.floors[int(car)].height_mm
                pair[int(car)] = replace(
                    tune, front=replace(tune.front, height=height), rear=replace(tune.rear, height=height)
                )
                self.suspension = tuple(pair)
        elif cmd in ("venturi", "plain") and (cmd == "venturi") != self.ground.tunnels:
            self.ground = FloorGrid(self.grid.year, cmd == "venturi")

    def _panel(self, dst):
        grid, unit = self.grid, self.grid.engines[0]
        t = unit.turbo
        base = self.career.designs[0].hp if self.career else 440
        box = pg.Rect(52, 170, 661, 350)
        pg.draw.rect(dst, DARK, box)
        for x in range(69, 713, 20):
            rule(dst, x, 171, x, 519, GRID)
        for y in range(188, 519, 20):
            rule(dst, 53, y, 712, y, GRID)
        text(dst, "07  /  08     TEAM ENGINE", 75, 198, 15, "code", GOLD, spacing=1)
        text(
            dst,
            f"{grid.peak(0, base)} hp PEAK",
            686,
            198,
            16,
            "code",
            MINT,
            "right",
            spacing=1,
        )
        dst.blit(_diagram(bool(t), unit.cylinders), (65, 223))
        text(
            dst,
            f"{unit.litres:.1f} L   {unit.code}",
            200,
            483,
            28,
            "title",
            WHITE,
            "center",
            spacing=1,
        )
        text(dst, "TURBOCHARGED" if t else "ATMOSPHERIC", 365, 251, 36, "title", WHITE)
        text(
            dst,
            "BOOST AT 85% RPM" if t else "DIRECT RESPONSE",
            366,
            300,
            15,
            "code",
            MINT,
            spacing=1,
        )
        if t:
            text(dst, "THROTTLE", 687, 300, 15, "code", GOLD, "right")
            text(dst, f"BASE WEAR  {grid.fatigue:.0%}", 341, 198, 15, "code", STEEL)
        if t:
            for y in (327, 355, 383, 411):
                rule(dst, 365, y, 686, y, (56, 85, 85))
            pg.draw.lines(
                dst, GOLD, False, [(365, 321), (605, 321), (605, 411), (685, 411)], 2
            )
            pg.draw.aalines(
                dst, MINT, False, [(365 + x, 411 + y) for x, y in _trace(t)]
            )
            pg.draw.lines(
                dst, MINT, False, [(365 + x, 411 + y) for x, y in _trace(t)], 3
            )
            for x, label in [(365, "0 s"), (605, "LIFT"), (684, "4 s")]:
                text(
                    dst,
                    label,
                    x,
                    428,
                    13,
                    "code",
                    STEEL,
                    "left" if x == 365 else "right",
                )
            data = f"{t.boost:.2f} BAR   /   {t.lag:.2f} s LAG"
        else:
            text(dst, "No turbine to spool up.", 365, 349, 21, "strong", WHITE)
            text(dst, "Power follows the throttle.", 365, 383, 20, "body", STEEL)
            data = "NATURALLY ASPIRATED"
        rule(dst, 365, 452, 686, 452, DIM)
        text(dst, data, 365, 482, 22, "code", WHITE)
        if grid.year in NOTES:
            heading, line, detail = NOTES[grid.year]
        elif grid.year < DEBUT:
            heading, line, detail = (
                "BEFORE THE TURBO",
                "The atmospheric formula sets the pace.",
                "Turbo engines arrive in the 1977 season.",
            )
        else:
            heading, line, detail = (
                "ATMOSPHERIC ERA",
                "The turbo ban remains in force.",
                "Engine development improves your base power.",
            )
        text(
            dst, f"{grid.year}    /    {heading}", 52, 559, 33, "title", RED, max_w=652
        )
        text(dst, line, 53, 605, 21, "strong", INK, max_w=653)
        text(dst, detail, 53, 637, 20, "body", DIM, max_w=653)

    def _regulations(self, dst):
        grid = self.grid
        law = grid.rules
        text(dst, "ENGINE FORMULA", 746, 192, 30, "title", INK)
        text(
            dst,
            "GP1   /   " + str(grid.year),
            1221,
            192,
            16,
            "code",
            TEAL,
            "right",
            spacing=1,
        )
        formula = f"{law.na_litres:.1f} L N/A"
        if law.mandatory:
            formula = "1.5 L TURBO ONLY"
        elif law.allowed:
            formula += "   OR   1.5 L TURBO"
        cap = law.manifold_bar
        pressure = (
            f"{cap:.1f} BAR ABS  /  {law.boost_cap:.1f} BOOST"
            if cap
            else (
                "NO PRESSURE LIMIT"
                if law.allowed
                else "TURBO BAN"
                if grid.year >= BAN
                else "N/A ONLY"
            )
        )
        fuel = "NO REFUELLING" if not law.refuelling else "REFUELLING OPEN"
        if law.fuel_litres:
            if law.tank(grid.turbo):
                fuel = f"{law.fuel_litres} L   /   NO REFUELLING"
            else:
                fuel = "NO CAP   /   NO REFUELLING"
        for j, (label, value) in enumerate(
            (("ELIGIBLE", formula), ("PRESSURE", pressure), ("RACE FUEL", fuel))
        ):
            y = 246 + j * 52
            rule(dst, 746, y - 25, 1221, y - 25, LINE)
            text(dst, label, 747, y, 15, "code", DIM, spacing=1)
            text(dst, value, 1220, y, 18, "code", INK, "right", 355)
        for i, cmd in enumerate(("induction", "atmospheric")):
            if cmd not in {item[0] for item in self.buttons()}:
                r = pg.Rect(746 if not i else 984, 394, 229 if not i else 237, 45)
                legal = law.allowed if not i else not law.mandatory
                label = (
                    ("1.5 L TURBO" if not i else f"{law.na_litres:.1f} L N/A")
                    if legal
                    else "INELIGIBLE"
                )
                toggle(dst, r, label, False, grid.turbo == (i == 0), inactive=not legal)
        pg.draw.rect(dst, INK, (746, 466, 475, 37))
        text(dst, "CONSTRUCTOR", 761, 484, 15, "code", WHITE, spacing=1)
        text(dst, "POWER UNIT", 1204, 484, 15, "code", WHITE, "right", spacing=1)
        for i, engine in enumerate(grid.engines):
            y = 528 + 47 * i
            colour = current().colours[i]
            pg.draw.rect(dst, colour, (747, y - 12, 6, 24))
            text(dst, current().teams[i].upper(), 766, y, 17, "code", colour, max_w=202)
            data = f"{engine.litres:.1f} L {engine.code}  " + (
                "TURBO" if engine.turbo else "N/A"
            )
            if grid.contracts[i]:
                data = f"{grid.contracts[i].name.upper()}  {engine.code}" + (" TURBO" if engine.turbo else "")
            text(dst, data, 1206, y, 17, "code", INK, "right", 224)
            rule(dst, 747, y + 23, 1220, y + 23, LINE)

    def draw(self, dst, mouse):
        y = self.grid.year
        with identity(
            y,
            teams=self.career.teams if self.career else current().teams,
            paint=self.career.paint if self.career else 0,
        ):
            drawing_board(
                dst,
                "1977   /   1989" if not self.career else "TEAM OFFICE",
                "CAREER" if self.locked else "",
            )
            if self.floor:
                floor_desk.draw(dst, self)
            else:
                self._panel(dst)
                self._regulations(dst)
        rule(dst, 23, 668, 1257, 668, INK)
        if self.career:
            text(
                dst, self.career.teams[0].upper(), 53, 121, 37, "title", INK, max_w=605
            )
            status = "WEEKEND LOCKED" if self.locked else "BOTH CARS   /   NEXT WEEKEND"
            if not self.floor and self.career.supplier:
                status = f"{self.career.supplier.name.upper()}   /   CONTRACT TO END OF {y}"
            text(dst, status, 1221, 122, 18, "code", TEAL, "right", spacing=1)
            tip = (
                "Finish the current event to change equipment."
                if self.locked
                else (
                    "Fitted to both cars."
                    if not self.changed
                    else "Preview only. Press Enter to confirm."
                )
            )
        else:
            tip = "LEFT / RIGHT  Year"
        text(dst, tip, 240, 709, 16, "code", DIM, max_w=540)
        hover = False
        for cmd, box, label, *side in self.buttons():
            hot = pg.Rect(box).collidepoint(mouse)
            hover |= hot
            if cmd.startswith(("year-", "ride-")) or cmd in (
                "induction", "atmospheric", "floors", "engines", "plain", "venturi"
            ):
                selected = cmd in (
                    f"year-{y}",
                    "floors" if self.floor else "engines",
                    "induction" if self.grid.turbo else "atmospheric",
                    "venturi" if self.ground.tunnels else "plain",
                    *(
                        f"ride-{i}-{self.ground.ride[i]}" for i in range(2)
                        if not self.suspension or not self.suspension[i]
                    ),
                )
                toggle(dst, pg.Rect(box), label, hot, selected)
            else:
                button(dst, box, label, hot, bool(side), *side)
        return hover
