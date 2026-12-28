"""The rolling career and optional dated copies. Ironman always uses the rolling file."""

from datetime import datetime

import pygame as pg

from ..career import Career
from .records import require

PAGE = 6


def refresh(b):
    directory = b.path.parent / "slots"
    b.slots = sorted((p for p in directory.glob("gp1-*.json") if p.is_file() and not p.is_symlink()),
                     reverse=True)
    b.slot_index = 0
    b.wanted = None


def open_files(b):
    b.file_origin = b.page
    refresh(b)
    b.show("files")


def duplicate(b):
    c = b.career
    require(c and not (c.world and c.world.ironman), "Ironman uses one rolling file.")
    name = "".join(x for x in c.teams[0] if x.isalnum() or x == " ")
    suffix = f"{name}-{c.year}-R{len(c.season.records):02}.json"
    path = b.path.parent / "slots" / (datetime.now().strftime("gp1-%Y%m%d-%H%M%S-%f-") + suffix)
    c.save(path, fresh=True)
    return path


def change(b, cmd):
    if cmd == "back":
        if b.wanted:
            b.wanted = None
        else:
            b.show(b.file_origin)
    elif cmd in ("newer", "older"):
        b.slot_index = min(max(0, b.slot_index + (-PAGE if cmd == "newer" else PAGE)),
                           max(0, (len(b.slots)-1) // PAGE * PAGE))
    elif cmd == "copy-slot":
        b.save()
        duplicate(b)
        refresh(b)
        b.notice = "Copy saved. The rolling file remains active."
    elif cmd.startswith("read-"):
        b.wanted = b.slots[int(cmd[5:])]
    elif cmd == "load-slot":
        require(b.wanted and b.wanted in b.slots, "Select a saved career.")
        require(not (b.career and b.career.world and b.career.world.ironman), "Ironman is active.")
        candidate = Career.load(b.wanted)
        require(not candidate.world or not candidate.world.ironman)
        if candidate.world:
            candidate.world.locate(candidate, b.path.parent)
            if not candidate.winter and not candidate.season.complete:
                candidate.season.circuit_path(b.assets, len(candidate.season.records))
        if b.career:
            duplicate(b)
        candidate.save(b.path, fresh=True)
        b.issue = ""
        b.career = candidate
        from .desk import setup
        setup(b)
        b.dirty = False
        b.wanted = None
        b.open()
        b.notice = "Career restored. Any previous session was copied to the files."
    elif cmd == "save-now":
        b.save()
        b.notice = "Rolling file saved."


def render(b, s):
    c = b.career
    s.head("CAREER FILES", "STORAGE   /   GP1")
    ironman = c and c.world and c.world.ironman
    s.title("Ironman" if ironman else "Saved careers", "ROLLING SAVE   +   RECOVERY", 51, 129)
    s.metric("Active file", c.teams[0] if c else "No active team", 51, 193, 298)
    if c:
        s.row("Year", c.year, 51, 312, 297)
        s.row("Races run", len(c.season.records), 51, 350, 297)
        cp = c.season.checkpoint or {}
        status = "Race" if "race" in cp else "Timed session" if "timed" in cp else "Weekend" if cp else "Office"
        if c.world and c.world.interruption:
            status = {"race": "Delegated GP", "qualifying": "Delegated Q", "heat": "Support heat"}[
                c.world.interruption["kind"]]
        s.row("Checkpoint", status, 51, 388, 297)
        s.button("save-now", 51, 448, 298, 49, "SAVE   CTRL S")
        if not ironman and not b.wanted:
            s.button("copy-slot", 51, 513, 298, 49, "NEW COPY   CTRL SHIFT S", pg.K_RETURN, primary=True)
    s.line(375, 180, 375, 645)
    if ironman:
        s.write("ONE ROLLING CAREER", 410, 254, 34, "title")
        for i, msg in enumerate((
            "Press Ctrl S to save from the office or during any live session.",
            "The game saves as each lap ends and when you leave the weekend.",
            "A backup replaces the active file only if it cannot be read.",
            "Restoring copies and restarting rounds are disabled.",
        )):
            s.write(msg, 410, 322 + 41*i, 19, "body")
    elif b.wanted:
        s.write("RESTORE THIS CAREER?", 410, 234, 35, "title")
        s.write(b.wanted.stem[27:], 410, 304, 24, "strong", s.theme.accent)
        s.write("The current career will be saved separately before restoring this copy.", 410, 354, 18, "body")
        s.button("load-slot", 410, 409, 320, 49, "RESTORE    ENTER", pg.K_RETURN, primary=True)
    else:
        s.write("OPEN A COPY", 410, 209, 17, "code", s.theme.accent, spacing=2)
        if not b.slots:
            s.write("No separate copies yet.", 410, 276, 22, "strong")
            s.write("Use Ctrl Shift S during a race or timed session to save a copy.", 410, 325, 18, "body")
        for i, path in enumerate(b.slots[b.slot_index:b.slot_index+PAGE], b.slot_index):
            name = path.stem
            stamp = f"{name[4:8]}-{name[8:10]}-{name[10:12]}    {name[13:15]}.{name[15:17]}.{name[17:19]}"
            s.button(f"read-{i}", 410, 241+(i%PAGE)*56, 807, 48, stamp+"      /      "+name[27:],
                     pg.K_1 + i%PAGE)
        if b.slot_index:
            s.button("newer", 410, 596, 177, 42, "NEWER   ←", pg.K_LEFT)
        if len(b.slots) > b.slot_index+PAGE:
            s.button("older", 1040, 596, 177, 42, "OLDER   →", pg.K_RIGHT)
    s.footer(b.notice or "F12    Career files      /      Control keys work during a session.")
