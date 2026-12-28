"""Match families and neighbours once, using the original crowd anchors."""

from collections import defaultdict

import numpy as np

from .spectators import BEARERS, CARER, CHILD, LAP_CHILD, POSES


def _lap_pairs(seats, roles, matches):
    laps = np.flatnonzero(roles == LAP_CHILD)
    previous = laps - 1
    shared = (
        (laps > 0)
        & (roles[previous] == CARER)
        & (seats[previous, :3] == seats[laps, :3]).all(axis=1)
    )
    matches[laps[shared]] = previous[shared]
    if shared.all():
        return

    # The generator emits the carer first. Match by anchor if those two
    # entries have been separated, after reserving every intact pair.
    used = set(previous[shared])
    anchors = defaultdict(list)
    for carer in np.flatnonzero(roles == CARER)[::-1]:
        if carer not in used:
            anchors[tuple(seats[carer, :3])].append(carer)
    for lap in laps[~shared]:
        available = anchors.get(tuple(seats[lap, :3]))
        if available:
            matches[lap] = available.pop()


def _best_pairs(edges, distances):
    """Choose the most disjoint adjacent pairs, then the shortest total reach."""
    best = [(0, 0.0)]
    jumps = []
    for index, (edge, distance) in enumerate(zip(edges, distances, strict=True)):
        # An edge shares a seat only with the preceding edge in its row.
        compatible = index - 1 if index and edges[index - 1] == edge - 1 else index
        count, score = best[compatible]
        candidate = (count + 1, score - distance)
        use = candidate > best[-1]
        best.append(candidate if use else best[-1])
        jumps.append(compatible if use else None)

    end = len(edges)
    while end:
        end -= 1
        jump = jumps[end]
        if jump is not None:
            yield edges[end]
            end = jump


def _seat_distances(row, edges, scale, limit):
    left, right = row[edges, :6], row[edges + 1, :6]
    reach = (scale[edges] + scale[edges + 1]) * 0.5
    delta = right[:, :3] - left[:, :3]
    gap = np.hypot(delta[:, 0], delta[:, 1])
    # Average both sideways axes to allow small turns and chair jitter. Their
    # signed breadth mirrors the pose only. Distance is in adult body scales
    # so the pixel-authored kart grandstand uses the same bounds.
    axis = (left[:, 4:6] + right[:, 4:6]) * 0.5
    lateral = np.abs(np.einsum("ij,ij->i", delta[:, :2], axis))
    depth = np.abs(delta[:, 0] * axis[:, 1] - delta[:, 1] * axis[:, 0])
    aligned = np.einsum("ij,ij->i", left[:, 4:6], right[:, 4:6]) > 0.75
    near = (
        aligned
        & (lateral > 0.25 * reach)
        & (gap < limit * reach)
        & (np.abs(delta[:, 2]) < 0.07 * reach)
        & (depth < 0.21 * reach + 0.36 * lateral)
    )
    distances = np.zeros_like(gap)
    np.divide(gap, reach, out=distances, where=near)
    return near, distances


def parents(seats):
    """Return the parent index at each child's original seat index, or -1."""
    seats = np.asarray(seats)
    matches = np.full(len(seats), -1, dtype=np.intp)
    if not len(seats):
        return matches

    roles = seats[:, 13]
    _lap_pairs(seats, roles, matches)
    # Read the roster in placement order. A lap child occupies the same seat
    # as its carer. Other guests still occupy a seat, even if they cannot pair.
    indices = np.flatnonzero(roles != LAP_CHILD)
    row = seats[indices]
    child = roles[indices] == CHILD
    adult = (roles[indices] == -1) & (row[:, 15] >= 0) & (row[:, 15] < BEARERS[0])
    edges = np.flatnonzero((child[:-1] & adult[1:]) | (adult[:-1] & child[1:]))
    scale = np.where(child, row[:, 14], row[:, 3])
    near, distances = _seat_distances(row, edges, scale, 1.13)
    for edge in _best_pairs(edges[near], distances[near]):
        child_seat, parent_seat = (edge, edge + 1) if child[edge] else (edge + 1, edge)
        matches[indices[child_seat]] = indices[parent_seat]
    return matches


def neighbours(seats, parent):
    """Return the two original index arrays for disjoint adult pairs."""
    seats = np.asarray(seats)
    if len(seats) < 2:
        return np.empty(0, dtype=np.intp), np.empty(0, dtype=np.intp)

    roles = seats[:, 13]
    available = roles == -1
    available[parent[parent >= 0]] = False
    indices = np.flatnonzero(roles != LAP_CHILD)
    row = seats[indices]
    pose = row[:, 15]
    standing = pose >= POSES
    same_stance = standing[:-1] == standing[1:]
    adult = (
        available[indices]
        & (pose >= 0)
        & (pose < 2 * POSES)
        & (pose % POSES < BEARERS[0])
    )

    edges = np.arange(len(row) - 1)
    scale = np.where(roles[indices] == CHILD, row[:, 14], row[:, 3])
    limit = np.where(standing[:-1], 1.03, 1.13)
    near, distances = _seat_distances(row, edges, scale, limit)
    # A missing seat on a narrow bench can leave a gap within the general
    # reach limit. Compare it with the occupied seats immediately around it.
    spacing = np.zeros(len(row) + 1, dtype=distances.dtype)
    spacing[1:-1] = np.where(near & same_stance, distances, 0)
    pitch = np.maximum(spacing[:-2], spacing[2:])
    gap = (distances > 0.95) & (pitch > 0) & (distances > 1.5 * pitch)
    eligible = near & same_stance & adult[:-1] & adult[1:] & ~gap
    first = np.fromiter(
        _best_pairs(edges[eligible], distances[eligible]), dtype=np.intp
    )[::-1]
    return indices[first], indices[first + 1]


def mechanics(seats):
    """Pair the one or two uniformed mechanics standing in each garage opening."""
    slots = np.flatnonzero(seats[:, 13] == -2)
    row = seats[slots]
    edges = np.flatnonzero(
        (np.diff(slots) == 1)
        & (row[:-1, 10] == row[1:, 10])
        & (row[:-1, 15] >= POSES)
        & (row[1:, 15] >= POSES)
    )
    near, distance = _seat_distances(row, edges, row[:, 3], 1.5)
    first = np.fromiter(_best_pairs(edges[near], distance[near]), dtype=np.intp)
    return slots[first], slots[first + 1]
