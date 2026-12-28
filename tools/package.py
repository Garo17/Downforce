"""Package a portable executable on the current OS. Run from the project root."""

import argparse
import io
import os
import shutil
import struct
import subprocess
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame as pg

from downforce import __version__
from downforce.championship import CALENDAR
from downforce.draw import icon


def output_root():
    archive = Path("K:/Archive/Downforce")
    if os.name == "nt" and archive.is_dir():
        return archive / "output"
    return ROOT / "output"


def build(output=None):
    root = (output or output_root()).resolve()
    target = root / f"v{__version__}" / ("Windows" if os.name == "nt" else "Linux")
    stage = ROOT / "build"
    target.mkdir(exist_ok=True, parents=True)
    stage.mkdir(exist_ok=True)
    os.environ["PYINSTALLER_CONFIG_DIR"] = str(stage / "cache")
    # An ICO containing a PNG of the same chequered mark used on the title bar.
    stream = io.BytesIO()
    pg.image.save(icon(), stream, "icon.png")
    header = struct.pack("<HHHBBBBHHII", 0, 1, 1, 64, 64, 0, 0, 1, 32, stream.tell(), 22)
    ico = stage / "flag.ico"
    ico.write_bytes(header + stream.getvalue())
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--name",
        "DOWNFORCE",
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--log-level",
        "WARN",
        "--noupx",
        "--collect-submodules",
        "glcontext",
        "--distpath",
        str(target),
        "--workpath",
        str(stage / "work"),
        "--specpath",
        str(stage),
        "--icon",
        str(ico),
    ]
    templates = target / "Paint templates"
    templates.mkdir(exist_ok=True)
    for circuit in (*CALENDAR, "High_Tor"):
        path = ROOT / "circuits" / (circuit + ".png")
        args.extend(["--add-data", str(path) + os.pathsep + "circuits"])
        shutil.copyfile(path, templates / path.name)
        for layer in ("height", "surface", "bumps", "drainage"):
            sidecar = path.with_suffix(f".{layer}.png")
            if sidecar.is_file():
                args.extend(["--add-data", str(sidecar) + os.pathsep + "circuits"])
                shutil.copyfile(sidecar, templates / sidecar.name)
    for layout in (
        "Adelaide_1995.json",
        "Adelaide_1995.csv",
        "Adelaide_1995.hills.npz",
        "Sussy_Circuit_II.json",
    ):
        design = ROOT / "circuits" / layout
        args.extend(["--add-data", str(design) + os.pathsep + "circuits"])
    shutil.copyfile(ROOT / "circuits/Adelaide_1995.md", target / "Adelaide 1995.txt")
    for name in (
        "driver.npz", "adelaide_v10.npz", "adelaide_1989.npz", "adelaide_attack.npz",
        "grid_road.npz", "grid_pedals.npz", "grid_racecraft.npz", "grid_drivers.npz",
        "grid_memory.npz", "grid_reinforced.npz",
        "sigma_1989.npz", "grid_07.npz", "grid_blue.npz", "grid_red.npz", "grid_pearl.npz",
        "pit_crews.png", "campaign.json", "radio_clips.npz",
    ):
        model = ROOT / "downforce" / "data" / name
        args.extend(["--add-data", str(model) + os.pathsep + "downforce/data"])
    flags = ROOT / "downforce" / "data" / "spectator_flags"
    args.extend(["--add-data", str(flags) + os.pathsep + "downforce/data/spectator_flags"])
    ads = ROOT / "downforce" / "data" / "adelaide_ads"
    args.extend(["--add-data", str(ads) + os.pathsep + "downforce/data/adelaide_ads"])
    subprocess.run([*args, str(ROOT / "run.py")], check=True, cwd=ROOT)
    for library in ("pygame-ce", "numpy", "moderngl", "glcontext"):
        dist = metadata.distribution(library)
        for item in dist.files or []:
            if library == "pygame-ce" and item.name == "LGPL.txt":
                to = target / "Licences" / library / item.name
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(item.locate(), to)
            if ".dist-info/" in item.as_posix() and (
                "license" in item.name.lower() or "copying" in item.name.lower()
            ):
                to = target / "Licences" / library / Path(*item.parts[1:])
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(item.locate(), to)
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    prefix = Path(sys.base_prefix)
    for python_licence in (
        prefix / "LICENSE.txt",
        prefix / "lib" / version / "LICENSE.txt",
        prefix / "share" / "doc" / version / "copyright",
    ):
        if python_licence.is_file():
            dest = target / "Licences" / "Python.txt"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(python_licence, dest)
            break
    shutil.copyfile(ROOT / "README.md", target / "Read me.txt")
    guides = (
        "README.md",
        "DOWNFORCE - Game Design.md",
        "DOWNFORCE - Design Q&A.md",
        "DOWNFORCE - 3D Transition Plan.md",
        "downforce/data/campaign.json",
        "examples/harbour-gp1.json",
        "tools/track_designer.md",
        "circuits/Sussy_Circuit_II.json",
        "circuits/Adelaide_1995.md",
    )
    for source in [*(ROOT / name for name in guides), *sorted((ROOT / "docs").glob("*.md"))]:
        dest = target / source.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
    shutil.copyfile(ROOT / "LICENSE", target / "LICENSE")
    print("Build complete", target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, help="Parent directory for versioned builds")
    build(parser.parse_args().output_root)
