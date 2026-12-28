"""Review the Adelaide photographers' exposures while the simulation is held."""

from itertools import count

import pygame as pg

from .draw import (
    DARK,
    DIM,
    INK,
    PAPER,
    RED,
    TEAL,
    WHITE,
    flag,
    lap_time,
    route_image,
    rule,
    text,
)
from .garage import button

_PRINT = pg.Rect(20, 64, 960, 640)
_INCIDENT_NAMES = {
    "crash": "Crash",
    "fire": "Fire",
    "rescue": "Rescue",
    "oil": "Oil Spill",
    "debris": "Debris",
}
_CONTEST_NAMES = {"overtake": "Overtake", "battle": "Close Battle"}
_CONTROLS = (
    (pg.K_LEFT, (20, 718, 147, 36), "←  PREVIOUS"),
    (pg.K_RIGHT, (177, 718, 147, 36), "NEXT  →"),
    (pg.K_s, (334, 718, 159, 36), "SAVE PNG  S"),
    (pg.K_ESCAPE, (1095, 718, 165, 36), "RETURN  ESC"),
)


class PressGallery:
    """Keep one full-resolution print for export and a fitted copy for display."""

    def __init__(self, renderer, track, folder):
        self.renderer, self.folder = renderer, folder
        self.track = track
        self.map, self.origin, self.scale = route_image(
            track, (0, 0, 250, 220), PAPER, INK, TEAL, False, 3
        )
        self.index = 0
        self.print = self.image = None
        self.message = self.error = ""
        try:
            self.frames = renderer.photos()
        except (RuntimeError, OSError, EOFError):
            self.frames = ()
            self.error = "Could not load the press photos."
        if self.frames:
            self._show(len(self.frames) - 1)

    def _show(self, index):
        self.index = index
        self.message = self.error = ""
        try:
            self.image = self.renderer.photo(index)
            self.print = pg.transform.smoothscale(self.image, _PRINT.size)
        except (RuntimeError, OSError, EOFError, pg.error):
            self.image = self.print = None
            self.error = "Could not load this frame."

    def _save(self):
        shot = self.frames[self.index]
        if shot.contest is not None:
            kind = _CONTEST_NAMES[shot.contest].replace(" ", "-")
            subject = f"{kind}-{shot.number:02}-{shot.rival:02}"
        elif shot.incident is not None:
            kind = _INCIDENT_NAMES[shot.incident].replace(" ", "-")
            subject = f"Incident-{kind}"
        else:
            subject = f"{shot.number:02}"
        millis = round(shot.elapsed * 1000)
        stem = f"Adelaide-{subject}-{millis:07}-{shot.station:04}m"
        self.message = self.error = ""
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            for n in count(1):
                path = self.folder / (stem + (f"-{n}" if n > 1 else "") + ".png")
                try:
                    with path.open("xb") as file:
                        pg.image.save(self.image, file, path.name)
                except FileExistsError:
                    continue
                self.message = f"Saved to {self.folder.name} / {path.name}"
                break
        except (OSError, pg.error):
            self.error = f"Could not save to {self.folder}."

    def key(self, key):
        """Return True when the driver closes the gallery."""
        if key in (pg.K_ESCAPE, pg.K_F8):
            return True
        if key in (pg.K_LEFT, pg.K_RIGHT) and len(self.frames) > 1:
            step = 1 if key == pg.K_RIGHT else -1
            self._show((self.index + step) % len(self.frames))
        elif key == pg.K_s and self.image is not None:
            self._save()
        return False

    def _buttons(self):
        for key, rect, label in _CONTROLS:
            if key == pg.K_s and self.image is None:
                continue
            if key in (pg.K_LEFT, pg.K_RIGHT) and len(self.frames) < 2:
                continue
            yield key, pg.Rect(rect), label

    def key_at(self, pos):
        for key, rect, _ in self._buttons():
            if rect.collidepoint(pos):
                return key
        return None

    def _caption(self, dst, shot):
        x = 1008
        rule(dst, x, 66, 1260, 66, RED, 5)
        if shot.contest is not None:
            kind = _CONTEST_NAMES[shot.contest].upper()
            text(dst, kind, x, 108, 18, "code", DIM, spacing=2)
            numbers = f"{shot.number:02} / {shot.rival:02}"
            text(dst, numbers, x, 173, 68, "title", INK, max_w=252)
        elif shot.incident is not None:
            text(dst, "INCIDENT", x, 108, 18, "code", DIM, spacing=2)
            kind = _INCIDENT_NAMES[shot.incident].upper()
            text(dst, kind, x, 173, 58, "title", INK, max_w=252)
        else:
            text(dst, "CAR", x, 108, 18, "code", DIM, spacing=2)
            text(dst, f"{shot.number:02}", x, 173, 104, "title", INK)
        rule(dst, x, 242, 1260, 242)
        text(dst, "SESSION TIME", x, 274, 16, "code", DIM, spacing=2)
        text(dst, lap_time(shot.elapsed), x, 313, 34, "code", TEAL, max_w=250)
        text(dst, "LENS", x, 367, 16, "code", DIM, spacing=2)
        lens = "Long telephoto" if shot.long_lens else "Short zoom"
        text(dst, lens, x, 403, 26, "strong")
        rule(dst, x, 438, 1260, 438)
        # Stations use metres on the original survey, even for a reverse start.
        pos = self.origin + pg.Vector2(self.track._base[shot.station]) * self.scale
        dst.blit(self.map, (x, 448))
        centre = pos + (x, 448)
        pg.draw.circle(dst, PAPER, centre, 10)
        pg.draw.circle(dst, RED, centre, 8)
        pg.draw.circle(dst, WHITE, centre, 3)
        text(
            dst, f"PHOTO POST   {shot.station:,} m", x, 689, 18, "code", RED, spacing=1
        )

    def draw(self, dst, mouse):
        dst.fill(PAPER)
        flag(dst, 20, 22, s=7)
        text(dst, "PRESS PHOTOS", 71, 32, 39, "title", INK, max_w=283)
        text(dst, "ADELAIDE  /  1995", 383, 34, 19, "code", RED, spacing=2)
        if self.frames:
            frame = f"FRAME   {self.index + 1:02} / {len(self.frames):02}"
            text(dst, frame, 1260, 34, 20, "code", INK, "right", spacing=1)
            self._caption(dst, self.frames[self.index])
        if self.print is not None:
            dst.blit(self.print, _PRINT)
        else:
            rect = _PRINT if self.frames else pg.Rect(20, 64, 1240, 640)
            pg.draw.rect(dst, DARK, rect)
            title = "FRAME UNAVAILABLE" if self.error else "NO PHOTOS YET"
            hint = self.error or "Return to the 3D view and drive past a photographer."
            text(dst, title, rect.centerx, 355, 43, "title", WHITE, "center")
            text(dst, hint, rect.centerx, 410, 21, "strong", PAPER, "center")
        if self.image is not None:
            text(
                dst,
                self.error or self.message,
                516,
                736,
                17,
                "code",
                RED if self.error else TEAL,
                max_w=554,
            )
        pointer = False
        for key, rect, label in self._buttons():
            hover = rect.collidepoint(mouse)
            button(dst, rect, label, hover)
            pointer |= hover
        return pointer
