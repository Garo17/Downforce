"""Red's open team jacket, fitted in centimetres to the relaxed Grid Red V rig."""

from math import cos, exp, pi, sin

import bpy
import numpy as np


# Height, half-width, front depth, back depth, half-opening. The last rows
# taper over the shoulders to the neck. The hem sits above the moving hips.
SHELL = [
    (117, 14.5, 12.4, 10.7, 8.7),
    (120, 14.8, 13.0, 11.2, 8.9),
    (123, 15.9, 13.6, 11.7, 9.6),
    (127, 16.3, 14.9, 12.2, 10.5),
    (130, 17.1, 17.1, 12.7, 11.8),
    (133, 18.0, 19.5, 12.7, 12.9),
    (136, 18.3, 20.1, 12.8, 13.5),
    (139, 18.5, 19.3, 12.5, 13.5),
    (142, 18.9, 17.2, 12.0, 12.7),
    (145, 19.1, 14.6, 11.4, 11.1),
    (148, 18.8, 12.1, 10.4, 9.0),
    (150, 17.0, 10.4, 9.2, 7.5),
    (151, 14.4, 9.4, 8.0, 6.4),
    (152, 10.0, 8.0, 7.1, 5.2),
    (153, 7.4, 7.1, 6.9, 4.8),
    (155, 7.9, 7.7, 7.5, 5.4),
]
# The cuffs are pushed up to the middle of the forearms.
# Height, lateral centre, fore-aft centre, radius.
SLEEVE = [
    (108, 20.3, 0.1, 4.45), (111, 19.8, 0.6, 4.9),
    (112, 19.6, 0.7, 5.8), (114, 19.4, 1.0, 6.0),
    (117, 19.0, 1.4, 5.7), (120, 18.7, 1.6, 5.6),
    (124, 18.4, 0.9, 5.8), (128, 18.1, 0.5, 6.2),
    (134, 17.9, 0.3, 6.6), (139, 17.4, 0.1, 7.1),
    (144, 16.3, 0.1, 7.4), (146, 15.5, 0.1, 7.0),
    (148, 15.1, 0.0, 6.1), (150, 14.6, 0.0, 4.6),
    (151, 14.1, 0.0, 3.4), (152, 13.5, 0.0, 0.15),
]
IVORY, NAVY, TEAL, RED, SEAM = range(5)


def _ease(x, a, b):
    t = min(1, max(0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _torso(z):
    chest = _ease(z, 123, 138)
    return {"chest": chest, "spine": 1 - chest}


def _sleeve(z, side):
    suffix = ".L" if side > 0 else ".R"
    elbow = _ease(z, 124, 114)
    cap = _ease(z, 140, 151)
    return {
        "forearm" + suffix: elbow,
        "upper_arm" + suffix: 1 - elbow - cap,
        "clavicle" + suffix: cap * 0.78,
        "chest": cap * 0.22,
    }


def _shell_row(z):
    levels, *columns = np.asarray(SHELL).T
    width, front, rear, opening = (np.interp(z, levels, col) for col in columns)
    start = np.arcsin(opening / width)
    # Two narrow rows at the open edges form the zip tape and piping.
    angles = np.linspace(start + 0.075, pi, 31)
    angles = [start, start + 0.031, *angles]
    for i, angle in enumerate(angles):
        fall = _ease(z, 123, 143) * _ease(z, 151, 146)
        # Ease above the ribbed waistband, with long folds hanging from
        # the armscye and shallow diagonal creases across the back.
        fullness = _ease(z, 131, 122)
        fold = _ease(z, 120, 123) * _ease(z, 148, 131)
        ridge = z - 123.5 - 1.6 * cos(3 * angle)
        pleat = fullness * (.72 + .36 * _ease(z, 120, 122))
        pleat += fold * (
            .37 * sin(angle * 10 + z * .15) + .18 * sin(17 * angle - z * .31)
            + .40 * exp(-.58 * ridge**2) - .26 * exp(-.68 * (ridge - 1.45)**2)
        )
        pleat += .32 * exp(-((z - 120.9) / .48) ** 2)
        pleat += .20 * exp(-((z - 152.6) / .65) ** 2)
        x = (width + pleat) * sin(angle)
        y = -(front if angle < pi / 2 else rear) * cos(angle)
        y -= (0.45 * fall + pleat + .24 * fullness) * cos(angle)
        # A shallow, curved yoke seam catches the light above the folds.
        back = _ease(angle, 1.63, 2.25)
        seam = z - 141 + 2.3 * cos(angle) ** 2
        y += back * (.16 * exp(-((seam - .42) / .48) ** 2)
                     - .10 * exp(-((seam + .29) / .46) ** 2))
        y += back * fold * .26 * sin(.74 * (z - 128) - 3.4 * cos(2 * angle))
        if i < 2:
            y -= 0.24
        h = z - cos(angle) * (1.05 * _ease(z, 151, 155) + 1.15 * _ease(z, 127, 118))
        if i == 0:
            # Turn the facing inward, hiding the reverse of the sleeve
            # stripe even when the camera looks along the opening.
            yield x * 0.77, y * 0.74, h
            yield x - 0.20, y + 0.38, h
        yield x, y, h


def _arm_row(z, side):
    levels, *columns = np.asarray(SLEEVE).T
    x, y, radius = (np.interp(z, levels, col) for col in columns)
    for a in np.arange(36) * pi / 18:
        # Soft rolls of pushed-up fabric collect above the tighter cuff.
        spread = _ease(z, 111, 112.7) * _ease(z, 129, 118)
        ridge = z - 113.5 + .85 * cos(a + side) + .51 * sin(2*a)
        ridge += .76 * sin(.58 * (z - 114) + 2 * a + side)
        r = radius + spread * (
            .27 + (.28 + .08 * cos(3 * a)) * sin(1.34 * ridge)
            + .16 * cos(z - 4 * a) + .22 * exp(-.7 * (ridge - 3.5)**2)
        )
        r += .14 * exp(-((z - 110.8) / .42) ** 2)
        r += .23 * sin(6 * a + .22 * z) * _ease(z, 149, 141) * _ease(z, 128, 138)
        h = z + 0.5 * sin(2 * a + side) * spread + 0.65 * cos(a) * _ease(z, 149, 139)
        yield x + r * sin(a), y - r * cos(a), h


def _panel(z, i):
    if i < 3:
        return NAVY
    if i == 3:
        return SEAM
    if z < 117.6 or 120.0 <= z < 120.5 or 154.4 <= z:
        return NAVY
    if z < 120.0 or z >= 152:
        return TEAL
    return IVORY


def _band(z, i):
    if z < 108.6 or 110.5 <= z < 111 or 129 <= z < 129.7:
        return NAVY
    if z < 110.5 or 130.3 <= z < 133.6:
        return TEAL
    if 134.3 <= z < 135.1:
        return RED
    if z > 135.1 and i in (7, 8, 9):
        return NAVY
    return IVORY


def fit(arm):
    """Make a single skinned jacket. Stripes share vertices with the cloth."""
    coords, faces, materials, influences, panels = [], [], [], [], []
    for side in (1, -1):
        for sleeve in (False, True):
            if sleeve:
                levels = [107.5, 108, 108.6, 110.5, 111, 112, *range(113, 125), 126, 129,
                          129.7, 130.3, 133.6, 134.3, 135.1, 138, 140, 142, 144, 146,
                          148, 150, 151, 152]
            else:
                levels = [117, 117.6, 120, 120.5, 121.2, *range(122, 130), 130, 132, 134,
                          136, 138, 140, 142, 144, 146, 148, 149, 150, 151, 152, 153, 154.4, 155]
            # Keep every stripe boundary and only subdivide between seams.
            dense = []
            for lo, hi in zip(levels, levels[1:]):
                step = .55 if lo < 128 or (not sleeve and 136 <= lo < 142) else 1.12
                dense.extend(np.linspace(lo, hi, int(np.ceil((hi - lo) / step)), endpoint=False))
            levels = dense + [levels[-1]]
            for j, z in enumerate(levels):
                row = list(_arm_row(z, side) if sleeve else _shell_row(z))
                n = len(row)
                for i, (x, y, h) in enumerate(row):
                    if sleeve and j == 0:
                        # Turn the cuff under so the wrist never looks hollow.
                        x, y, h = 20.3 + 0.61 * (x - 20.3), 0.1 + 0.61 * (y - 0.1), h + 0.5
                    k = len(coords)
                    coords.append((side * x / 100, y / 100, h / 100))
                    influences.append(_sleeve(z, side) if sleeve else _torso(z))
                    panels.append(side if sleeve else 0)
                    if j == 0 or (i == n - 1 and not sleeve):
                        continue
                    following = k + 1 if i < n - 1 else k + 1 - n
                    quad = (k - n, following - n, following, k)
                    faces.append(quad if side > 0 else quad[::-1])
                    colour = _band if sleeve else _panel
                    materials.append(colour((z + levels[j - 1]) / 2, i))

    mesh = bpy.data.meshes.new("Grid Red | Open blouson")
    mesh.from_pydata(coords, [], faces)
    for name, colour in [
        ("Ivory nylon", (0.956, 0.871, 0.768)), ("Midnight", (0.007, 0.014, 0.067)),
        ("Petrol", (0.002, 0.178, 0.191)), ("Scarlet", (0.497, 0.002, 0.007)),
        ("Oyster piping", (0.54, 0.52, 0.49)),
    ]:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        shader = mat.node_tree.nodes["Principled BSDF"].inputs
        mat.diffuse_color = shader["Base Color"].default_value = (*colour, 1)
        shader["Roughness"].default_value = 0.54
        shader["Sheen Weight"].default_value = .18
        mesh.materials.append(mat)
    for poly, index in zip(mesh.polygons, materials):
        poly.material_index = index
        poly.use_smooth = True
    mesh.update()
    panel = mesh.attributes.new("Sleeve side", "INT", "POINT")
    panel.data.foreach_set("value", np.array(panels, "i4"))
    jacket = bpy.data.objects.new("GridRedV | Team jacket", mesh)
    arm.users_collection[0].objects.link(jacket)
    jacket.parent = arm
    groups = {}
    for i, weights in enumerate(influences):
        for name, weight in weights.items():
            if weight > 0:
                if name not in groups:
                    groups[name] = jacket.vertex_groups.new(name=name)
                groups[name].add([i], weight, "REPLACE")
    jacket.modifiers.new("Follow shoulders and elbows", "ARMATURE").object = arm
    bpy.context.view_layer.update()
