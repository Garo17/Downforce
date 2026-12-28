"""Navigation for the full GP1 campaign, independent of the race controls."""

import pygame as pg

from . import (
    archive,
    commercial,
    congress,
    engineering,
    founding,
    personnel,
    press,
    retrospective,
    storage,
    team,
)
from .records import require
from .ruleset import AMBITIONS, circuit_path, configure
from .sheet import Sheet

PAGES = {"paddock", "charter", "wire", "files", "retrospective"}
GROUPS = (
    ("Constructor", team),
    ("Commercial", commercial),
    ("Engineering", engineering),
    ("Federation", congress),
    ("Personnel", personnel),
    ("Media", press),
    ("Archives", archive),
)

# The archive's cross-references still lead to the original period documents.
# At retirement, departments expose only the shelves with historical material.
READING = {
    6: ("Archives", range(len(archive.TABS))),
    4: ("Personnel", range(3)),
    2: ("Drawings", range(3)),
    5: ("Press", (press.TABS.index("Press archive"),)),
    0: ("Juniors", (team.TABS.index("Junior results"),)),
}


def setup(b):
    b.base = b.goal = 0
    b.ironman = b.full = b.pending_enter = False
    b.support = b.job = None
    b.save_marker = None
    b.suspended = b.discarding = b.multi = False
    b.wire_error = ""
    b.desk_return = "office"
    b.group = b.tab = 0
    b.knobs = {}
    b.market_page = 0
    b.confirmation = ""


def open_charter(b):
    cfg = configure(b.path.parent)
    for stem in cfg.venues:
        circuit_path(b.assets, stem, b.path.parent)
    b.charter = cfg
    b.base %= len(cfg.countries)
    b.show("charter")


def render(b, dst=None, mouse=(-1, -1)):
    c = b.career
    if b.page == "files":
        s = Sheet(dst, mouse, c.year if c else 1967)
        storage.render(b, s)
    elif b.page == "charter":
        s = Sheet(dst, mouse, 1967)
        founding.charter(b, s)
    elif b.page == "wire":
        world = c.world
        s = Sheet(dst, mouse, (world.academy if world.founded else world.past).year)
        founding.wire(b, s)
    elif b.page == "retrospective":
        s = Sheet(dst, mouse, c.year)
        retrospective.render(b, s)
    else:
        s = Sheet(dst, mouse, c.year)
        name, mod = GROUPS[b.group]
        section = mod.TABS[b.tab]
        s.head(f"{c.teams[0].upper()}   /   {name.upper()}", "ARCHIVED" if c.retired else "PADDOCK    /    F4")
        groups = list(READING) if c.retired else list(range(len(GROUPS)))
        tabs = READING[b.group][1] if c.retired else range(len(mod.TABS))
        width = 1178 // len(groups)
        for i, idx in enumerate(groups):
            label = (READING if c.retired else GROUPS)[idx][0]
            s.button(f"group-{idx}", 51+i*width, 98, width-8, 45, f"{i+1}  {label.upper()}",
                     pg.K_1+i, selected=b.group == idx)
        for i, idx in enumerate(tabs):
            s.button(f"tab-{idx}", 51, 171+i*51, 223, 44, mod.TABS[idx].upper(), selected=b.tab == idx)
        s.line(295, 167, 295, 647)
        if c.retired:
            s.metric("Principal retired", c.year, 51, 545, 223)
        else:
            s.metric("Free budget", f"£{c.available}k", 51, 545, 223)
        where = "Winter" if c.winter else "Classified" if c.season.complete else f"Round {len(c.season.records)+1:02}"
        s.write(f"{where}    /    {c.year}", 51, 646, 15, "code", width=225)
        s.keys[pg.K_UP] = f"world:tab-{tabs[tabs.index(b.tab)-1]}"
        s.keys[pg.K_DOWN] = f"world:tab-{tabs[(tabs.index(b.tab)+1) % len(tabs)]}"
        s.keys[pg.K_TAB] = f"world:group-{groups[(groups.index(b.group)+1) % len(groups)]}"
        s.keys[pg.K_F4] = "world:back"
        if b.dirty:
            s.footer("Unsaved changes. Free some disk space and retry.")
            s.button("save-again", 980, 687, 241, 43, "RETRY SAVE", pg.K_RETURN, primary=True)
        else:
            s.footer(b.notice or f"1–{len(groups)}   Department       ↑ ↓   Page       ← →   Selection")
        mod.render(b, s, section)
    return s


def action(b, cmd):
    c = b.career
    if b.page == "files":
        storage.change(b, cmd)
    elif b.page == "retrospective":
        retrospective.action(b, cmd)
    elif cmd == "back":
        b.confirmation = ""
        b.show("found" if b.page == "charter" else b.desk_return)
    elif b.page == "charter":
        delta = -1 if cmd.endswith("-") else 1
        if cmd == "sign-charter":
            b.action(cmd)
        elif cmd.startswith("base"):
            b.base = (b.base + delta) % len(b.charter.countries)
        elif cmd.startswith("goal"):
            b.goal = (b.goal + delta) % len(AMBITIONS)
        elif cmd.startswith("save-"):
            b.ironman = cmd == "save-1"
    elif b.page == "wire":
        if cmd == "retry-wire":
            b.wire_error = ""
        elif cmd == "stop-wire":
            b.stop_support(save=True)
            if c.world.founded:
                b.show("office")
    elif cmd == "save-again":
        b.save()
    elif cmd.startswith("group-"):
        i = int(cmd[6:])
        require(not c.retired or i in READING)
        b.group, b.tab = i, READING[i][1][0] if c.retired else 0
        b.confirmation = ""
    elif cmd.startswith("tab-"):
        require(not c.retired or int(cmd[4:]) in READING[b.group][1])
        b.tab = int(cmd[4:])
        b.confirmation = ""
    else:
        mod = GROUPS[b.group][1]
        if c.retired:
            require(mod is archive or cmd.endswith(("-", "+")) or
                    cmd in ("cup-entries", "brief-view-0", "brief-view-1", "brief-trace"),
                    "This career is archived.")
        result = mod.action(b, cmd, mod.TABS[b.tab])
        if result is not None:
            c._bind()
            b.save()
            b.notice = result
