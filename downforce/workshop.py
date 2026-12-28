"""Paused, per-car inspection and work orders. All changes share the pit draft."""

import math

import pygame as pg

from .car_art import draw_car
from .damage import (
    CHARGING_JOBS,
    ENGINE_JOBS,
    FUEL_PUMP,
    HYDRAULIC_JOBS,
    IGNITION_JOBS,
    PARTS,
    REPAIR_TIME,
    SERVICE_PARTS,
    STEERING_JOBS,
    WING_JOBS,
    fitted_wings,
    repair_time,
)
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
)
from .garage import button
from .identity import current
from .internals import CRITICAL, WARN
from .production import CODES, service_laps
from .stint import TYRES, WET
from .strategy import MAX_STOPS, Stop

# Keep the original workshop button numbers stable on both pages.
JOBS = (*PARTS, None, "Gearbox", "Driveshaft", "Differential", "Radiator", "Oil", "Pump")
ENGINE_WORK = ENGINE_JOBS + IGNITION_JOBS
ALL_JOBS = JOBS + ENGINE_WORK + (FUEL_PUMP,) + CHARGING_JOBS + HYDRAULIC_JOBS + STEERING_JOBS + WING_JOBS
NAMES = ("Engine", "Clutch", "Brakes", "Front suspension", "Rear suspension", "Tyres",
         "Gearbox", "Driveshaft", "Differential", "Radiator", "Oil & seals", "Oil pump")
TIPS = (
    "A rebuild replaces all internal jobs at this stop. Select Oil to refill the tank.",
    "Fit fresh clutch plates and cool the assembly. Other parts keep their wear.",
    "Damaged brakes increase stopping distances. Back off early.",
    "A bent front assembly costs grip when turning into a corner.",
    "Rear damage reduces stability under acceleration.",
    "A puncture needs fresh tyres. Select Tyres & Fuel to change compound.",
    "Replace the gear cluster to restore lost ratios and remove tooth damage.",
    "Replace a strained rear driveshaft before it breaks.",
    "Replace the differential. Excessive locking under load increases wear.",
    "Clear debris, repair the radiator and refill the coolant. Engine wear remains.",
    "Reseal leaks and refill the tank. A worn pump or damaged bearings need separate work.",
    "Fit a new pressure pump. Select Oil as well if the circuit is leaking or running low.",
    "Fit new pistons. Check the rings separately before returning to full power.",
    "Renew the piston rings to restore sealing. Piston wear remains.",
    "Replace the connecting rods. Check the crankshaft and bearings for wear.",
    "Replace the crankshaft. Worn bearings need a separate job.",
    "Replace the valves. Ease the pace to limit further strain.",
    "Renew the head gasket. Check the radiator and coolant before pushing again.",
    "Renew the bearings. Low oil pressure may still require Oil or Pump service.",
    "Fit fresh plugs of the current grade. Piston damage stays with the engine.",
    "Renew the coil, distributor and leads. Worn plugs need separate service.",
    "Replace both fuel pumps. This leaves the tank level and the oil pump untouched.",
    "Fit a fully charged battery of the same size. The charging fault will remain.",
    "Renew the alternator, drive belt, regulator and wiring. Battery charge is unchanged.",
    "Flush and refill the circuits. Damaged lines still leak.",
    "Replace damaged lines and seals, then bleed and refill the circuits.",
    "Replace the pump and accumulator, refill and reconnect. A leaking line needs separate work.",
    "Renew the rack, pinion and tie rods. The ratio and steering servo stay fitted.",
    "Replace the steering servo. Supply pressure and linkage damage need separate work.",
    "Fit a fresh front wing at the current trim.",
    "Fit a fresh rear wing at the current trim.",
)
MINT = (147, 235, 187)
ORANGE = (255, 137, 97)


def _has_time(editor):
    return editor.gp.race.winner is None and editor.stops[0].lap + 1 < editor.laps


def _service_parts(selected):
    if selected.intersection(HYDRAULIC_JOBS[1:]):
        selected.discard(HYDRAULIC_JOBS[0])
    if "Engine" in selected:
        selected.difference_update(ENGINE_WORK)
    return tuple(p for p in SERVICE_PARTS if p in selected)


def order(editor, k):
    if ALL_JOBS[k] in WING_JOBS and ALL_JOBS[k] not in fitted_wings(editor.gp.cars[editor.i].wing):
        return
    if ALL_JOBS[k] == STEERING_JOBS[1] and not editor.gp.cars[editor.i].rack.powered:
        return
    if ALL_JOBS[k] == HYDRAULIC_JOBS[2] and not editor.gp.cars[editor.i].hydraulics.powered:
        return
    if not _has_time(editor):
        return
    if not editor.j:
        # No scheduled stop. Create a repair-only visit without silently
        # replacing tyres, draining the tank or changing a later stint.
        editor.stops.insert(1, Stop(editor.stops[0].lap + 1, None, 0))
        editor.j = 1
    row = editor.selected
    if k == 5:
        if row.compound is None:
            row.compound = (
                WET
                if editor.gp.weather.wet
                else (1 if editor.stops[0].compound == WET else editor.stops[0].compound)
            )
            row.setup = editor.stops[0].setup
        else:
            row.compound = None
    else:
        selected = set(row.repairs)
        selected.symmetric_difference_update([ALL_JOBS[k]])
        row.repairs = _service_parts(selected)
    if not row.repairs and row.compound is None and not row.fuel:
        editor.stops.pop(editor.j)
        editor.j = min(editor.j, len(editor.stops) - 1)


def repair_now(editor):
    """Move just the repair work. Preserve any later tyre and fuel windows."""
    lap = editor.stops[0].lap + 1
    row = editor.selected
    work = row.repairs
    if not work or row.lap <= lap:
        return
    if (
        editor.stops[1].lap > lap
        and len(editor.stops) > MAX_STOPS
        and (row.compound is not None or row.fuel)
    ):
        return
    row.repairs = ()
    if row.compound is None and not row.fuel:
        editor.stops.pop(editor.j)
    if len(editor.stops) == 1 or editor.stops[1].lap > lap:
        editor.stops.insert(1, Stop(lap, None, 0))
    editor.j = 1
    editor.selected.repairs = _service_parts(set(work).union(editor.selected.repairs))


def _lines(editor):
    """Share the row positions between drawing and hit testing."""
    if editor.hydraulic_work:
        car = editor.gp.cars[editor.i]
        jobs = HYDRAULIC_JOBS if car.hydraulics.powered else HYDRAULIC_JOBS[:2]
        jobs += STEERING_JOBS if car.rack.powered else STEERING_JOBS[:1]
        height = 212 // len(jobs)
        for n, part in enumerate(jobs):
            yield ALL_JOBS.index(part), 122 + height * n, height - 1
        return
    if editor.engine_work:
        # Keep the full rebuild available below the individual jobs.
        keys = (*range(len(JOBS), len(JOBS) + len(ENGINE_WORK)), 0, *(ALL_JOBS.index(p) for p in CHARGING_JOBS))
    else:
        wings = fitted_wings(editor.gp.cars[editor.i].wing)
        keys = (*range(len(JOBS)), ALL_JOBS.index(FUEL_PUMP), *(ALL_JOBS.index(p) for p in wings))
    height = (360 if editor.engine_work else 390) // len(keys)
    for n, key in enumerate(keys):
        yield key, 122 + n * height, height


def controls(editor):
    items = [
        ("discard", (50, 619, 148, 54), "CANCEL"),
        ("repairs", (208, 619, 120, 54), "TYRES  H"),
        ("hydraulic-work", (338, 619, 127, 54), "ALL PARTS" if editor.hydraulic_work else "HYD / RACK"),
        ("engine-work", (711, 619, 194, 54), "ALL PARTS   E" if editor.engine_work else "ENGINE & POWER  E"),
        ("commit", (923, 619, 300, 54), "APPLY PLAN", "ENTER"),
    ]
    for i in (0, 1):
        if editor.available(i):
            items.append(
                (f"car-{i}", (51 + 213 * i, 98, 203, 46), f"0{i + 7}  {current().field[i].short}")
            )
    if not _has_time(editor):
        return items
    row = editor.selected if editor.j else None
    for k, top, height in _lines(editor):
        part = ALL_JOBS[k]
        if row and part == HYDRAULIC_JOBS[0] and any(p in row.repairs for p in HYDRAULIC_JOBS[1:]):
            continue
        if row and "Engine" in row.repairs and part in ENGINE_WORK:
            continue
        selected = row and (row.compound is not None if k == 5 else part in row.repairs)
        action = "+ REPLACE" if part in WING_JOBS else {0: "+ REBUILD", 5: "FIT TYRES"}.get(k, "+ REPAIR")
        items.append(
            (
                f"repair-{k}",
                (1071, top + 2, 151, height - 4),
                "REMOVE" if selected else action,
            )
        )
    for j, r in enumerate(editor.stops[1:]):
        items.append((f"pick-{j + 1}", (520 + 123 * j, 520, 114, 39), f"LAP {r.lap}"))
    if (
        row
        and row.repairs
        and row.lap > editor.stops[0].lap + 1
        and (
            len(editor.stops) <= MAX_STOPS
            or editor.stops[1].lap == editor.stops[0].lap + 1
            or (row.compound is None and not row.fuel)
        )
    ):
        items.append(("fix-now", (1020, 520, 202, 39), "REPAIR THIS LAP"))
    return items


def _engine_card(dst, car, health, wear, work, worst):
    """Compare measured engine wear with the cost of the proposed work."""
    level = wear[worst]
    colour = ORANGE if level >= CRITICAL else GOLD if level >= WARN else MINT
    text(dst, "MOST WORN COMPONENT", 76, 192, 16, "code", WHITE, spacing=2)
    text(dst, worst.upper() if level else "NO WEAR", 76, 235, 29, "title", colour)
    text(dst, f"{level:.1%}", 440, 235, 26, "code", colour, "right")
    rule(dst, 76, 268, 440, 268, (60, 94, 91))
    block = max(0, health.damage["Engine"] - health.defect_share)
    for n, (label, reading) in enumerate((
        ("BLOCK WEAR", f"{block:.1%}"),
        ("OIL PRESSURE", f"{car.lube.pressure:.2f} bar"),
        ("OIL TEMPERATURE", f"{car.thermal.oil:.0f} °C"),
    )):
        text(dst, label, 76, 298 + n * 34, 16, "code", WHITE)
        text(dst, reading, 440, 298 + n * 34, 19, "code", MINT, "right")
    rule(dst, 76, 398, 440, 398, (60, 94, 91))
    text(dst, "ENGINE & POWER", 76, 428, 16, "code", WHITE, spacing=2)
    jobs = [p for p in work if p in ENGINE_WORK]
    cost = repair_time(jobs)
    full = REPAIR_TIME["Engine"]
    if "Engine" in work:
        label, cost = "FULL REBUILD", full
        note = "Block and all nine jobs included."
    else:
        label = "NO WORK" if not jobs else f"{len(jobs)} JOB" + ("S" if len(jobs) > 1 else "")
        note = "A rebuild also covers the block."
        if cost > full:
            note = f"A full rebuild saves {cost - full:g} s."
        elif cost == full:
            note = "A full rebuild takes the same time."
    charge_jobs = [p for p in work if p in CHARGING_JOBS]
    if charge_jobs:
        count = len(jobs) + len(charge_jobs) + int("Engine" in work)
        label = f"{count} JOB" + ("S" if count > 1 else "")
        cost += repair_time(charge_jobs)
        note = " + ".join(charge_jobs) + " service"
    text(dst, label, 76, 472, 27, "title", MINT)
    text(dst, f"+{cost:g}s", 440, 472, 26, "code", MINT, "right")
    text(dst, note, 76, 519, 17, "code", GOLD, max_w=364)
    text(dst, f"Battery {car.electrical.charge:.0%}   /   {car.electrical.voltage:.2f} V   /   F10", 76, 552, 16, "code", WHITE)


def _hydraulic_card(dst, system, rack, work):
    text(dst, "HYDRAULICS AND STEERING", 76, 192, 16, "code", WHITE, spacing=2)
    issue = " + ".join(fault for fault in (system.fault, rack.fault) if fault)
    text(dst, (issue or "Ready").upper(), 76, 237, 29, "title", ORANGE if issue else MINT, max_w=363)
    rule(dst, 76, 268, 440, 268, (60, 94, 91))
    for n, (label, value) in enumerate((
        ("SUPPLY" if system.powered else "CLUTCH", f"{system.fluid:.0%}"),
        ("FRONT BRAKES", f"{system.brake_fluid[0]:.0%}"),
        ("REAR BRAKES", f"{system.brake_fluid[1]:.0%}"),
        ("FLUID LOSS", f"{system.rate + sum(system.brake_rate):.2f} ml/s"),
    )):
        text(dst, label, 76, 298 + 34 * n, 16, "code", WHITE)
        text(dst, value, 440, 298 + 34 * n, 19, "code", MINT, "right")
    rule(dst, 76, 430, 440, 430, (60, 94, 91))
    jobs = [p for p in work if p in HYDRAULIC_JOBS + STEERING_JOBS]
    text(dst, "SYSTEM SERVICE", 76, 466, 16, "code", WHITE, spacing=1)
    text(dst, f"+{repair_time(jobs)}s", 440, 466, 25, "code", MINT, "right")
    text(dst, " + ".join(p.split()[-1].upper() for p in jobs) or "NO WORK", 76, 524, 22, "title", GOLD, max_w=364)
    text(dst, "Home or F11   /   All parts", 76, 556, 15, "code", WHITE)
    text(dst, "SERVICE NOTES", 520, 357, 15, "code", DIM, spacing=1)
    text(dst, "A fluid change clears contamination. Line repairs seal leaks and include fluid.", 520, 391, 17, "strong", INK)
    text(dst, "Rack service renews the pinion and tie rods, keeping the fitted ratio.", 520, 423, 17, "strong", INK)
    detail = ("Servo service restores assistance when supply pressure is healthy." if rack.powered
              else "Pump service includes a new accumulator and fluid." if system.powered
              else "This car has a manual rack and pedal cylinders.")
    text(dst, detail, 520, 455, 17, "strong", TEAL)


def _grid(dst):
    x0, y0 = 51, 162
    box = pg.Rect(x0, y0, 414, 427)
    pg.draw.rect(dst, DARK, box)
    for x in range(x0 + 15, box.right, 24):
        rule(dst, x, y0, x, box.bottom - 1, (25, 52, 54))
    for y in range(y0 + 16, box.bottom, 24):
        rule(dst, x0, y, box.right - 1, y, (25, 52, 54))


def diagram(dst, editor, values):
    rule(dst, 258, 178, 258, 570, (60, 94, 91))
    car = editor.gp.cars[editor.i]
    health = editor.gp.health[editor.i]
    wings = fitted_wings(car.wing)
    draw_car(dst, (258, 383), 82, -math.pi / 2, number=7 + editor.i, wing=car.wing,
             wing_damage=tuple(health.damage[p] for p in WING_JOBS))
    # The numbered inspection points correspond to the work order.
    for k, (x, y, tx, ty) in enumerate(
        (
            (255, 424, 99, 401),
            (254, 452, 99, 479),
            (311, 270, 415, 213),
            (218, 286, 99, 246),
            (305, 461, 415, 488),
            (313, 493, 415, 548),
            (252, 507, 99, 548),
            (290, 484, 415, 410),
            (260, 484, 99, 514),
            (258, 245, 151, 201),
            (227, 385, 99, 336),
            (281, 430, 415, 344),
            (275, 351, 415, 278),
        )
    ):
        col = (
            ORANGE
            if values[k] >= (CRITICAL if k == 0 else 0.6)
            else GOLD
            if values[k] >= 0.30 or (k < 5 and JOBS[k] == editor.gp.health[editor.i].suspect)
            else MINT
        )
        pg.draw.lines(dst, DARK, False, [(x, y), ((x + tx) // 2, y), (tx, ty)], 4)
        pg.draw.lines(dst, col, False, [(x, y), ((x + tx) // 2, y), (tx, ty)], 2)
        pg.draw.circle(dst, DARK, (x, y), 6)
        pg.draw.circle(dst, col, (x, y), 4)
        pg.draw.circle(dst, col, (tx, ty), 15)
        number = k + 1 if k < len(JOBS) else ALL_JOBS.index(FUEL_PUMP) + 1
        text(dst, f"{number:02}", tx, ty, 15, "code", DARK, "center")
    for part, (y, tx, ty) in zip(WING_JOBS, ((211, 415, 185), (544, 415, 575)), strict=True):
        if part in wings:
            col = ORANGE if health.damage[part] >= 0.60 else MINT
            pg.draw.line(dst, col, (258, y), (tx, ty), 2)
            pg.draw.circle(dst, col, (tx, ty), 15)
            text(dst, f"{ALL_JOBS.index(part) + 1:02}", tx, ty, 15, "code", DARK, "center")
    spare = editor.gp.hardware[editor.i][1] if getattr(editor.gp, "hardware", None) else None
    tag = "DF-01"
    if spare:
        family, number, _ = spare
        state = "FITTED" if service_laps(health, family, car.wing) else "SPARE"
        tag = f"{state}  {CODES[family]}-{number:02}"
    text(dst, tag, 68, 185, 16, "code", WHITE, spacing=1)


def draw(dst, mouse, editor):
    gp, i = editor.gp, editor.i
    s = gp.health[i]
    st = gp.stints[i]
    car = gp.cars[i]
    oil = car.lube
    wear = {**car.internals.wear, "Bearings": oil.bearing_wear}
    wear["Plugs"] = car.ignition.plug_wear if car.ignition else 0
    wear["Electrics"] = car.ignition.electrics if car.ignition else 0
    worst = max(ENGINE_WORK, key=wear.get)
    row = editor.selected if editor.j else None
    work = row.repairs if row else ()
    values = [s.damage[p] if p else (1.0 if s.puncture else st.wear) for p in JOBS]
    values[0] = max(values[0] - s.defect_share, wear[worst])
    values.append(max(car.delivery.wear, car.delivery.reserve_wear))
    title = ("STEERING & HYDRAULICS" if editor.hydraulic_work else
             "ENGINE & POWER" if editor.engine_work else "CAR CONDITION")
    drawing_board(dst, "PAUSED", f"{current().teams[0].upper()}    /    {title}")
    rule(dst, 492, 79, 492, 698, INK)
    rule(dst, 22, 698, 1256, 698, INK)
    _grid(dst)
    if editor.hydraulic_work:
        _hydraulic_card(dst, car.hydraulics, car.rack, work)
    elif editor.engine_work:
        _engine_card(dst, car, s, wear, work, worst)
    else:
        diagram(dst, editor, values)
    for x, heading in (
        (520, "NO"),
        (565, "COMPONENT"),
        (775, "CONDITION"),
        (965, "TIME"),
        (1072, "WORK ORDER"),
    ):
        text(dst, heading, x, 104, 15, "code", DIM, spacing=1)
    for k, top, height in _lines(editor):
        p = ALL_JOBS[k]
        internal = p in ENGINE_WORK
        label = p if internal or p in CHARGING_JOBS + HYDRAULIC_JOBS + STEERING_JOBS + WING_JOBS or p == FUEL_PUMP else (
            "Full rebuild" if editor.engine_work else NAMES[k]
        )
        if p in STEERING_JOBS:
            d = max(car.rack.wear, abs(car.rack.bent)) if p == STEERING_JOBS[0] else car.rack.servo
        elif p in HYDRAULIC_JOBS:
            h = car.hydraulics
            d = (max(1 - min(h.fluid, *h.brake_fluid), h.contamination), max(h.leak, *h.brake_leak),
                 max(h.wear, h.accumulator))[HYDRAULIC_JOBS.index(p)]
        elif p == "Battery":
            d = 1 - car.electrical.charge * car.electrical.health
        elif p == "Alternator":
            d = car.electrical.charging_wear
        elif p in WING_JOBS:
            d = s.damage[p]
        else:
            d = wear[p] if internal else values[-1] if p == FUEL_PUMP else values[k]
        y = top + height // 2
        suspect = (k < 5 and p == s.suspect) or (internal and p == s.engine_defect)
        critical = CRITICAL if internal or k == 0 else 0.60
        col = RED if d >= critical else (155, 86, 15) if d >= WARN or suspect else TEAL
        chosen = bool(row and (p in work if k != 5 else row.compound is not None))
        included = (internal and "Engine" in work) or (
            p == HYDRAULIC_JOBS[0] and any(part in work for part in HYDRAULIC_JOBS[1:])
        )
        if chosen or included:
            pg.draw.rect(dst, (213, 230, 212), (519, top + 1, 704, height - 2))
        rule(dst, 519, top, 1222, top, LINE)
        text(dst, f"{k + 1:02}", 521, y, 17, "code", DIM)
        text(dst, label, 565, y - 6, 16, "strong", INK, max_w=200)
        if k == 5:
            note = f"{s.puncture} puncture" if s.puncture else TYRES[st.compound] + " fitted"
            cost = 5.5
        elif p in STEERING_JOBS:
            rack = car.rack
            note = (f"{rack.play:.1f}° play  /  {abs(rack.bent):.0%} bend" if p == STEERING_JOBS[0]
                    else f"{rack.pressure:.1f} bar  /  {rack.assist:.0%} assist")
            cost = REPAIR_TIME[p]
        elif p in HYDRAULIC_JOBS:
            note = ("Flush and refill", "Seals and refill", "Pump and accumulator")[HYDRAULIC_JOBS.index(p)]
            cost = REPAIR_TIME[p]
        elif p in CHARGING_JOBS:
            system = car.electrical
            note = (f"{system.charge:.0%} charge / {system.health:.0%} health" if p == "Battery"
                    else f"{system.output:.1f} A / {system.fault or 'Inspect F10'}")
            cost = REPAIR_TIME[p]
        elif p in WING_JOBS:
            note = "Missing" if d >= 1 else s.cause.get(p, "Fitted")
            cost = REPAIR_TIME[p]
        elif internal:
            source = car.internals.cause.get(p) or "In service"
            if p == "Bearings":
                source = f"Oil {oil.pressure:.2f} bar"
            elif p in IGNITION_JOBS:
                source = "Inspect F12"
            note = f"{d:.0%} worn  /  {source}"
            cost = REPAIR_TIME[p]
        else:
            note = s.cause.get(p, "Wear" if d >= 0.3 else "In service")
            if suspect:
                note = s.fault.origin + " fault" if d >= 0.30 else "Suspect " + s.fault.origin.lower()
            if p == "Engine":
                jobs = sum(part in ENGINE_WORK for part in work)
                if editor.engine_work:
                    note = "Worst wear incl. block"
                elif jobs:
                    note = f"{jobs} internal job" + ("s" if jobs > 1 else "") + " booked"
                elif wear[worst] >= 0.10 and wear[worst] >= d:
                    note = f"{worst} {wear[worst]:.0%} worn"
            if p == FUEL_PUMP:
                note = f"F1  /  {car.delivery.pressure:.2f} bar"
            if p == "Oil":
                note = f"{oil.litres:.1f} / {oil.setup.capacity} L" + ("  LEAK" if s.leaking else "")
            cost = REPAIR_TIME[p]
        text(dst, note.upper(), 565, y + 7, 12, "code", col, max_w=193)
        pg.draw.rect(dst, LINE, (775, y - 4, 96, 9))
        fraction = max(0, 1 - d)
        pg.draw.rect(dst, col, (775, y - 4, round(fraction * 96), 9))
        text(dst, f"{fraction:.0%}", 936, y, 17, "code", col, "right")
        if included:
            text(dst, "INCLUDED", 1147, y, 16, "code", TEAL, "center")
        else:
            text(dst, f"+{cost:g}s", 965, y, 17, "code", INK)
    if editor.engine_work or editor.hydraulic_work:
        rule(dst, 519, 482, 1222, 482, LINE)
        text(dst, "SERVICE LAP", 520, 501, 14, "code", DIM, spacing=1)
    else:
        rule(dst, 519, 512, 1222, 512, LINE)
    if not row:
        label = (
            "Select work above to book a stop this lap."
            if _has_time(editor)
            else "Final lap. Pit entry is closed."
        )
        text(dst, label, 520, 542, 18, "strong", INK)
    else:
        tyre = TYRES[row.compound] if row.compound is not None else "Keep tyres"
        fuel = f"Fuel to {row.fuel}" if row.fuel else "Keep fuel"
        text(
            dst,
            f"{tyre}   /   {fuel}   /   Repairs +{repair_time(work)}s",
            520,
            587,
            17,
            "code",
            TEAL,
            max_w=690,
        )
        loss = editor.preview()[0][editor.j][2]
        text(dst, f"BOX LAP {row.lap:02}", 521, 631, 24, "title", INK)
        text(dst, f"EST. LOSS  {loss:.1f}s", 521, 660, 17, "code", DIM)
    hint = "1 / 2  Switch car    H  Tyres & fuel    Enter  Apply both plans    Esc  Discard"
    if s.puncture:
        hint = f"{s.puncture} puncture. Fit fresh tyres this lap to prevent a retirement."
    elif s.suspect:
        f = s.fault
        hint = {
            "Batch": "Both cars received parts from this batch. Check your teammate.",
            "Design": "Both cars share this design. A replacement can develop the same fault.",
            "Part": "Individual component fault. Reduce pace or schedule a repair.",
        }[f.origin]
    if row and any(stop.lap == row.lap for stop in editor.rows[1 - i][1:]):
        hint = "Both cars are booked on the same lap. The second may wait for the crew."
    if row and editor.preview()[2]:
        hint = editor.preview()[2][0]
    pointer = False
    for cmd, box, label, *side in controls(editor):
        r = pg.Rect(box)
        hover = r.collidepoint(mouse)
        pointer |= hover
        if cmd.startswith("repair-") and hover:
            hint = TIPS[int(cmd.removeprefix("repair-"))]
        if cmd == "fix-now" and hover:
            hint = "Move these repairs to this lap. Keep the planned tyre and fuel stops."
        chosen = cmd == f"car-{i}" or cmd == f"pick-{editor.j}" or label == "REMOVE"
        if chosen:
            pg.draw.rect(dst, INK if hover else TEAL, r)
            text(dst, label, *r.center, 16, "code", WHITE, "center")
        else:
            button(dst, r, label, hover, bool(side), *side)
    text(dst, hint, 51, 722, 16, "code", TEAL, max_w=1068)
    text(dst, f"0{7 + i}", 1219, 722, 20, "title", INK, "right")
    return pointer
