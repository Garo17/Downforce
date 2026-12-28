"""Alternative pit geometry for the 1989 Wren service animation."""

from functools import lru_cache

import numpy as np

from . import catgirl_uniform
from .car_mesh import _Mesh
from .catgirl_faces import PORTRAITS, face
from .catgirl_hair import hair
from .constructors_1989 import GOLD
from .crew_rig import PETITE as SIZE
from .human_heads import Head, _headset


@lru_cache(maxsize=16)
def _head(role, colour, accent):
    look = PORTRAITS[role]
    mesh = _Mesh()
    face(mesh, role)
    hair(mesh, role, look, -1 if role == "chief" else 1)
    if role == "chief":
        _headset(mesh, Head(look.skin, look.hair, earcup=colour, trim=accent, microphone=True))
    # Keep the face readable and the headset close to the listening glove.
    return _finish_head(mesh, size=0.97, seat=-0.012)


def _finish_head(mesh, *, size=1.0, seat=-0.014):
    data = mesh.finish().copy()
    # Slightly broader silhouettes keep the eyes and ear tips distinct at
    # pit-camera distance. Seat the jaw a little lower on the common neck.
    scale = np.array((0.001085, 0.001, 0.001035)) * size
    data[:, :3] *= scale
    data[:, 2] += seat
    data[:, 3:6] /= scale
    data[:, 3:6] /= np.linalg.norm(data[:, 3:6], axis=1, keepdims=True)
    data.setflags(write=False)
    return data


def _mirror(mesh):
    """Mirror the side part and fur, reversing triangle winding for glTF."""
    data = mesh.reshape(-1, 3, 10)[:, ::-1].copy().reshape(-1, 10)
    data[:, (0, 3)] *= -1
    data.setflags(write=False)
    return data


@lru_cache(maxsize=32)
def _assemble(role, colour, branded, alternate, accent):
    parts = catgirl_uniform.body(role, colour, branded, accent, SIZE).copy()
    head = _head(role, colour, accent)
    tail = catgirl_uniform.tail_mesh(role, SIZE)
    if alternate != (role == "gun"):
        tail = _mirror(tail)
    if alternate:
        head = _mirror(head)
    torso = np.concatenate((parts.pop("torso"), tail))
    torso.setflags(write=False)
    return {"torso": torso, "head": head, **parts}


def rig(role, colour, branded=True, variant=None, *, accent=GOLD):
    """Keep the skeleton and palm, sole and chin anchors of crew_rig.pose."""
    return _assemble(role, colour, branded, variant in ("alternate", "fresh_alt"), accent)
