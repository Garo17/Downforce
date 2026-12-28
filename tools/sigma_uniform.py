"""Tailor SIGMA's 1989 Grand Prix rig for Wren #07.

Run with bpy 4.2, NumPy and Pillow. The input .blend is the original packed
Grand Prix rig. All pattern dimensions below are in millimetres, in bind pose.
"""

import argparse
import os
import sys
from math import pi, tau
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Vector
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from downforce.wren import AQUA, CORD, GOLD, INDIGO, INK, IVORY, LETTERS, SATIN, VIOLET

SIZE = 2048


def wordmark(word):
    art = Image.new("L", (1280, 200))
    draw = ImageDraw.Draw(art)
    cursor = 0
    for glyph in word:
        width = 0
        for i, path in enumerate(LETTERS[glyph]):
            points = []
            for pair in path.split():
                x, y = map(float, pair.split(","))
                points.append((cursor + 20 * x + 3 * (10 - y), 20 * y))
                width = max(width, x)
            draw.polygon(points, 255 if not i else 0)
        cursor += 20 * width + 28
    return np.asarray(art.crop(art.getbbox()))[::-1]


def rounded(x, y, w, h, r):
    dx, dy = abs(x) - w / 2 + r, abs(y) - h / 2 + r
    return (
        np.hypot(np.maximum(dx, 0), np.maximum(dy, 0))
        + np.minimum(np.maximum(dx, dy), 0)
        - r
    )


def ridge(distance, width):
    """Soft profile across a welt, a pressed fold or a contact shadow."""
    return np.exp(-np.minimum((distance / width) ** 2, 24))


class Cloth:
    """Work in the continuous pattern, including across the centre back seam."""

    def __init__(self, shape, base=INDIGO):
        self.rgb = np.full((*shape, 3), base, dtype="f4")
        self.loft = np.zeros(shape, "f4")
        self.light = np.ones(shape, "f4")

    def dye(self, mask, colour):
        self.rgb[mask] = colour

    def cover(self, distance):
        """Feather out the underlying stitchwork where a new piece overlaps it."""
        exposed = np.clip(0.5 + distance / 6, 0, 1)
        self.loft *= exposed
        self.light = 1 + (self.light - 1) * exposed

    def seam(self, distance, depth=0.4):
        # The needle pulls both pieces down into the seam allowance.
        self.loft -= 1.65 * depth * ridge(distance, 2.2)
        self.light -= depth * ridge(distance, 0.93)
        self.light += depth * 0.28 * ridge(distance - 1.7, 0.85)

    def fold(self, distance, width, strength=1):
        # Fabric gathers on one side of a crease and falls away on the other.
        trough = ridge(distance, width)
        self.loft += (
            strength
            * width
            * (0.46 * ridge(distance - 1.5 * width, width * 1.4) - 0.34 * trough)
        )
        self.light -= strength * 0.19 * trough

    def pad(self, d, rise=1.5):
        """Raised appliqué with a rolled edge and a narrow shadow underneath."""
        self.cover(d)
        self.loft += rise * np.clip(0.5 - d / 3, 0, 1)
        self.light -= 0.34 * ridge(d - 1.1, 2.1)
        self.light += 0.17 * ridge(d + 1.4, 0.82)

    def quilting(self, d, pitch, weight=1):
        """A padded channel, with the stitching sunk between its two rolls."""
        offset = (d + pitch * 0.5) % pitch - pitch * 0.5
        self.loft -= weight * 0.088 * pitch * ridge(offset, pitch * 0.19)
        self.light -= weight * (0.22 * ridge(offset, 0.94) + 0.09 * ridge(offset, 3))

    def stitch(self, across, along, strength=1):
        # Short lengths of lighter thread with a recessed needle hole at each end.
        thread = np.clip(1.2 - abs(across), 0, 1)
        dash = np.clip(2.65 - abs(along % 4.5 - 2.25) * 1.8, 0, 1)
        self.light += strength * thread * (0.28 * dash - 0.19)
        self.rgb += (strength * thread * dash * 32)[..., None]

    def letters(self, x, y, w, h, word, ink):
        logo = wordmark(word)
        # Supersample the ink in pattern space. In particular, neither half
        # of the back mark can be rounded to whole pixels independently.
        mask = (abs(x) < w / 2 + 1) & (abs(y) < h / 2 + 1)
        dx = np.gradient(x, axis=1)[mask] / w
        dy = np.gradient(y, axis=0)[mask] / h
        fx, fy = x[mask] / w + 0.5, y[mask] / h + 0.5
        offsets = (-0.375, -0.125, 0.125, 0.375)
        coverage = np.zeros_like(fx)
        for sy in offsets:
            i = np.floor((fy + sy * dy) * logo.shape[0]).astype(int)
            for sx in offsets:
                j = np.floor((fx + sx * dx) * logo.shape[1]).astype(int)
                inside = (i >= 0) & (j >= 0) & (i < logo.shape[0]) & (j < logo.shape[1])
                coverage[inside] += logo[i[inside], j[inside]] / (255 * 16)
        self.rgb[mask] += coverage[:, None] * (ink - self.rgb[mask])

    def patch(self, x, y, w, h, base, trim=CORD):
        d = rounded(x, y, w, h, 5)
        self.pad(d)
        self.dye(d <= 0, INK)
        self.dye((d < -1.2) & (d > -3), trim)
        self.dye(d < -3, base)
        self.light += 0.09 * np.sin(2.2 * (x + y)) * (abs(d + 2) < 1)
        self.stitch(d + 4.5, x + y)

    def ribbon(self, d, z):
        # Match the stripe stack on the crown of the crash helmet.
        self.loft += 1.4 * np.clip((21 - abs(d)) / 5, 0, 1)
        self.dye(abs(d) < 19, IVORY)
        self.dye(abs(d) < 14, INK)
        self.dye(abs(d) < 10, AQUA)
        self.dye(abs(d) < 6.5, INK)
        self.dye(abs(d) < 4.5, VIOLET)
        self.seam(abs(d) - 19)
        self.seam(abs(d) - 22, 0.24)
        self.stitch(abs(d) - 21, z, 0.65)

    def delta(self, x, y, scale):
        x, y = x / scale, y / scale
        side = abs(x) * 1.76 + y
        ring = (side < 0.56) & (y > -0.44) & ((side > 0.29) | (y < -0.30))
        self.dye(ring, AQUA)
        self.dye(ring & (x > 0.21) & (y > -0.31), IVORY)

    def checks(self, x, y, size, cols):
        inside = (abs(x) < cols * size / 2) & (abs(y) < size)
        on = (np.floor(x / size) + np.floor(y / size)) % 2
        self.dye(inside & (on == 1), IVORY)


def jacket(c, u, z):
    angle = tau * (u - 0.5)
    x = angle * 116
    back = ((u + 0.5) % 1 - 0.5) * tau * 116
    # Contoured kidney panels, double needle quilting, bloused waist.
    side = abs(abs(x) - 182) - 56 + 0.16 * (z - 1030)
    c.dye(side < 0, INK)
    c.seam(side)
    c.seam(side - 4, 0.22)
    # Bias quilting on the stretch inserts and shaped channels at the waist.
    inset = np.clip(-side / 8, 0, 1)
    c.quilting(z + 0.74 * abs(x), 24, 0.75 * inset)
    c.quilting(z - 0.74 * abs(x), 24, 0.75 * inset)
    c.quilting(
        z + 13 * np.cos(4 * angle) - 973,
        36,
        (1 - inset) * np.clip((1014 - z) / 13, 0, 1),
    )
    c.stitch(side - 2, z, 0.72)
    # Short folds radiate from the side seam, the zip and the belt loops.
    across = np.minimum(abs(x), abs(back))
    c.fold(z - 1082 - 0.38 * across, 3.4, 1.15 * ridge(across - 115, 46))
    c.fold(z - 1057 - 0.44 * across, 5.2, 0.75 * ridge(across - 130, 40))
    c.fold(z - 968 + 0.27 * across, 3.8, ridge(across - 48, 30))
    c.fold(z - 972 - 0.28 * across, 4.1, ridge(across - 98, 41))
    c.light -= 0.36 * ridge(z - 940, 14)
    band = z - 1028 - 40 * np.sin(angle) ** 2
    c.cover(abs(band) - 25)
    c.dye(abs(band) < 25, INK)
    c.dye((band > -16) & (band < 21), IVORY)
    c.dye((band > -16) & (band < 13), AQUA)
    c.dye((band < -19) & (band > -25), VIOLET)
    c.seam(abs(band) - 25)
    c.stitch(band + 28, x)
    c.stitch(band - 23, x, 0.72)
    c.loft += 1.65 * np.clip((25 - abs(band)) / 7, 0, 1)
    c.light += 0.085 * np.sin(band / 8) * (abs(band) < 24)
    # Yoke rakes up outwards to meet the sleeve head.
    edge = z - 1135 - 20 * np.sin(angle) ** 2
    c.cover(-edge - 9)
    c.dye(edge > -9, INK)
    c.dye(edge > -5, AQUA)
    c.dye(edge > 0, IVORY)
    c.seam(edge)
    c.stitch(edge - 4, x)
    c.light -= 0.14 * ridge(edge + 11, 6)
    c.loft += 1.55 * np.clip((edge + 6) / 7, 0, 1)
    shoulder = z - 1203 + 4 * np.cos(angle * 4)
    c.seam(shoulder, 0.28)
    c.stitch(shoulder - 3, x)
    c.fold(shoulder - 5, 5, 0.56)
    c.light -= 0.26 * ridge(z - 1238, 20)
    c.light -= 0.22 * ridge(across - 142, 26) * ridge(z - 1165, 62)
    # Keep the names inside the shoulder straps in the seated pose.
    c.letters(x + 45, z - 1178, 61, 20, "WREN", INK)
    c.dye((abs(x + 45 - 0.45 * (z - 1161)) < 29) & (abs(z - 1161) < 3), GOLD)
    c.patch(x - 47, z - 1173, 71, 37, INK, SATIN)
    c.letters(x - 47, z - 1173, 58, 17, "SIGMA", IVORY)
    c.letters(x + 42, z - 1099, 47, 33, "07", IVORY)
    c.checks(x + 90, z - 1099, 8, 4)
    c.patch(x - 46, z - 1099, 60, 45, INK)
    c.delta(x - 46, z - 1099, 30)
    for i, colour in enumerate((VIOLET, AQUA, IVORY)):
        c.dye(
            (abs(x - 91 - 10 * i - 0.45 * (z - 1099)) < 3) & (abs(z - 1099) < 10),
            colour,
        )
    # Back number is centred across two ends of the UV island.
    c.letters(back, z - 1174, 158, 31, "WREN", INK)
    c.dye((abs(back - 0.48 * (z - 1150)) < 65) & (abs(z - 1150) < 3.5), GOLD)
    c.letters(back + 2, z - 1090, 116, 55, "07", AQUA)
    c.letters(back - 1, z - 1092, 116, 55, "07", IVORY)
    c.letters(back, z - 980, 91, 17, "SIGMA", IVORY)
    c.dye(abs(x) < 9, INK)
    zip_edge = abs(x) - 9
    c.loft += 1.5 * ridge(zip_edge - 2, 3.7)
    c.light -= 0.28 * ridge(zip_edge, 5)
    c.seam(zip_edge)
    c.stitch(zip_edge - 3, z)
    c.light -= 0.32 * ridge(z - 1214, 17) * ridge(x, 12)


def sleeve(c, u, z, sign):
    a = tau * u - pi / 2
    x = sign * (a - 1.07) * 53
    elbow = rounded((a - pi) * 52, z - 986, 104, 150, 41)
    c.dye(elbow < 0, INK)
    c.seam(elbow)
    c.seam(elbow + 5, 0.26)
    c.stitch(elbow + 3, x + z)
    c.quilting(
        z - 990 - 0.003 * ((a - pi) * 52) ** 2,
        14,
        1.35 * np.clip((-elbow - 6) / 5, 0, 1),
    )
    # The gathered inside of the elbow and the raised outside reinforcement
    # have different grain directions. Fade each crease before the stripe.
    front = 53 * a
    c.fold(z - 1035 - front * 0.31, 4.3, 0.8 * ridge(front - 12, 37))
    c.fold(z - 1007 + front * 0.38, 3.8, 1.35 * ridge(front, 35))
    c.fold(z - 979 - front * 0.5, 5.2, 1.12 * ridge(front - 5, 36))
    c.fold(z - 933 + front * 0.36, 4.5, ridge(front, 35))
    c.quilting(z + 8 * np.cos(2 * a), 35, 0.72 * np.clip((elbow - 1) / 10, 0, 1))
    c.ribbon(x - sign * np.clip((1050 - z) / 190, 0, 1) * 10, z)
    panel = z - 1150 + 12 * np.cos(a)
    c.cover(-panel - 8)
    c.dye(panel > -8, AQUA)
    c.dye(panel > -3, INK)
    c.dye(panel > 2, IVORY)
    c.seam(panel - 2)
    c.stitch(panel - 6, x)
    c.light -= 0.14 * ridge(panel + 9, 6)
    cap = panel - 35 - 6 * np.cos(2 * a)
    c.seam(cap, 0.23)
    c.stitch(cap - 3, x, 0.84)
    c.fold(cap + 5, 4, 0.5)
    # The shoulder crest faces slightly forward so it reads above the tub.
    r = np.hypot(x, z - 1101)
    c.pad(r - 42, 2.1)
    c.dye(r < 42, INK)
    c.dye((r < 39) & (r > 36), IVORY)
    c.dye((r < 34) & (r > 32), GOLD)
    c.stitch(r - 40.2, np.arctan2(z - 1101, x) * 40)
    c.letters(x, z - 1101, 43, 43, "Σ", AQUA)
    c.patch(x, z - 1035, 70, 33, INK)
    if sign > 0:
        c.letters(x, z - 1035, 36, 19, "07", IVORY)
    else:
        c.letters(x, z - 1035, 54, 16, "WREN", IVORY)
    # A fitted gauntlet covers the lower sleeve.
    top = z - 878 - 8 * np.cos(a)
    c.cover(top)
    c.dye(top < 0, INK)
    c.dye((top < -3) & (top > -10), IVORY)
    c.dye((top < -14) & (top > -20), AQUA)
    c.seam(top)
    c.light -= 0.29 * ridge(top - 2, 5)
    c.stitch(top + 24, x)
    c.stitch(top - 4, x, 0.82)
    c.letters(x - 10 * sign, z - 840, 62, 17, "WREN", IVORY)


def trousers(c, u, z, sign):
    x = (u - 0.25) * 412
    # Double thickness over the patella. Curve the rows over the bend.
    y = z - 506 - 0.004 * x**2
    knee = rounded(x, y, 108, 163, 34)
    c.dye(knee < 0, SATIN)
    c.pad(knee, 2.4)
    c.quilting(y, 22, 1.46 * np.clip((-knee - 7) / 6, 0, 1))
    c.seam(knee)
    c.seam(knee + 5, 0.3)
    c.stitch(knee + 3, y + x)
    c.seam(np.where(knee > 0, x, 20), 0.26)
    c.stitch(np.where(knee > 0, x + 3, 20), z, 0.64)
    c.seam((u - 0.75) * 412, 0.35)
    # Set the pocket welt above the thigh patch and roll the loose fabric
    # into the top and bottom of the knee reinforcement.
    c.light -= 0.32 * ridge(z - 908, 19)
    c.fold(z - 894 + 0.32 * x, 6, 0.8 * ridge(x + 5, 32))
    c.fold(z - 845 + 0.77 * x, 4.5, 1.05 * ridge(x - 25, 42))
    c.fold(z - 819 + 0.61 * x, 6, 0.68 * ridge(x - 37, 46))
    c.fold(z - 607 + 0.32 * x, 5, ridge(x, 43))
    c.fold(z - 408 - 0.41 * x, 6, ridge(x, 46))
    c.fold(z - 245 + 0.27 * x, 4, ridge(x, 53))
    back = (u - 0.75) * 412
    c.quilting(z - 501 + 12 * np.cos(tau * u), 18, ridge(z - 510, 69) * ridge(back, 48))
    c.fold(z - 683 + 0.43 * back, 6, 0.76 * ridge(back, 52))
    c.fold(z - 445 - 0.37 * back, 5, 0.85 * ridge(back + 20, 50))
    c.fold(z - 326 + 0.48 * back, 7, 0.66 * ridge(back - 35, 29))
    d = (u - 0.45) * 412
    c.dye((abs(d) < 32) & (z < 825), INK)
    c.ribbon(d, z)
    c.stitch(abs(d) - 26, z)
    c.seam(z - 647 + 19 * np.sin(tau * u), 0.24)
    badge = sign * (x - 10)
    if sign < 0:
        c.patch(badge, z - 718, 78, 53, INK)
        c.letters(badge, z - 718, 56, 33, "07", IVORY)
    else:
        c.patch(badge, z - 718, 62, 53, INK)
        c.delta(badge, z - 718, 36)
    c.cover(z - 221)
    c.dye(z < 221, INK)
    c.dye((z < 217) & (z > 211), AQUA)
    c.seam(z - 221)


def gloves(c, x, z):
    # Outer backs on the left of the island, suede palms on the right.
    palm = x > 37
    x = np.where(palm, x - 74, x)
    c.dye(palm, (36, 34, 47))
    c.quilting(z + 0.01 * x**2, 13, 1.18)
    # Padded palm heel with offset rows of rubber grip dots.
    grip = rounded(x, z - 748, 53, 48, 13)
    c.dye(palm & (grip < 0), INK)
    c.seam(np.where(palm, grip, 20), 0.36)
    c.stitch(np.where(palm, grip + 2, 20), x + z, 0.65)
    dots = np.hypot((x + 2 * (z // 4)) % 4 - 2, z % 4 - 2)
    c.dye(palm & (grip < -4) & (dots < 1.05), SATIN)
    c.light -= 0.42 * ridge(z - 779, 6)
    c.dye((~palm) & (z < 716) & (z > 711), AQUA)
    c.dye((~palm) & (z < 710) & (z > 707), IVORY)
    # Wrap the knuckle pad down on the little finger side.
    edge = rounded(x, z - 752 + 0.12 * x, 39, 45, 9)
    edge = np.where(palm, 100, edge)
    c.pad(edge)
    c.dye(edge < 0, AQUA)
    c.dye(edge < -3, IVORY)
    c.seam(edge)
    c.stitch(edge + 2, x + z, 0.75)
    c.letters(np.where(palm, 100, x), z - 753, 23, 23, "Σ", INK)
    c.dye((z > 774) & (z < 780), VIOLET)


def boot(c, x, z, facing):
    c.dye(z < 36, INK)
    c.seam(z - 36)
    c.dye((z < 147) & (z > 135), AQUA)
    c.seam(z - 148)
    # Suede toe and a swept two-tone flash tucked into the heel counter.
    d = z - 64 - 0.45 * x
    c.dye(abs(d) < 13, IVORY)
    c.dye(abs(d) < 8, AQUA)
    c.dye((d < -16) & (d > -21) & (z > 26), VIOLET)
    c.seam(abs(d) - 14, 0.32)
    c.stitch(d - 17, x)
    c.cover(x + 105)
    c.dye(x < -105, INK)
    c.seam(x + 105)
    c.stitch(x + 101, z)
    c.light -= 0.27 * ridge(z - 155, 13)
    c.light -= 0.26 * ridge(z - 16, 10)
    c.fold(z - 65 - 0.28 * x, 3.5, 0.82 * ridge(x + 22, 22))
    r = np.hypot(x - 4, z - 106)
    c.pad(r - 20)
    c.dye(r < 20, INK)
    c.dye(abs(r - 18) < 0.8, GOLD)
    c.letters((x - 4) * facing, z - 106, 24, 24, "Σ", IVORY)


def points(mesh, field="co"):
    data = np.empty((len(mesh.vertices), 3), "f4")
    mesh.vertices.foreach_get(field, data.ravel())
    return data


def fit_sleeve(mesh, sign):
    p = points(mesh) * 1000
    x, y, z = p.T
    # Take in the bulky knit cuff, keeping the rows of ribbing in register.
    taper = np.interp(
        z, (781, 786, 814, 843, 870, 891), (0.58, 0.74, 0.89, 0.77, 0.92, 1)
    )
    x[:] = 195 * sign + (x - 195 * sign) * taper
    y[:] = 8 + (y - 8) * (0.12 + 0.88 * taper)
    z[:] -= np.clip((812 - z) / 29, 0, 1) * 7
    mesh.vertices.foreach_set("co", (p / 1000).ravel())
    mesh.update()


def fit_glove(mesh):
    p = points(mesh)
    z = p[:, 2] * 1000
    # A thin layer over the articulated fingers, padded across the back and wrist.
    thickness = np.interp(z, (716, 735, 760, 779, 800), (0.75, 1.8, 2.1, 4.8, 5.5))
    p += points(mesh, "normal") * (0.001 * thickness[:, None])
    mesh.vertices.foreach_set("co", p.ravel())
    mesh.update()


def project(mesh, tile, x, z, *, palm=None, faces=None):
    """Project in bind space. The UVs then follow the original joint weights."""
    pixels = np.empty((len(mesh.loops), 2), "f4")
    uv = mesh.uv_layers.active.data
    uv.foreach_get("uv", pixels.ravel())
    vertex = np.empty(len(mesh.loops), "i4")
    mesh.loops.foreach_get("vertex_index", vertex)
    idx = (
        np.arange(len(vertex))
        if faces is None
        else np.array([i for f in mesh.polygons if faces(f) for i in f.loop_indices])
    )
    l, b, w, h = tile
    vx = x[vertex[idx]]
    if palm is not None:
        vx += np.repeat(palm, [p.loop_total for p in mesh.polygons])
    pixels[idx, 0] = (l + 6.5 + (w - 13) * vx) / SIZE
    pixels[idx, 1] = (b + 6.5 + (h - 13) * z[vertex[idx]]) / SIZE
    uv.foreach_set("uv", pixels.ravel())


def shade(mesh, count, tree):
    """Soft cel light with short occlusion rays inside the folds."""
    n = points(mesh, "normal")[:count]
    key = n @ (-0.39, -0.59, 0.71)
    bounce = n @ (0.77, 0.49, 0.40)
    tone = 0.74 + 0.21 * key + 0.09 * n[:, 2] + 0.28 * np.maximum(bounce, 0) ** 4
    tone += 0.13 * np.clip(3 * key + 0.26, 0, 1)
    tone += 0.1 * np.clip(4 * key - 2, 0, 1)
    t = (np.arange(12) + 0.5) / 12
    a = np.arange(12) * 2.4
    rays = [
        Vector(v)
        for v in zip(np.sqrt(t) * np.cos(a), np.sqrt(t) * np.sin(a), np.sqrt(1 - t))
    ]
    up = Vector((0, 0, 1))
    for i in range(count):
        v = mesh.vertices[i]
        source = v.co + 0.0002 * v.normal
        turn = up.rotation_difference(v.normal)
        for ray in rays:
            distance = tree.ray_cast(source, turn @ ray, 0.032)[3]
            if distance is not None:
                tone[i] -= 0.032 * (1 - distance / 0.032)
    return tone


def weave(pixels, tile, cloth, light):
    l, b, w, h = tile
    i, j = np.ogrid[: h - 12, : w - 12]
    rng = np.random.default_rng(89 + 3 * l + b)
    # Short-range shading stays with the garment as the driver moves.
    # Model only the small relief here. The scene lights the whole figure.
    dy, dx = np.gradient(cloth.loft)
    relief = (0.43 * dx - 0.89 * dy) / np.sqrt(0.36 + dx**2 + dy**2)
    # Diagonal twill over a quieter cross thread. Keep its mean neutral as
    # the game downsamples the source atlas and builds the mip chain.
    grain = rng.standard_normal(cloth.light.shape, dtype="f4") * 0.021
    grain += 0.032 * np.sin(1.42 * i + 1.98 * j) + 0.017 * np.cos(2.28 * i - 0.74 * j)
    pale = np.clip((cloth.rgb.max(axis=2) - 125) / 98, 0, 1)
    light = np.asarray(light, "f4")
    light = 0.88 + (light - 0.88) * 1.13
    light -= 0.74 * pale * np.maximum(0, light - 0.81)
    tone = light * cloth.light + grain + (0.36 - 0.16 * pale) * relief
    rgb = cloth.rgb * np.maximum(0.19, tone)[..., None]
    # Cool reflected light in the folds, satin glints on the high threads.
    rgb += np.maximum(0, 0.96 - tone)[..., None] * (2, 5, 12)
    rgb += np.maximum(0, tone - 0.9)[..., None] * (24, 24, 29)
    pixels[b : b + h, l : l + w] = np.pad(
        rgb.clip(0, 255), ((6, 6), (6, 6), (0, 0)), mode="edge"
    )


def grid(tile):
    _, _, w, h = tile
    v, u = np.mgrid[0 : 1 : complex(h - 12), 0 : 1 : complex(w - 12)].astype("f4")
    return u, v


def webbing(parts, pixels):
    """Use the spare strip beside the tabs for the belt, collar and hardware."""
    # Front to centre back on each half, keeping the edges joined at the sides.
    belt = parts["Belt"]
    x, y, z = points(belt).T * 1000
    angle = np.arctan2(x / 107, -(y + 2) / 88)
    tile = (576, 1924, 608, 116)
    u, v = grid(tile)
    c = Cloth(u.shape, (32, 32, 49))
    along, across = 304 * u, 40 * v - 20
    c.light += 0.09 * np.cos(tau * along / 2.6) + 0.16 * across / 20
    c.light -= 0.46 * ridge(abs(across) - 15, 3)
    c.stitch(abs(across) - 11, along, 0.85)
    c.seam(abs(across) - 13)
    c.light -= 0.52 * ridge(along - 24, 5)
    for centre in (51, 152, 258):
        c.light -= 0.4 * ridge(along - centre, 13)
    weave(pixels, tile, c, 0.98)
    project(belt, tile, abs(angle) / pi, (z - 909) / 40, faces=lambda f: f.index < 360)

    # Six reinforced keepers. Unwrap each over its own centre line so the
    # bartacks sit across the tape on the hips as well as the front.
    tile = (1184, 1924, 96, 116)
    u, v = grid(tile)
    c = Cloth(u.shape, INDIGO)
    s, t = 24 * u - 12, 50 * v - 25
    c.seam(abs(s) - 7.8)
    c.stitch(abs(s) - 6, t, 0.7)
    c.loft += 1.6 * ridge(t, 11)
    c.light -= 0.45 * ridge(abs(t) - 18, 5)
    c.dye((abs(s) < 6) & (abs(t + 14) < 1.4), GOLD)
    c.stitch(t - 15, s)
    weave(pixels, tile, c, 1)
    for start in range(1080, 1260, 30):
        ids = [i for f in belt.polygons[start : start + 30] for i in f.vertices]
        offset = angle - (angle[ids].max() + angle[ids].min()) * 0.5
        project(
            belt,
            tile,
            np.clip(0.5 + offset * 4, 0, 1),
            (z - 904) / 50,
            faces=lambda f, i=start: i <= f.index < i + 30,
        )

    # Warm and cool reflections break across the bevel of the alloy clasp.
    tile = (1280, 1924, 184, 116)
    u, v = grid(tile)
    c = Cloth(u.shape, (184, 176, 166))
    s, t = 56 * u - 28, 44 * v - 22
    edge = rounded(s, t, 50, 37, 5)
    c.light += 0.26 * np.sin(0.18 * s - 0.22 * t) + 0.24 * ridge(s + t - 9, 2)
    c.light += 0.32 * ridge(edge + 1, 1.2) - 0.45 * ridge(edge + 4, 1)
    c.light += 0.24 * ridge(t - 2, 1) - 0.43 * ridge(t + 2, 1)
    weave(pixels, tile, c, 0.99)
    project(belt, tile, (x + 28) / 56, (z - 907) / 44, faces=lambda f: f.index >= 1310)

    collar = parts["Collar"]
    tile = (1464, 1924, 576, 116)
    u, v = grid(tile)
    c = Cloth(u.shape, INK)
    s, t = u * 170, v * 50 - 28
    c.light += 0.095 * np.sin(2.45 * s) - 0.38 * ridge(t - 12, 4)
    c.light -= 0.24 * ridge(s - 26, 6)
    c.seam(abs(t) - 12)
    c.stitch(abs(t) - 9, s, 0.8)
    weave(pixels, tile, c, 1.14)
    x, y, z = points(collar).T * 1000
    angle = np.arctan2(abs(x), -y - 10)
    project(
        collar,
        tile,
        angle / pi,
        (z - 1222 + 3 * np.cos(angle)) / 50,
        faces=lambda f: f.index < 528,
    )


def tabs(parts, pixels):
    # Two free swatch slots. Map the tops of the pull straps and collar tab
    # independently of the raised piping, snap fasteners and backing fabric.
    tile = (0, 1924, 336, 116)
    u, v = grid(tile)
    c = Cloth(u.shape, INK)
    x, y = 86 * u, 38 * v - 19
    c.stitch(abs(y) - 15, x)
    c.seam(abs(y) - 17)
    c.dye((x > 52) & (x < 67), AQUA)
    c.dye((x > 69) & (x < 76), GOLD)
    c.dye((x > 49) & (x < 52), IVORY)
    weave(pixels, tile, c, 0.94)
    coat = parts["Jacket"]
    x, y, _ = points(coat).T * 1000
    project(
        coat,
        tile,
        (abs(x) - 52) / 86,
        (y + 24) / 38,
        faces=lambda f: 6229 <= f.index < 6285 or 6531 <= f.index < 6587,
    )

    tile = (336, 1924, 240, 116)
    u, v = grid(tile)
    x, z = 70 * u - 42, 32 * v - 16
    c = Cloth(u.shape, INDIGO)
    c.light -= 0.46 * ridge(np.hypot(x - 12, z), 6)
    c.light += 0.18 * np.sin(0.15 * z)
    c.stitch(abs(z) - 8, x)
    for i, colour in enumerate((VIOLET, AQUA, IVORY)):
        c.dye((abs(x + 24 - i * 7 - z * 0.4) < 2.4) & (abs(z) < 5.5), colour)
    weave(pixels, tile, c, 0.98)
    collar = parts["Collar"]
    x, _, z = points(collar).T * 1000
    project(
        collar,
        tile,
        (x + 42) / 70,
        (z - 1232) / 32,
        faces=lambda f: 1584 <= f.index < 1612,
    )


def tailor():
    parts = {
        o.name.removeprefix("Grand Prix | "): o.data
        for o in bpy.data.objects
        if o.name.startswith("Grand Prix | ")
    }
    material = parts["Jacket"].materials[0]
    sampler = next(n for n in material.node_tree.nodes if n.type == "TEX_IMAGE")
    if sampler.image.name != "Grand Prix 1989 | woven panels and patches":
        raise ValueError("Expected the original 1989 Grand Prix UV layout")
    # Retain the small islands used for hardware, piping and the zip.
    rgba = np.empty((SIZE, SIZE, 4), "f4")
    sampler.image.pixels.foreach_get(rgba.ravel())
    pixels = np.rint(rgba[:, :, :3] * 255).astype("u1")
    webbing(parts, pixels)
    tabs(parts, pixels)
    glove_tile = (1536, 672, 512, 480)
    u, v = grid(glove_tile)
    cloth = Cloth(u.shape, INK)
    gloves(cloth, 148 * u - 37, 665 + 145 * v)
    weave(pixels, glove_tile, cloth, 0.95)
    # The toe points the same way on both shoes, the lettering faces the viewer.
    boot_tiles = {1: (1536, 1152, 512, 272), -1: (1536, 1424, 512, 272)}
    for facing, tile in boot_tiles.items():
        u, v = grid(tile)
        cloth = Cloth(u.shape)
        boot(cloth, 240 * u - 160, 180 * v, facing)
        weave(pixels, tile, cloth, 0.96)

    panels = [("Jacket", (0, 0, 1192, 672), 60, 88, 0)]
    for side, sign in (("R", -1), ("L", 1)):
        arm = "Sleeve." + side
        fit_sleeve(parts[arm], sign)
        hand = bpy.data.objects["Hand | palm and fingers." + side].data
        fit_glove(hand)
        hand.materials[0] = material
        _, y, z = points(hand).T * 1000
        palm = np.array([0.5 if p.normal.x * sign < 0 else 0 for p in hand.polygons])
        project(
            hand, glove_tile, ((y - 5) * sign + 37) / 148, (z - 665) / 145, palm=palm
        )
        shoe = parts["Boot." + side]
        _, y, z = points(shoe).T * 1000
        for facing, tile in boot_tiles.items():
            # The upper sits between the moulded sole and the suede overlays.
            project(
                shoe,
                tile,
                (y + 160) / 240,
                z / 180,
                faces=lambda f, s=sign, d=facing: (
                    262 <= f.index < 1304 and (f.center.x > s * 0.094) == (d > 0)
                ),
            )
        panels += [
            (arm, (1192 if sign < 0 else 1620, 0, 428, 672), 71, 52, sign),
            (
                "Trousers." + side,
                (0 if sign < 0 else 768, 672, 768, 1024),
                109,
                57,
                sign,
            ),
        ]

    positions, triangles = [], []
    for mesh in parts.values():
        base = len(positions)
        positions.extend(v.co.copy() for v in mesh.vertices)
        triangles.extend(
            tuple(base + i for i in t.vertices) for t in mesh.loop_triangles
        )
    tree = BVHTree.FromPolygons(positions, triangles, all_triangles=True)
    for name, tile, rows, cols, sign in panels:
        u, v = grid(tile)
        cloth = Cloth(u.shape)
        if name == "Jacket":
            jacket(cloth, u, 924 + 320 * v)
        elif name.startswith("Sleeve"):
            sleeve(cloth, u, 816 + 404 * v, sign)
        else:
            trousers(cloth, u, 185 + 752 * v, sign)
        levels = shade(parts[name], rows * cols, tree).reshape(rows, cols)
        if not name.startswith("Trousers"):
            levels = np.column_stack((levels, levels[:, 0]))
        # Interpolate at the vertex grid intersections, including the seam.
        y, x = v * (rows - 1), u * (levels.shape[1] - 1)
        i, j = (
            y.astype(int).clip(max=rows - 2),
            x.astype(int).clip(max=levels.shape[1] - 2),
        )
        lo = levels[i, j] * (1 - x + j) + levels[i, j + 1] * (x - j)
        hi = levels[i + 1, j] * (1 - x + j) + levels[i + 1, j + 1] * (x - j)
        weave(pixels, tile, cloth, lo * (1 - y + i) + hi * (y - i))

    image = bpy.data.images.new("Grand Prix 1989 | Wren 07", SIZE, SIZE, alpha=False)
    rgba[:, :, :3] = pixels / 255
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()
    sampler.image = image
    bpy.context.view_layer.update()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument(
        "--glb", action="store_true", help="also export the rigged wardrobe"
    )
    args = parser.parse_args()
    source, destination = args.source.resolve(), args.destination.resolve()
    if destination == source or destination.suffix.lower() != ".blend":
        parser.error("Use a separate destination .blend file")
    bpy.ops.wm.open_mainfile(filepath=str(source), use_scripts=False, load_ui=False)
    tailor()
    bpy.ops.object.select_all(action="DESELECT")
    rig = bpy.data.objects["SIGMA | pose rig"]
    bpy.context.view_layer.objects.active = rig
    # Open on the complete uniform, leaving the artist's cameras intact.
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.overlay.show_overlays = False
            view.shading.type = "MATERIAL"
            view.region_3d.view_perspective = "ORTHO"
            view.region_3d.view_location = (0, 0, 0.77)
            view.region_3d.view_distance = 2.6
            view.region_3d.view_rotation = Euler((1.52, 0, -0.28)).to_quaternion()
    bpy.context.preferences.filepaths.save_version = 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    result = bpy.ops.wm.save_as_mainfile(
        filepath=str(destination), compress=True, copy=True
    )
    if result != {"FINISHED"}:
        raise RuntimeError(f"Could not save {destination}")
    if args.glb:
        rig.select_set(True)
        for obj in bpy.context.scene.objects:
            if obj.name.startswith(("Grand Prix | ", "Hand | ")):
                obj.select_set(True)
        result = bpy.ops.export_scene.gltf(
            filepath=str(destination.with_suffix(".glb")),
            export_format="GLB",
            use_selection=True,
            export_animations=False,
            export_cameras=False,
            export_lights=False,
            export_skins=True,
            export_morph=False,
        )
        if result != {"FINISHED"}:
            raise RuntimeError("Could not export the wardrobe")


if __name__ == "__main__":
    main()
    # The standalone Windows bpy 4.2 wheel can crash during interpreter
    # teardown after glTF export. Both synchronous writers have closed here.
    if sys.platform == "win32" and not bpy.app.binary_path:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(0)
