"""Discardable, numeric-only assets for the 26-car Adelaide renderer.

Keep one generation per asset. Signatures cover the actual course, artwork
and generators. Missing, stale and unreadable entries use the normal builders.
"""

import hashlib
import os
import sys
from contextlib import suppress
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile

import numpy as np
import pygame as pg


def _folder():
    if getattr(sys, "frozen", False) or os.getenv("DOWNFORCE_HOME"):
        from .app import data_dir

        return data_dir() / "cache" / "adelaide"
    return Path(__file__).resolve().parents[1] / "build" / "cache" / "adelaide"


def _signature(track):
    digest = hashlib.blake2b(digest_size=16)
    digest.update(f"2:{pg.version.ver}:{track.reverse}:{track.wall_gap}".encode())
    parody = getattr(track, "adelaide_parody", False)
    digest.update(str(parody).encode())
    for data in (
        track.cells,
        track._base,
        track.route,
        track.timing_widths,
        track.layers["height"],
    ):
        value = np.ascontiguousarray(data)
        digest.update(str((value.shape, value.dtype)).encode())
        digest.update(value)
    folder = Path(__file__).parent
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).stat()
        digest.update(f"{exe.st_size}:{exe.st_mtime_ns}".encode())
    else:
        # Rendering, UI and audio edits do not invalidate baked geometry.
        patterns = (
            "adelaide*.py",
            "*mesh*.py",
            "cockpit_wheel.py",
            "pit_board*.py",
            "goldstone.py",
            "scenery.py",
            "spectator*.py",
            "constructors_1989.py",
            "driver_1989_suit.py",
            "steering_1989.py",
            "terrain.py",
            "human*.py",
            "crew_heads.py",
            "crew_tools.py",
            "rescue*.py",
            "track*.py",
            "draw.py",
        )
        for source in sorted({p for pattern in patterns for p in folder.glob(pattern)}):
            digest.update(source.name.encode())
            digest.update(source.read_bytes())
        if parody:
            from .adelaide_parody import ART_DIR

            for image in sorted(ART_DIR.glob("*.png")):
                digest.update(image.name.encode())
                digest.update(image.read_bytes())
    return digest.hexdigest()


def rgb(image):
    return np.frombuffer(pg.image.tobytes(image, "RGB"), "u1").reshape(
        image.get_height(), image.get_width(), 3
    )


def model(gpu, label, build, *args, count=1):
    """Only cache rest meshes. Mutable buffers, poses and transforms stay live."""
    cache = getattr(gpu, "grid_cache", None)
    if not cache:
        return build(*args)
    arrays = cache.load(label, count)
    if arrays is None:
        result = build(*args)
        arrays = (result,) if count == 1 else result
        cache.save(label, *arrays)
    return arrays[0] if count == 1 else arrays


class GridCache:
    def __init__(self, folder, signature):
        self.folder = folder
        self.signature = signature

    @classmethod
    def for_track(cls, track):
        try:
            return cls(_folder(), _signature(track))
        except (OSError, KeyError):
            return cls(None, "")

    def load(self, name, count):
        if self.folder is None:
            return None
        try:
            path = self.folder / (name + ".npz")
            # Own the stream even when NumPy cannot open a truncated ZIP.
            with path.open("rb") as stream, np.load(stream, allow_pickle=False) as archive:
                if archive["version"].item() != self.signature:
                    return None
                return tuple(archive[f"arr_{i}"] for i in range(count))
        except (OSError, KeyError, EOFError, TypeError, ValueError, BadZipFile):
            return None

    def save(self, name, *arrays):
        if self.folder is None:
            return
        temp = None
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=self.folder, delete=False) as stream:
                temp = Path(stream.name)
                # Uncompressed for fast reads. The NPZ directory supplies a CRC for each array.
                np.savez(stream, *arrays, version=self.signature)
            temp.replace(self.folder / (name + ".npz"))
        except OSError:
            # Read-only installations and full drives must remain playable.
            self.folder = None
        finally:
            if temp is not None:
                with suppress(OSError):
                    temp.unlink()

    def array(self, name, build):
        hit = self.load(name, 1)
        if hit is not None:
            return hit[0]
        value = build()
        self.save(name, value)
        return value
