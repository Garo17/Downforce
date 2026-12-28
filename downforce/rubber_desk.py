"""Per-set tyre inspection for the pit wall and the session report."""

import pygame as pg

from .draw import GOLD, WHITE, rule, text
from .identity import current
from .rubber_art import COLD, CUT, HEAT, SCUFF, tyre
from .stint import TYRES

NAMES = ("FRONT LEFT", "FRONT RIGHT", "REAR LEFT", "REAR RIGHT")
SHORT = ("FL", "FR", "RL", "RR")
BANDS = ("INNER", "MIDDLE", "OUTER")
PANEL = (21, 49, 51)
LINE = (61, 87, 89)
SILVER = (182, 208, 199)
MINT = (135, 231, 174)


def failures(run):
    mode = run.reliability
    return getattr(mode, "mode", mode) != "off"


def issue(run, i, k=None):
    """Return the most urgent condition. A puncture overrides surface effects."""
    r = run.stints[i].rubber
    flat = run.cars[i].puncture
    if flat and (k is None or SHORT[k] == flat):
        return flat, "PUNCTURE", CUT
    start = 0 if k is None else k
    stop = 4 if k is None else k + 1
    if failures(run):
        leaks = run.stints[i].pressure.leak
        leaking = max(range(start, stop), key=leaks.__getitem__)
        if leaks[leaking]:
            return SHORT[leaking], "AIR LEAK", CUT
        casing = max(range(start, stop), key=r.risk.__getitem__)
        if r.risk[casing] >= 0.75:
            return SHORT[casing], "CASING", CUT
    peak, corner, label, col = 0, "", "", MINT
    for values, count, kind, shade in (
        (r.blister, 3, "BLISTERING", HEAT),
        (r.spots, 1, "FLAT SPOT", SCUFF),
        (r.grain, 3, "GRAINING", COLD),
    ):
        pos = max(range(start * count, stop * count), key=values.__getitem__)
        # A severe permanent defect takes priority over recoverable pickup.
        if kind == "GRAINING" and peak >= 0.65:
            break
        if values[pos] > peak:
            peak = values[pos]
            corner = SHORT[pos // count]
            label, col = kind, shade
    return (corner, label, col) if peak >= 0.05 else ("", "CLEAR", MINT)


def advice(run, i, review=False):
    corner, label, _ = issue(run, i)
    if label == "CLEAR":
        return ""
    if label in ("PUNCTURE", "AIR LEAK"):
        if review or hasattr(run, "qualifying"):
            return f"{corner} {label.lower()}. Replace the damaged set."
        return f"{corner} {label.lower()}. Box now for fresh tyres."
    if label == "CASING":
        return f"{corner} casing damage. Replace this set before it fails."
    if label == "GRAINING":
        return f"{corner} graining. Avoid sliding as the tread warms up."
    if label == "BLISTERING":
        return f"{corner} blistering. Ease the pace. Fresh tyres clear the damage."
    return (
        f"{corner} flat spot. Reduce brake lock-ups. Fit fresh tyres for a smooth ride."
    )


def _number(dst, x, y, value, col, width):
    shade = col if value >= 0.05 else SILVER
    text(dst, f"{value:.0%}", x + width // 2, y, 16, "code", shade, "center")
    pg.draw.rect(dst, LINE, (x, y + 11, width, 3))
    pg.draw.rect(dst, col, (x, y + 11, round(value * width), 3))


def _corner(dst, run, i, k):
    s = run.stints[i]
    r = s.rubber
    x = 14 + (k % 2) * 447
    y = 64 + (k // 2) * 142
    pg.draw.rect(dst, PANEL, (x, y, 439, 134))
    pg.draw.rect(dst, LINE, (x, y, 439, 134), 1)
    _, status, col = issue(run, i, k)
    tyre(dst, (x + 9, y + 15), s, k, status == "PUNCTURE")
    text(dst, NAMES[k], x + 99, y + 17, 16, "code", WHITE, spacing=1)
    text(dst, status, x + 425, y + 17, 15, "code", col, "right", 162, spacing=1)
    rule(dst, x + 99, y + 31, x + 425, y + 31, LINE)
    for row, (tag, values, colour) in enumerate(
        (("GRAINING", r.grain, COLD), ("BLISTERS", r.blister, HEAT))
    ):
        yy = y + 63 + row * 27
        text(dst, tag, x + 99, yy, 14, "code", colour, spacing=1)
        for slot in range(3):
            band = slot if k % 2 else 2 - slot
            xx = x + 205 + slot * 77
            if row == 0:
                text(dst, BANDS[band], xx + 32, y + 44, 13, "code", SILVER, "center")
            _number(dst, xx, yy, values[k * 3 + band], colour, 64)
    text(dst, "FLAT SPOT", x + 99, y + 119, 14, "code", SCUFF)
    text(dst, f"{r.spots[k]:.0%}", x + 243, y + 119, 16, "code", WHITE, "right")
    rule(dst, x + 258, y + 110, x + 258, y + 126, LINE)
    text(dst, "CASING", x + 274, y + 119, 14, "code", SILVER)
    text(
        dst,
        f"{r.risk[k]:.0%}",
        x + 425,
        y + 119,
        16,
        "code",
        CUT if r.risk[k] >= 0.75 else WHITE,
        "right",
    )


def _header(dst, run, i, x, y, width):
    s = run.stints[i]
    text(
        dst,
        f"0{7 + i}   {current().field[i].short}",
        x,
        y,
        22,
        "title",
        WHITE,
        max_w=width - 120,
    )
    text(dst, TYRES[s.compound].upper(), x + width, y, 16, "code", MINT, "right")


def _compare(dst, run, review):
    text(dst, "CONDITION", 16, 27, 23, "title", WHITE)
    text(dst, "PEAK BY TYRE", 301, 27, 15, "code", GOLD, "right")
    rule(dst, 457, 64, 457, 419, LINE)
    for i in range(2):
        x = 14 + i * 447
        _header(dst, run, i, x + 4, 81, 426)
        for j, tag in enumerate(("GRAIN", "BLISTER", "FLAT SPOT", "CASING")):
            text(dst, tag, x + 100 + j * 94, 116, 14, "code", SILVER, "center")
        r = run.stints[i].rubber
        for k in range(4):
            y = 151 + k * 51
            rule(dst, x + 3, y - 22, x + 433, y - 22, LINE)
            text(dst, SHORT[k], x + 12, y, 19, "code", WHITE)
            values = (
                max(r.grain[3 * k : 3 * k + 3]),
                max(r.blister[3 * k : 3 * k + 3]),
                r.spots[k],
                r.risk[k],
            )
            for n, (val, col) in enumerate(zip(values, (COLD, HEAT, SCUFF, CUT))):
                _number(dst, x + 61 + n * 94, y, val, col, 78)
        loc, label, shade = issue(run, i)
        pg.draw.rect(dst, PANEL, (x, 346, 438, 72))
        text(dst, f"{loc}  {label}".strip(), x + 13, 365, 17, "code", shade, spacing=1)
        text(
            dst,
            f"0{i + 7}   /   {run.stints[i].age:.1f} LAPS",
            x + 424,
            365,
            14,
            "code",
            SILVER,
            "right",
        )
        hint = advice(run, i, review)
        text(
            dst,
            hint.split(". ", 1)[-1] if hint else "No significant damage.",
            x + 13,
            396,
            16,
            "strong",
            WHITE,
            max_w=412,
        )


def draw(dst, run, selected, review=False):
    if selected == 2:
        _compare(dst, run, review)
        return
    _header(dst, run, selected, 16, 27, 286)
    for k in range(4):
        _corner(dst, run, selected, k)
    _, _, shade = issue(run, selected)
    rule(dst, 14, 351, 900, 351, LINE)
    text(dst, "TYRE CONDITION", 18, 374, 15, "code", MINT, spacing=2)
    text(
        dst,
        "DAMAGE 0–100%    /    PUNCTURES " + ("ON" if failures(run) else "OFF"),
        894,
        374,
        14,
        "code",
        SILVER,
        "right",
    )
    message = (
        advice(run, selected, review)
        or "No significant damage. Watch for cold slides and prolonged braking lock-ups."
    )
    text(dst, message, 18, 407, 19, "strong", WHITE, max_w=851)
    pg.draw.circle(dst, shade, (888, 407), 6)
