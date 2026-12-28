"""A draft strategy sheet. A cancelled edit never changes a live car."""

from dataclasses import replace

import pygame as pg

from . import pressure_trim, rubber_desk, set_plan, workshop
from .damage import CORNERS, repair_time
from .draw import (
    DARK,
    DIM,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    rule,
    text,
)
from .garage import button
from .identity import current
from .pressure import cold_psi, setup_name, wear_factor
from .stint import (
    BOOST_LIMIT,
    CAPACITY,
    LIFE,
    MIX,
    PRESSURE,
    TYRES,
    WET,
    burn_rate,
    race_fuel,
    tyre_wear_factor,
)
from .strategy import (
    ENTRY,
    EXIT,
    MAX_STOPS,
    Stop,
    load_for,
    one_tank,
    plan,
    service_time,
    weather_plan,
)
from .tread_desk import worst

RUBBER = ((56, 83, 103), (177, 98, 17), (170, 50, 35), (24, 95, 155))
CODES = ("H", "S", "SS", "W")
HINTS = {
    "pressure-0": "Low pressure increases grip but works both shoulders harder.",
    "pressure-1": "Standard pressure balances grip and tyre life.",
    "pressure-2": "High pressure runs cooler overall but concentrates wear in the middle.",
    "tyre-3": "Wet tread clears standing water. It overheats and wears quickly in the dry.",
    "preset-3": "Estimate stops for the forecast. Watch the actual water levels during the race.",
    "tyre-4": "Keep the current tyres with all wear, damage and heat.",
    "mix-0": "Lean saves fuel and runs cooler with less power.",
    "mix-1": "Standard balances power and fuel consumption.",
    "mix-2": "Rich adds power, heat and fuel consumption.",
    "add": "Split the longest stint. Adjust the stop lap on the right.",
    "fill": "Set fuel for Normal pace with a reserve, up to 30 laps.",
    "now": "Move the next stop to this lap or add one if none is planned.",
    "stay": "Remove all remaining stops for this car.",
    "store": "Inspect a set or choose an exact set for the highlighted stint.",
}


def badge(dst, centre, compound, radius=15):
    x, y = centre
    pg.draw.circle(dst, DARK, centre, radius)
    pg.draw.circle(dst, RUBBER[compound], centre, radius - 2)
    text(dst, CODES[compound], x, y, 14, "code", WHITE, "center")


def _pick(dst, r, label, hover, chosen=False):
    col = TEAL if chosen else INK if hover else PAPER
    pg.draw.rect(dst, col, r)
    pg.draw.rect(dst, INK, r, 1)
    text(
        dst,
        label,
        *r.center,
        16,
        "code",
        WHITE if chosen or hover else INK,
        "center",
        r.w - 8,
    )


class StrategySheet:
    def __init__(self, desk, car=0):
        self.desk = desk
        self.workshop = False
        self.engine_work = False
        self.hydraulic_work = False
        self.gp = desk.gp
        self.allocation = self.gp.allocation if self.gp else (
            desk.weekend.allocation.copy() if hasattr(desk, "weekend") else None
        )
        self.forecast = desk.forecast
        self.laps = desk.laps
        self.i = car
        self.j = 0
        self.trim_wheel = 0
        self.era = getattr(self.gp or desk, "era", None)
        self.allowance = race_fuel(self.era, self.laps, self.turbo)
        if self.gp:
            self.mixes = [s.mixture for s in self.gp.stints[:2]]
            if self.gp.period_timing:
                for i, row in enumerate(self.gp.period_timing.pending):
                    self.mixes[i] = row.get("mix", self.mixes[i])
            self.original_mixes = self.mixes[:]
            self.rows = []
            for i, s in enumerate(self.gp.stints[:2]):
                current = Stop(self.gp.race.timers[i].laps, s.compound, s.fuel, s.setup)
                self.rows.append([current] + [replace(row) for row in self.gp.pits.plans[i]])
            self.j = int(len(self.rows[car]) > 1)
        else:
            self.mixes = desk.mixes[:]
            self.rows = [
                one_tank(rows) if self.allowance else [replace(row) for row in rows]
                for rows in desk.plans
            ]
        self.message = ""

    @property
    def stops(self):
        return self.rows[self.i]

    @property
    def selected(self):
        return self.stops[self.j]

    @property
    def can_trim(self):
        return not self.workshop and not (self.gp and self.j == 0) and self.selected.compound is not None

    def pressure_key(self, key):
        if self.can_trim:
            return pressure_trim.key(key, self.i, self.trim_wheel)

    @property
    def turbo(self):
        if self.era:
            return self.era.engines[0].turbo
        if self.gp:
            unit = self.gp.cars[self.i].turbo
            return unit.spec if unit else None
        engine = getattr(self.desk, "team_engine", None)
        return engine.turbo if engine else None

    @property
    def spec_fuel(self):
        if self.gp:
            return self.gp.stints[self.i].spec_fuel
        pool = getattr(self.desk, "engines", None)
        return pool.current(self.i).tune.fuel_at(pool.trims[self.i][0]) if pool else 1.0

    def _burn(self, j):
        mixture = self.mixes[self.i]
        scale = (self.allowance.scale if self.allowance else 1.0) * self.spec_fuel
        if self.gp and j == 0:
            stint = self.gp.stints[self.i]
            if (self.turbo or self.allowance) and stint.mixture == mixture:
                return stint.burn
            return burn_rate(self.gp.pace[self.i], mixture, self.turbo) * scale
        return burn_rate(1, mixture, self.turbo) * scale

    def save(self):
        if self.allocation:
            for i, rows in enumerate(self.rows):
                if not self.available(i):
                    continue
                start = 1 if self.gp else 0
                try:
                    set_plan.validate(self.allocation, i, rows[start:], self.laps)
                except ValueError as error:
                    self.i, self.workshop, self.engine_work = i, False, False
                    self.j = next((
                        j for j, tyre in enumerate(self.projected())
                        if j >= start and rows[j].compound is not None and tyre is None
                    ), start)
                    self.message = str(error)
                    return False
        if self.gp:
            pits = self.gp.pits
            for i in range(2):
                if self.available(i):
                    if self.rows[i][1:] != pits.plans[i]:
                        pits.schedule(i, self.rows[i][1:])
                    if self.mixes[i] != self.original_mixes[i]:
                        self.gp.set_mix(i, self.mixes[i], report=True)
        else:
            self.desk.plans, self.desk.mixes = self.rows, self.mixes
            if self.allocation:
                self.desk.weekend.allocation = self.allocation
        return True

    def projected(self):
        if self.allocation is None:
            return [None] * len(self.stops)
        if self.gp:
            actual = self.allocation.current(self.i, self.gp.stints[self.i])
            return [actual, *set_plan.project(self.allocation, self.i, self.stops[1:], self.laps)]
        return set_plan.project(self.allocation, self.i, self.stops, self.laps)

    def _fit_preset(self):
        """Fill a suggested dry plan from stock before the player starts editing."""
        if self.allocation is None:
            return
        choices = self.projected()
        booked = {tyre.code for tyre in choices if tyre}
        for j, (row, chosen) in enumerate(zip(self.stops, choices)):
            if chosen or row.set_id or row.compound in (None, WET):
                continue
            for compound in (1, 0, 2):
                tyre = self.allocation.choose(
                    self.i, compound, "race", exclude=booked, laps=self.span(j)
                )
                if tyre:
                    row.compound = compound
                    booked.add(tyre.code)
                    self.message = "Preset adjusted to available sets. Check the compounds before applying."
                    break

    def available(self, i):
        return self.gp is None or (i in self.gp.race.active and not self.gp.pits.visits[i])

    def span(self, j):
        return (self.stops[j + 1].lap if j + 1 < len(self.stops) else self.laps) - self.stops[j].lap

    def _insert(self, now):
        rows = self.stops
        if now:
            lap = rows[0].lap + 1
            if len(rows) > 1 and rows[1].lap == lap:
                self.j = 1
                self.message = "Already due this lap. Choose the work and apply."
                return
            if len(rows) > 1:
                rows[1].lap = lap
                self.j = 1
                self.message = "Next stop moved to this lap. Check the work and apply."
                return
            j = 0
        else:
            j = max(range(len(rows)), key=self.span)
            lap = rows[j].lap + self.span(j) // 2
        if self.span(j) < 2 or len(rows) > MAX_STOPS:
            self.message = "No room for another stop."
            return
        duration = rows[j].lap + self.span(j) - lap
        tyre = 2 if duration <= 10 else 1 if duration <= 20 else 0
        if self.gp and now and self.gp.weather.wet:
            tyre = WET
        fuel = 0 if self.allowance else load_for(duration, self.mixes[self.i], self.turbo)
        rows.insert(j + 1, Stop(lap, tyre, fuel))
        self.j = j + 1
        if now:
            self.message = "Box at the next crossing. Apply to confirm."

    def action(self, cmd):
        self.message = ""
        if self.allowance and (cmd == "fill" or cmd.startswith("fuel-")):
            self.message = "No refuelling. Use Lean to stretch the starting load."
            return
        if cmd == "repairs" and self.gp and self.desk.reliability != "off":
            self.workshop = not self.workshop
            self.engine_work = self.hydraulic_work = False
            if self.workshop and not self.j and len(self.stops) > 1:
                self.j = 1
        elif cmd == "hydraulic-work" and self.workshop:
            self.hydraulic_work = not self.hydraulic_work
            self.engine_work = False
        elif cmd == "engine-work":
            if self.workshop:
                self.engine_work = not self.engine_work
                self.hydraulic_work = False
        elif cmd == "fix-now" and self.workshop:
            workshop.repair_now(self)
        elif cmd.startswith("repair-") and self.workshop:
            workshop.order(self, int(cmd.removeprefix("repair-")))
            if self.selected.compound is None:
                self.selected.set_id = None
        elif cmd == "add" or cmd == "now":
            self._insert(cmd == "now")
        elif cmd == "remove" and self.j:
            self.stops.pop(self.j)
            self.j = max(0, self.j - 1)
        elif cmd == "stay":
            del self.stops[1:]
            self.j = 0
        elif cmd == "fill":
            for j, row in enumerate(self.stops):
                if not (self.gp and j == 0):
                    row.fuel = load_for(self.span(j), self.mixes[self.i], self.turbo, spec_fuel=self.spec_fuel)
            self.message = "Fuel targets sized for Normal pace with a reserve."
        elif cmd.startswith("psi-"):
            _, driver, wheel, action = cmd.split("-")
            if self.can_trim and int(driver) == self.i:
                self.trim_wheel = int(wheel)
                self.selected.setup = pressure_trim.adjust(self.selected.setup, self.trim_wheel, action)
        elif "-" in cmd:
            op, k = cmd.split("-")
            k = int(k)
            if op == "car":
                self.i = k
                self.j = int(self.gp is not None and len(self.stops) > 1)
            elif op == "pick":
                self.j = k
            elif op == "preset":
                rows = (
                    weather_plan(self.laps, self.forecast, self.i, self.turbo)
                    if k == 3 else plan(self.laps, k, self.turbo)
                )
                self.rows[self.i] = one_tank(rows) if self.allowance else rows
                self.j = 0
                self._fit_preset()
            elif op == "mix":
                self.mixes[self.i] = k
            elif op == "lap":
                lo = self.stops[self.j - 1].lap + 1
                hi = self.selected.lap + self.span(self.j) - 1
                delta = (-5, -1, 1, 5)[k]
                self.selected.lap = max(lo, min(hi, self.selected.lap + delta))
            elif op == "fuel":
                delta = (-5, -1, 1, 5)[k]
                self.selected.fuel = max(0 if self.j else 1, min(CAPACITY, self.selected.fuel + delta))
            elif op == "tyre":
                self.selected.compound = None if k == 4 else k
                self.selected.set_id = None
            elif op == "pressure" and self.can_trim:
                self.selected.setup = k

    def buttons(self):
        if self.workshop:
            return workshop.controls(self)
        controls = [
            ("store", (1060, 101, 162, 44), "TYRE STORE  I"),
            ("discard", (785, 611, 139, 59), "CANCEL"),
            ("commit", (936, 611, 286, 59), "APPLY PLAN", "ENTER"),
        ]
        if not self.allowance and (not self.gp or len(self.stops) > 1):
            controls.append(("fill", (505, 562, 217, 41), "SIZE FUEL LOADS"))
        for i in range(2):
            if self.available(i):
                controls.append((f"car-{i}", (51 + i * 341, 101, 330, 51), current().field[i].name))
        if self.gp:
            if self.desk.reliability != "off":
                cost = repair_time(self.selected.repairs)
                controls.append(
                    (
                        "repairs",
                        (505, 173, 217, 43),
                        f"REPAIRS  +{cost}s   H" if cost else "CAR & REPAIRS   H",
                    )
                )
            if self.stops[0].lap + 1 < self.laps:
                controls.append(("now", (51, 173, 218, 43), "BOX THIS LAP"))
            if len(self.stops) > 1:
                controls.append(("stay", (280, 173, 219, 43), "CANCEL STOPS"))
        else:
            for k, word in enumerate(("ENDURANCE", "BALANCED", "ATTACK", "FORECAST")):
                controls.append((f"preset-{k}", (51 + 170 * k, 173, 161, 43), word))
        for j in range(len(self.stops)):
            controls.append((f"pick-{j}", (51, 317 + j * 46, 671, 43), ""))
        if len(self.stops) <= MAX_STOPS and self.span(max(range(len(self.stops)), key=self.span)) > 1:
            controls.append(("add", (51, 562, 217, 41), "+ ADD STOP"))
        if self.j:
            controls.append(("remove", (278, 562, 217, 41), "REMOVE STOP"))
        for k in range(3):
            controls.append((f"mix-{k}", (785 + k * 148, 536, 141, 40), MIX[k].upper()))
        if not (self.gp and self.j == 0):
            for k in range(5 if self.j else 4):
                controls.append(
                    (
                        f"tyre-{k}",
                        (785 + k * 89, 248, 82, 35),
                        (TYRES + ("Keep",))[k].upper(),
                    )
                )
            if self.can_trim:
                for k in range(3):
                    controls.append(
                        (
                            f"pressure-{k}",
                            (785 + k * 148, 316, 141, 35),
                            PRESSURE[k].upper(),
                        )
                    )
                controls.extend(pressure_trim.buttons(785, 356, self.i))
            for k, label in enumerate(("-5", "-1", "+1", "+5")):
                x = 785 + (0, 75, 296, 371)[k]
                if self.j:
                    controls.append((f"lap-{k}", (x, 177, 66, 39), label))
                if not self.allowance:
                    controls.append((f"fuel-{k}", (x, 430, 66, 40), label))
        return controls

    def preview(self, projected=None):
        # Compute the actual refill, including carried fuel and keep-tyre stops.
        projected = self.projected() if projected is None else projected
        carry = loss = wear = 0.0
        fitted = None
        rubber = self.stops[0].compound
        pressure = self.stops[0].setup
        risk = []
        values = []
        for j, row in enumerate(self.stops):
            length = self.span(j)
            cost = 0.0
            if j:
                added = max(0, row.fuel - max(0, carry))
                extra = repair_time(row.repairs)
                labour = service_time(row.compound, added) + extra
                if hasattr(self.desk, "crew"):
                    from .mechanics import current, tasks

                    crew = current(self.desk)
                    work = tasks(row.compound, added, extra)
                    wet = self.gp.weather.wet if self.gp else self.forecast.wet_start
                    labour = crew.estimate(crew.mode, labour, work, wet)[0]
                cost = ENTRY + EXIT + labour
                if row.compound is None and not added and not row.repairs:
                    risk.append(f"Stop {j} may cost time without servicing the car.")
                loss += cost
            if not j or not self.allowance:
                carry = max(carry, row.fuel)
            if row.compound is not None:
                fitted = None
                rubber, wear = row.compound, 0.0
                pressure = row.setup
                if self.allocation and not (self.gp and j == 0):
                    if projected[j] is None:
                        risk.append(f"Stint {j + 1} needs another set. Change tyres in the store.")
                    else:
                        wear = projected[j].tread.peak
            if self.gp and j == 0:
                length = max(0, length - 1 + self.gp.pits.to_line(self.i))
                fitted = self.gp.stints[self.i]
                wear = fitted.tread.peak
            carry -= length * self._burn(j)
            t0 = self.gp.race.elapsed if self.gp else 0
            seconds = self.forecast.lap_seconds
            offset = 0 if not j else (self.gp.pits.need(self.i, row.lap) if self.gp else row.lap)
            water = self.forecast.expected_water(t0 + seconds * (offset + length / 2))
            if j == 0 and self.gp:
                water = (self.gp.weather.water + water) * 0.5
            if fitted:
                # A fuel-only stop keeps the limiting section and its observed wear rate.
                rate = (1 - fitted.tread.peak) / fitted.life if fitted.life else 1.0
                wear += length * rate * tyre_wear_factor(rubber, water) / tyre_wear_factor(rubber, fitted.water)
            else:
                wear += (
                    length / LIFE[rubber] * wear_factor(pressure) * tyre_wear_factor(rubber, water)
                )
            if j == 0 and not self.gp and self.forecast.wet_start and rubber != WET:
                risk.append("Wet grid. Slicks can aquaplane in standing water.")
            if rubber == WET and not self.forecast.bands:
                risk.append("Dry forecast. Wet tyres will overheat and wear quickly.")
            if carry < -0.01 and not self.allowance:
                risk.append(f"Stint {j + 1} short by {-carry:.1f} fuel laps")
            if wear > 1.0001:
                risk.append(
                    "The most worn section may run out before the next tyre change."
                    if fitted else f"Stint {j + 1} exceeds nominal tyre life"
                )
            values.append((rubber, carry, cost))
        if self.allowance and carry < -0.01:
            shortage = self.allowance.label(-carry)
            risk.insert(0, f"Short by {shortage} at the finish. Use Lean or reduce pace.")
        if (
            self.gp
            and (self.gp.health[self.i].puncture or self.gp.pits.tyre_stop(self.i))
            and (
                len(self.stops) < 2
                or self.stops[1].lap != self.gp.pits.next_lap(self.i)
                or self.stops[1].compound is None
            )
        ):
            if self.gp.health[self.i].puncture:
                risk.insert(0, "Puncture. Fit fresh tyres this lap.")
            else:
                corner, label, _ = rubber_desk.issue(self.gp, self.i)
                risk.insert(0, f"Severe {corner} {label.lower()}. Fit fresh tyres this lap.")
        mate = {s.lap for s in self.rows[1 - self.i][1:]}
        if any(s.lap in mate for s in self.stops[1:]):
            risk.append("Shared crew. Same-lap calls can cause a queue.")
        return values, loss, risk

    def draw(self, dst, mouse):
        if self.workshop:
            return workshop.draw(dst, mouse, self)
        drawing_board(
            dst, "PAUSED" if self.gp else "PRE-RACE", f"PIT STRATEGY   /   {current().teams[0].upper()}"
        )
        outlook = self.forecast.outlook()
        if self.gp:
            w = self.gp.weather
            outlook = (
                f"ROAD {w.water:.0%}   /   "
                + ("WETS" if w.wet else "SLICKS")
                + "   /   "
                + self.forecast.outlook(self.gp.race.elapsed)
            )
        text(dst, outlook.upper(), 1220, 722, 15, "code", RUBBER[WET], "right", 450)
        rule(dst, 753, 79, 753, 698, INK)
        rule(dst, 23, 698, 1255, 698, INK)
        projected = self.projected()
        values, loss, risk = self.preview(projected)
        rows = self.stops
        # Each block spans the distance covered on that set.
        for j, row in enumerate(rows):
            left = 51 + round(671 * row.lap / self.laps)
            right = 51 + round(671 * (row.lap + self.span(j)) / self.laps)
            if j == 0 and row.lap:
                pg.draw.rect(dst, LINE, (51, 237, left - 51, 33))
            pg.draw.rect(dst, RUBBER[values[j][0]], (left, 237, right - left - 1, 33))
            if right - left > 36:
                text(
                    dst,
                    f"{CODES[values[j][0]]}  {self.span(j)}L",
                    (left + right) // 2,
                    253,
                    16,
                    "code",
                    WHITE,
                    "center",
                    right - left - 10,
                )
        # Rainfall is shown on the same lap scale as the planned stints.
        for p in range(112):
            pos = (p + 0.5) * self.laps / 112
            offset = pos - rows[0].lap
            base = self.gp.race.elapsed if self.gp else 0
            rain = self.forecast.intensity(base + offset * self.forecast.lap_seconds)
            if rain > 0 and offset >= 0:
                pg.draw.rect(dst, RUBBER[WET], (51 + 6 * p, 282 - 9 * rain, 4, 9 * rain))
        for x, heading in [
            (63, "ACTION"),
            (207, "TYRE SET"),
            (395, "PRESSURE"),
            (520, "FUEL LEFT" if self.allowance else "FUEL TO"),
            (647, "LAPS"),
        ]:
            text(dst, heading, x, 296, 14, "code", DIM, spacing=1)
        for j, row in enumerate(rows):
            y = 338 + j * 46
            selected = j == self.j
            pg.draw.rect(dst, (216, 230, 214) if selected else PAPER, (51, y - 21, 671, 43))
            rule(dst, 51, y + 21, 722, y + 21, LINE)
            if selected:
                pg.draw.rect(dst, TEAL, (51, y - 21, 5, 43))
            name = ("ON CAR" if self.gp else "GRID") if j == 0 else f"PIT LAP {row.lap}"
            if row.repairs:
                name += " +"
            text(dst, name, 65, y, 17, "code", TEAL if selected else INK)
            tyre = values[j][0]
            badge(dst, (222, y), tyre)
            if row.compound is None:
                text(dst, "Keep", 249, y, 18, "strong", INK)
            elif projected[j]:
                chosen = projected[j]
                auto = not row.set_id and not (self.gp and j == 0)
                text(dst, chosen.code, 249, y, 18, "code", INK)
                detail = f"{chosen.life:.0%}" if chosen.age else "NEW"
                text(dst, ("AUTO " if auto else "") + detail, 298, y, 14, "code", TEAL, max_w=84)
            else:
                text(dst, "NO SET" if self.allocation else TYRES[tyre], 249, y, 17, "strong", RED)
            text(
                dst,
                setup_name(row.setup) if row.compound is not None else "Keep",
                395,
                y,
                16,
                "code",
                INK,
            )
            fuel = f"{row.fuel:g}" if j or not self.gp else f"{row.fuel:.1f}"
            if self.allowance:
                fuel = self.allowance.label(values[j][1])
            text(
                dst,
                fuel,
                550,
                y,
                18,
                "code",
                RED if values[j][1] < -0.01 else INK,
                "center",
            )
            text(dst, self.span(j), 664, y, 18, "code", INK, "center")
        distance = f"{self.laps} LAP" + ("S" if self.laps != 1 else "")
        nstops = f"{len(rows) - 1} STOP" + ("S" if len(rows) != 2 else "")
        text(
            dst,
            f"{distance}    /    {nstops}    /    EST. PIT LOSS  {loss:.1f}s",
            51,
            632,
            17,
            "code",
            INK,
            spacing=1,
            max_w=668,
        )
        tip = "Select a row to change its setup. Fuel is measured in laps."
        if self.allowance:
            tip = "No refuelling. Fuel left projects the tank at the end of each stint."
        note = risk[0] if risk else self.message or tip
        text(dst, note, 51, 670, 18, "strong", RED if risk else TEAL, max_w=668)
        title = (
            ("CURRENT STINT" if self.gp else "STARTING SETUP")
            if not self.j
            else f"PIT STOP {self.j:02}"
        )
        text(dst, title, 785, 124, 35, "title", INK, max_w=258)
        if self.j:
            text(dst, f"+{values[self.j][2]:.1f}s", 1043, 124, 18, "code", RED, "right")
            text(dst, "BOX AT END OF LAP", 785, 161, 14, "code", DIM, spacing=1)
            text(dst, f"{self.selected.lap:02}", 1004, 196, 25, "title", INK, "center")
        else:
            text(
                dst,
                (rubber_desk.advice(self.gp, self.i) or "Most worn    /    " + worst(self.gp.stints[self.i]))
                if self.gp else "Fitted before the start.",
                785,
                195,
                19,
                "strong",
                DIM,
                max_w=436,
            )
        if not self.j and self.gp:
            s = self.gp.stints[self.i]
            readings = "   ".join(f"{wheel} {psi:.1f}" for wheel, psi in zip(CORNERS, s.pressure.psi))
            text(dst, f"LIVE PSI   {readings}", 785, 160, 16, "code", TEAL, max_w=436)
            fuel = self.allowance.label(s.fuel) if self.allowance else f"{s.fuel:.1f} laps"
            flat = self.gp.cars[self.i].puncture
            life = f"{flat} puncture" if flat else f"{s.life:.1f} laps left"
            for k, (key, val) in enumerate(
                (
                    (
                        "ON CAR",
                        f"{TYRES[s.compound]}    /    {100 * (1 - s.wear):.0f}% left",
                    ),
                    (
                        "AVG TEMPERATURE  /  LIMITING LIFE",
                        f"{s.temp:.0f} C    /    {life}",
                    ),
                    (
                        "FUEL IN TANK   /   NO REFUELLING" if self.allowance else "FUEL IN TANK",
                        f"{fuel}    /    {s.fuel / self._burn(0):.1f} laps range",
                    ),
                )
            ):
                text(dst, key, 785, 243 + 86 * k, 15, "code", DIM, spacing=1)
                text(dst, val, 785, 280 + 86 * k, 23, "strong", INK, max_w=436)
        else:
            text(
                dst,
                "TYRE LIFE   /   H 25   S 20   SS 10   W 22",
                785,
                233,
                14,
                "code",
                DIM,
                spacing=1,
            )
            if self.can_trim:
                name = setup_name(self.selected.setup).upper()
                text(dst, f"COLD PSI  /  {name}", 785, 300, 14, "code", DIM, spacing=1)
                text(dst, "LEFT / RIGHT   - / +", 1222, 300, 14, "code", TEAL, "right")
            else:
                text(
                    dst,
                    "Keep the current tyres and pressures.",
                    785,
                    364,
                    18,
                    "strong",
                    DIM,
                )
            unit = "LAP" if self.selected.fuel == 1 else "LAPS"
            title = "REFUEL TO   /   0 LEAVES FUEL UNCHANGED" if self.j else "START FUEL   /   30 LAP TANK"
            quantity = f"{self.selected.fuel:g} {unit}"
            if self.allowance:
                title = f"{self.era.year}   /   NO REFUELLING"
                quantity = (
                    "TYRES & REPAIRS ONLY" if self.j
                    else f"START WITH {self.allowance.label(CAPACITY)}"
                )
            text(
                dst,
                title,
                785,
                413,
                14,
                "code",
                DIM,
                spacing=1,
            )
            text(
                dst,
                quantity,
                1004,
                450,
                22,
                "title",
                INK,
                "center",
            )
        mixture = "MIXTURE   /   ALL STINTS"
        if self.turbo:
            target = self.turbo.boost * BOOST_LIMIT[self.mixes[self.i]]
            mixture = f"MIXTURE   /   {target:.2f} BAR"
        if self.allowance:
            mixture += f"   /   {self.allowance.label(self._burn(self.j))} PER LAP"
        elif self.turbo:
            mixture += f"   /   {self._burn(self.j):.2f} UNITS/LAP"
        text(dst, mixture, 785, 518, 14, "code", DIM, spacing=1, max_w=435)
        hint = "ESC  Cancel      1 / 2  Switch driver      ENTER  Apply both plans"

        pointer = False
        for cmd, rect, label, *side in self.buttons():
            r = pg.Rect(rect)
            hover = r.collidepoint(mouse)
            pointer |= hover
            if hover:
                hint = HINTS.get(cmd, hint)
                if self.allowance and cmd == "tyre-4":
                    hint = "Keep the current set for a repair stop."
            if cmd.startswith("psi-"):
                wheel = int(cmd.split("-")[2])
                psi = cold_psi(self.selected.setup)[wheel]
                pressure_trim.draw(dst, r, label, hover, self.trim_wheel == wheel, psi)
                if hover:
                    hint = "Adjust cold pressure in 0.5 PSI steps. Changes apply to this set only."
            elif cmd.startswith("car-"):
                index = int(cmd[-1])
                _pick(dst, r, f"0{7 + index}    {label.upper()}", hover, index == self.i)
            elif cmd.startswith("pick-"):
                if hover:
                    pg.draw.rect(dst, TEAL, r, 1)
            elif side:
                button(dst, r, label, hover, True, *side)
            else:
                selected = cmd in (
                    f"tyre-{4 if self.selected.compound is None else self.selected.compound}",
                    f"pressure-{self.selected.setup}",
                    f"mix-{self.mixes[self.i]}",
                )
                _pick(dst, r, label, hover, selected)
        text(dst, hint, 51, 722, 17, "code", INK, max_w=700)
        return pointer
