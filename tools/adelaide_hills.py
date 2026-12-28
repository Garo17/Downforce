"""Rebuild the Mount Lofty Ranges from Geoscience Australia's 1 second DEM-H.

Save this WCS coverage as ga-native.tif, then run
    python tools/adelaide_hills.py ga-native.tif

https://services.ga.gov.au/gis/services/DEM_SRTM_1Second_Hydro_Enforced_2024/MapServer/WCSServer?SERVICE=WCS&VERSION=1.0.0&REQUEST=GetCoverage&COVERAGE=1&CRS=EPSG:4326&BBOX=138.4998611111,-35.1501388889,138.8498611111,-34.7001388889&WIDTH=1260&HEIGHT=1620&FORMAT=GeoTIFF
See circuits/Adelaide_1995.md for source and licence.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from tools.adelaide_dem import ANCHOR, ORIGIN, read_dem, sample_dem


def geographic(east, south):
    """Intersect verticals in the timing line's tangent plane with GRS80.

    Work in the meridian of the timing line. The resulting drop below the
    tangent plane matters at this distance (about seven metres at Mt Lofty).
    """
    a, f = 6378137, 1 / 298.257222101
    k = (1 - f) ** 2
    lat = np.radians(ORIGIN[1])
    c, s = np.cos(lat), np.sin(lat)
    radius = a / np.sqrt(c * c + k * s * s)
    x = radius * c + south * s
    z = radius * k * s - south * c
    # (x - drop*c)^2 + east^2 + (z - drop*s)^2 / k = a^2
    b = x * c + z * s / k
    d = x * x + east * east + z * z / k - a * a
    drop = d / (b + np.sqrt(b * b - (c * c + s * s / k) * d))
    x, z = x - drop * c, z - drop * s
    lon = ORIGIN[0] + np.degrees(np.arctan2(east, x))
    lat = np.degrees(np.arctan2(z, k * np.hypot(x, east)))
    return lon, lat, drop


def build(source, output):
    heights, west, north, dx, dy = read_dem(source)
    # Concentrate vertices in the foothills and along the main ridge. Coarser
    # samples suffice for the plain and the distant land behind the range.
    east = np.r_[-10000:2000:120, 2000:11000:36, 11000:15000:72, 15000:20000:144]
    half = np.r_[0:9000:36, 9000:15000:72, 15000:24000:144]
    south = np.r_[-half[:0:-1], half]
    lon, lat, drop = geographic(east[None, :], south[:, None])
    x, y = (lon - west) / dx - 0.5, (north - lat) / dy - 0.5
    level = sample_dem(heights, x, y) - drop
    if not np.isfinite(level).all():
        raise ValueError("Missing elevations")
    np.savez_compressed(
        output,
        x=(east + ANCHOR[0]).astype("f4"),
        y=(south + ANCHOR[1]).astype("f4"),
        decimetres=np.rint(level * 10).astype("<i2"),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    asset = Path(__file__).resolve().parents[1] / "circuits" / "Adelaide_1995.hills.npz"
    parser.add_argument("--output", type=Path, default=asset)
    args = parser.parse_args()
    build(args.source, args.output)
