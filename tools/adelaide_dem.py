"""Read the uncompressed, tiled Float32 GeoTIFFs returned by GA's elevation WCS."""

import struct
from pathlib import Path

import numpy as np

# GDA94 timing line, its in-game position, and GRS80 metres per degree there.
ORIGIN = np.array([138.61989, -34.929705])
ANCHOR = np.array([858.363756194, 872.480677828])
SCALE = np.array([91366.17065973, 110939.28791829])


def sample_dem(data, x, y):
    """Bilinear sampling. The centre of the north-west cell is (0, 0)."""
    rows, cols = data.shape
    if x.min() < 0 or y.min() < 0 or x.max() >= cols - 1 or y.max() >= rows - 1:
        raise ValueError("Insufficient DEM coverage")
    i, j = x.astype(int), y.astype(int)
    return sum(
        data[j + b, i + a] * (1 - abs(x - i - a)) * (1 - abs(y - j - b))
        for a in (0, 1)
        for b in (0, 1)
    )


def read_dem(path):
    """Return elevations (NaN for gaps), outer west/north and positive cell sizes."""
    data = Path(path).read_bytes()
    if data[:4] != b"II*\0":
        raise ValueError("Expected a little-endian GeoTIFF")
    start = struct.unpack_from("<I", data, 4)[0]
    count = struct.unpack_from("<H", data, start)[0]
    tags = {}
    for i in range(count):
        tag, _, _, value = struct.unpack_from("<HHII", data, start + 2 + i * 12)
        tags[tag] = value
    if (tags[258], tags[259], tags[277], tags[339]) != (32, 1, 1, 3):
        raise ValueError("Expected a single uncompressed float band")

    width, height = tags[256], tags[257]
    tw, th = tags[322], tags[323]
    nx, ny = (width + tw - 1) // tw, (height + th - 1) // th
    offsets = np.frombuffer(data, "<u4", nx * ny, tags[324])
    tiles = np.full((ny * nx, th, tw), np.nan, dtype="f4")
    for i, offset in enumerate(offsets):
        if offset:
            tiles[i] = np.frombuffer(data, "<f4", tw * th, offset).reshape(th, tw)
    image = tiles.reshape(ny, nx, th, tw).transpose(0, 2, 1, 3).reshape(ny * th, nx * tw)
    image = image[:height, :width]
    image[image < -1000] = np.nan
    dx, dy, _ = struct.unpack_from("<3d", data, tags[33550])
    _, _, _, west, north, _ = struct.unpack_from("<6d", data, tags[33922])
    return image, west, north, dx, dy
