"""Stewards' notice pinned over the paused pit wall."""

import pygame as pg

from ..draw import DARK, WHITE
from .sheet import Sheet


def open_notice(d):
    d.prior_pause = d.paused
    d.paused = True
    d.withdraw_check = False
    d.menu = "officials"
    d.accum = 0


def panel(d, dst=None, mouse=(-1, -1)):
    gp = d.gp
    ctrl = gp.control
    s = Sheet(dst, mouse, gp.world_setup["season"])
    if dst:
        shade = pg.Surface(dst.get_size(), pg.SRCALPHA)
        shade.fill((4, 14, 18, 140))
        dst.blit(shade, (0, 0))
    t = s.theme
    s.box(213, 103, 854, 562, t.paper)
    s.box(224, 114, 832, 540, t.ink, 1)
    flag = ctrl.flag(gp)
    ink = t.alert if ctrl.pending else t.accent
    s.box(246, 133, 790, 49, DARK)
    s.write("UBV     /     RACE CONTROL", 263, 157, 18, "code", WHITE, spacing=1)
    s.write(f"LAP {gp.lap:02}    {gp.race.elapsed:.1f} s", 1016, 157, 18, "code", WHITE, "right")
    s.write(flag + " FLAG", 249, 221, 44, "title", ink)
    s.write("PAUSED", 1030, 222, 17, "code", ink, "right", spacing=2)
    s.line(247, 254, 1033, 254, t.ink, 2)
    wheel_caution = flag == "YELLOW" and gp.wheel_obstructions and gp.race.elapsed >= ctrl.yellow_until
    notice = "Loose wheel on the racing surface." if wheel_caution else ctrl.message
    if wheel_caution and any(hit.exposed and hit.treatment for hit in gp.npc_hits):
        notice = "Medical response in progress."
    elif wheel_caution and any(hit.exposed for hit in gp.npc_hits):
        notice = "Marshals are returning to cover."
    elif wheel_caution and gp.wheel_pickups:
        notice = "Marshals are clearing the loose wheel."
    s.write(notice, 251, 287, 22, "strong", width=778)
    s.write(f"Water by sector   {'    '.join(f'{x:.0%}' for x in gp.weather.sectors)}",
            251, 331, 17, "code", t.dim)
    hazards = len(gp.hazards) + len(gp.wheel_obstructions)
    s.write(f"Track hazards   {hazards}", 1031, 331, 17, "code", t.dim, "right")
    if ctrl.reports:
        r = ctrl.reports[-1]
        s.write(f"Car {7+r.car:02}    {gp.field[r.car].name}    {r.site} impact    {3.6*r.speed:.0f} km/h",
                251, 366, 17, "code", width=778)
    else:
        s.write("No major impacts reported.", 251, 366, 17, "code")
    s.write(ctrl.ballot or f"Stoppages   {ctrl.stoppages}    /    Recovery   {ctrl.minutes} min",
            251, 402, 18, "strong", ink, width=778)
    s.line(247, 432, 1033, 432)
    if d.withdraw_check:
        s.write("All your running cars will retire, including any guest entry.",
                251, 469, 19, "strong", t.alert, width=775)
        s.button("keep", 249, 520, 373, 55, "CANCEL    ESC", pg.K_ESCAPE)
        s.button("out", 638, 520, 394, 55, "CONFIRM WITHDRAWAL   W", pg.K_w)
    else:
        if ctrl.pending:
            detail = ("An immediate restart risks a boycott." if ctrl.objectors
                      else "Race order and gaps stand. The restart will be under caution.")
        else:
            detail = "Ask officials to review the conditions or withdraw your team."
        s.write(detail, 251, 469, 19, "body", width=775)
        s.button("dispute", 249, 520, 229, 55, "OBJECT    D", pg.K_d, locked=ctrl.extended)
        s.button("withdraw", 489, 520, 230, 55, "WITHDRAW    W", pg.K_w,
                 locked=not any(gp.world_setup["owners"][i] == 0 for i in gp.race.active))
        s.button("release", 730, 520, 302, 55, "RESTART    ENTER" if ctrl.pending else "RETURN    ENTER",
                 pg.K_RETURN, primary=True)
        if not ctrl.pending:
            s.keys[pg.K_ESCAPE] = "world:release"
    s.write("DEL   Race control     /     Ctrl S    Save", 251, 611, 16, "code", t.dim)
    s.button("leave", 813, 594, 219, 37, "SAVE & EXIT   G", pg.K_g)
    s.items = [(k.replace("world:", "official-"), loc, msg) for k, loc, msg in s.items]
    s.keys = {k: v.replace("world:", "official-") for k, v in s.keys.items()}
    return s


def act(d, cmd):
    gp = d.gp
    ctrl = gp.control
    if cmd == "official-withdraw":
        d.withdraw_check = True
    elif cmd == "official-keep":
        d.withdraw_check = False
    elif cmd == "official-dispute" and not ctrl.extended:
        ctrl.dispute(gp)
        gp.alert = False
    elif cmd == "official-out" and d.withdraw_check:
        ctrl.withdraw(gp)
        d.withdraw_check = False
    elif cmd == "official-release":
        pending = ctrl.pending
        if pending:
            ctrl.release(gp)
        d.paused = d.prior_pause and not pending
        d.menu = False
    if gp.race.done:
        from ..gp_sheets import results

        gp.politics.finish(gp)
        d.menu, d.paused = False, False
        d.phase = "result"
        d.sheet = results(gp, d.round_no)
        d.final_reply = None
