"""Rebuild the Adelaide road and surrounding ground from a local GA 5 m DEM.

Save this Geoscience Australia WCS coverage as ga-road.tif, then run
    python tools/adelaide_surface.py ga-road.tif

https://services.ga.gov.au/gis/services/DEM_LiDAR_5m_2025/MapServer/WCSServer?SERVICE=WCS&VERSION=1.0.0&REQUEST=GetCoverage&COVERAGE=1&CRS=EPSG:4283&BBOX=138.6095,-34.9330,138.6240,-34.9210&WIDTH=265&HEIGHT=266&FORMAT=GeoTIFF
See circuits/Adelaide_1995.md for data credits and reconstruction limits.
"""

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from downforce.adelaide import CIRCUIT
from downforce.designed_track import load_layout
from downforce.track import PX_PER_M
from tools.adelaide_dem import ANCHOR, ORIGIN, SCALE, read_dem, sample_dem


def gaussian(line, sigma, mode="reflect"):
    radius = round(4 * sigma)
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    return np.convolve(np.pad(line, radius, mode), kernel / kernel.sum(), mode="valid")


def street_levels(route, sample):
    """Estimate grade and crossfall from pavement, avoiding banks and drains."""
    tangent = np.roll(route, -1, axis=0) - np.roll(route, 1, axis=0)
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    left, centre, right = (sample(route + offset * normal) for offset in (-3, 0, 3))
    # The compiled lap has a sample every metre. Wrap both filters at the line.
    level = gaussian((left + centre + right) / 3, 14, "wrap")
    # Modern streets and kerbs differ from the old circuit. Limit how far
    # the resulting slope can tilt the nominal 12 m wide racing surface.
    slope = np.clip(gaussian((right - left) / 6, 22, "wrap"), -0.02, 0.02)
    return level, slope, normal


def merge_road(grid, ground, route, level, slope, normal):
    """Project each nearby grid vertex onto its closest centreline segment."""
    x, y = grid[0, :, 0], grid[:, 0, 1]
    closest = np.full_like(ground, np.inf)
    road = ground.copy()
    inner, outer = 13, 28  # Extend past each edge before blending to the survey.
    segments = np.roll(route, -1, axis=0) - route
    extent = outer + np.linalg.norm(segments, axis=1).max()
    for i, (start, segment) in enumerate(zip(route, segments)):
        # Only consider vertices within reach of this one-metre segment.
        cols = slice(*np.searchsorted(x, [start[0] - extent, start[0] + extent]))
        rows = slice(*np.searchsorted(y, [start[1] - extent, start[1] + extent]))
        delta = grid[rows, cols] - start
        u = np.clip(delta @ segment / (segment @ segment), 0, 1)
        residual = delta - u[..., None] * segment
        distance = np.linalg.norm(residual, axis=-1)
        nearer = distance < closest[rows, cols]
        closest[rows, cols][nearer] = distance[nearer]
        across = residual[nearer] @ normal[i]
        j = (i + 1) % len(route)
        a = level[i] + across * slope[i]
        b = level[j] + across * slope[j]
        road[rows, cols][nearer] = a + (b - a) * u[nearer]
    t = np.clip((closest - inner) / (outer - inner), 0, 1)
    return road + t * t * (3 - 2 * t) * (ground - road)


def build(source):
    # Compile the design directly so the existing CSV need not be present.
    layout = load_layout(CIRCUIT, PX_PER_M)
    route = layout.route
    height, width = np.array(layout.cells.shape) / PX_PER_M
    image, west, north, dx, dy = read_dem(source)

    def sample(points, data=image):
        # Game Y runs south. Raster coordinates refer to pixel centres.
        lonlat = ORIGIN + (points - ANCHOR) / SCALE * [1, -1]
        x, y = np.moveaxis((lonlat - [west, north]) / [dx, -dy] - 0.5, -1, 0)
        return sample_dem(data, x, y)

    x, y = np.linspace(0, width, 113), np.linspace(0, height, 117)
    grid = np.stack(np.meshgrid(x, y), axis=-1)
    background = np.apply_along_axis(gaussian, 1, image, 8 / (SCALE[0] * dx))
    background = np.apply_along_axis(gaussian, 0, background, 8 / (SCALE[1] * dy))
    ground = sample(grid, background)
    result = merge_road(grid, ground, route, *street_levels(route, sample))
    if not np.isfinite(result).all():
        raise ValueError("Missing heights in survey area")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=CIRCUIT.with_suffix(".csv"))
    args = parser.parse_args()
    np.savetxt(
        args.output,
        build(args.source),
        delimiter=",",
        fmt="%.2f",
        header="Elevation in metres, north to south. Smoothed from Geoscience Australia "
        "DEM LiDAR 5 m (CC BY 4.0). See Adelaide_1995.md for source and attribution.",
    )
