"""Period work surfaces for the principal. Shared mouse and keyboard hit testing."""

from dataclasses import dataclass

import pygame as pg

from ..draw import (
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
    flag,
    text,
)

MINT = (150, 232, 197)
BRASS = (255, 214, 122)


@dataclass(frozen=True)
class Palette:
    paper: tuple
    ink: tuple
    dim: tuple
    accent: tuple
    rule: tuple
    highlight: tuple
    alert: tuple
    panel: tuple


PARCHMENT = Palette(PAPER, INK, DIM, TEAL, LINE, GOLD, RED, WHITE)
TERMINAL = Palette((14, 34, 34), (190, 253, 205), (121, 193, 159), (134, 240, 171),
                   (49, 98, 78), BRASS, (255, 157, 80), (19, 49, 45))
WORKSTATION = Palette((198, 208, 214), (11, 28, 53), (45, 67, 85), (15, 64, 124),
                      (107, 132, 161), (244, 196, 73), (151, 30, 32), (235, 242, 245))


class Sheet:
    def __init__(self, dst, mouse, year):
        self.dst, self.mouse = dst, mouse
        self.year = year
        self.theme = PARCHMENT if year < 1978 else TERMINAL if year < 1990 else WORKSTATION
        self.items, self.keys = [], {}
        self.pointer = False

    def box(self, x, y, w, h, colour=None, width=0):
        if self.dst is not None:
            pg.draw.rect(self.dst, colour or self.theme.panel, (x, y, w, h), width)

    def line(self, x, y, x2, y2, colour=None, width=1):
        if self.dst is not None:
            pg.draw.line(self.dst, colour or self.theme.rule, (x, y), (x2, y2), width)

    def write(self, msg, x, y, size=17, family="code", colour=None, align="left", width=None, spacing=0):
        if self.dst is not None:
            if family == "title" and self.theme is TERMINAL and size <= 30:
                family = "code"
            text(self.dst, msg, x, y, size, family, colour or self.theme.ink, align, width, spacing)

    def button(self, cmd, x, y, w, h, caption, key=None, *, selected=False, primary=False, locked=False):
        rect = pg.Rect(x, y, w, h)
        hover = rect.collidepoint(self.mouse) and not locked
        theme = self.theme
        if not locked:
            cmd = "world:" + cmd
            self.items.append((cmd, tuple(rect), caption))
            if key is not None:
                self.keys[key] = cmd
            self.pointer |= hover
        if not self.dst:
            return
        bg, fg = theme.panel, theme.ink
        if primary or selected:
            bg, fg = (theme.highlight, DARK) if primary else (theme.accent, theme.paper)
        if hover:
            bg, fg = ((MINT, DARK) if primary or selected else
                      (DARK, WHITE) if self.theme is not TERMINAL else (MINT, DARK))
        if locked:
            bg, fg = theme.paper, theme.dim
        if theme is WORKSTATION:
            self.line(x, y+h, x+w, y+h, DIM, 2)
            self.line(x+w, y, x+w, y+h, DIM, 2)
        pg.draw.rect(self.dst, bg, rect)
        if not primary and not selected and not hover:
            pg.draw.rect(self.dst, theme.rule, rect, 1)
        self.write(caption, *rect.center, 16, "code", fg, "center", w-14, 1 if w > 150 else 0)

    def head(self, title, sheet):
        if self.dst is None:
            return
        if self.theme is PARCHMENT:
            drawing_board(self.dst, sheet, title)
            if self.year < 1967:
                self.box(929, 29, 68, 40, PAPER)
                self.write(self.year, 963, 49, 24, "title", INK, "center")
            return
        self.dst.fill(self.theme.paper)
        if self.theme is TERMINAL:
            for y in range(0, 768, 4):
                self.line(0, y, 1279, y, (13, 31, 30))
        self.box(22, 20, 1236, 728, self.theme.rule, 1)
        self.box(23, 21, 1234, 56, self.theme.panel if self.theme is TERMINAL else self.theme.accent)
        flag(self.dst, 46, 40, BRASS)
        self.write(f"GP1   /   {self.year}", 90, 50, 18, "code", WHITE, width=192, spacing=2)
        self.write(title.upper(), 310, 50, 18, "code", WHITE, width=590, spacing=2)
        self.write(sheet, 1221, 50, 16, "code", WHITE, "right", 300)
        self.line(23, 78, 1257, 78)

    def title(self, label, reference="", x=317, y=191):
        self.write(label.upper(), x, y, 36, "title", width=560)
        self.write(reference, 1222, y, 16, "code", self.theme.accent, "right", 329, 1)
        self.line(x, y + 30, 1221, y + 30, self.theme.ink)

    def row(self, label, value, x, y, w, *, accent=False):
        self.write(label, x, y, 17, "strong", width=int(w * .47))
        self.write(value, x + w, y, 17, "code", self.theme.accent if accent else self.theme.ink,
                   "right", int(w * .52))
        self.line(x, y+15, x+w, y+15)

    def metric(self, label, value, x, y, w, colour=None):
        self.box(x, y, w, 82, DARK)
        self.write(label.upper(), x+16, y+22, 14, "code", MINT, width=w-32, spacing=1)
        self.write(value, x+16, y+55, 27, "title", colour or WHITE, width=w-32)

    def footer(self, message, back="BACK   ESC", action="back"):
        self.line(23, 670, 1256, 670, self.theme.ink)
        self.button(action, 51, 687, 223, 43, back, pg.K_ESCAPE)
        self.write(message, 317, 709, 16, "code", self.theme.accent, width=897)

    def switch(self, cmd, value, x, y, width, *, keys=False):
        self.button(cmd+"-", x, y, 45, 40, "<", pg.K_LEFT if keys else None)
        self.write(value, x + width//2, y+20, 18, "strong", align="center", width=width-106)
        self.button(cmd+"+", x+width-45, y, 45, 40, ">", pg.K_RIGHT if keys else None)
