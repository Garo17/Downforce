"""Display preferences shared by the garage and new 3D workers."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Quality:
    name: str
    scale: float
    samples: int
    anisotropy: int

    def size(self, output):
        return tuple(round(n * self.scale) for n in output)


STANDARD = Quality("Standard", 1, 4, 8)
HIGH = Quality("High", 1.5, 4, 16)
ULTRA = Quality("Ultra", 2, 8, 16)
PRESETS = (STANDARD, HIGH, ULTRA)
BY_NAME = {q.name: q for q in PRESETS}
selected = HIGH
PIT_CREWS = ("standard", "catgirls", "schoolgirls", "maids")
pit_crew = None


def _read(path):
    try:
        return path.read_text("utf8").strip()
    except (OSError, UnicodeError):
        return ""


def load(path):
    global selected, pit_crew
    selected = BY_NAME.get(_read(path), HIGH)
    saved = _read(path.with_name("pit_crew.txt"))
    pit_crew = saved if saved in PIT_CREWS else None


def crew_choice():
    """Keep the launch option as a fallback until the player makes a choice."""
    choice = pit_crew or os.environ.get("DOWNFORCE_PIT_CREW")
    return choice if choice in PIT_CREWS else "standard"


def _save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(f".{os.getpid()}.tmp")
    temp.write_text(value + "\n", "utf8")
    temp.replace(path)


def select(path, quality):
    global selected
    selected = quality
    _save(path, quality.name)


def select_crew(path, choice):
    global pit_crew
    if choice not in PIT_CREWS:
        raise ValueError("Unknown pit crew")
    pit_crew = choice
    _save(path.with_name("pit_crew.txt"), choice)
