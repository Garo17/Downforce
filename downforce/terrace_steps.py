"""A planted-foot gait for spectators on regularly spaced stairs."""

from math import sqrt


def _ease(u):
    return u * u * (3.0 - 2.0 * u)


def _swing(start, end, tread, rise, clearance, u):
    # Swing up early enough for the toe to clear a riser. Reverse the arc
    # going down so the shoe travels out over the lower step before dropping.
    ascending = rise >= 0.0
    phase = u if ascending else 1.0 - u
    # On level paths the shoe can move forward immediately. Delaying a
    # longer stride here forces an unnecessary dip between each footfall.
    across = max(0.0, (phase - 0.20) / 0.80) if rise else phase
    across = across**3 * (10.0 + across * (-15.0 + 6.0 * across))
    steps = end - start
    low = (start if ascending else end) * rise
    high = (end if ascending else start) * rise
    apex = high + clearance
    lift = 0.44 if steps == 1 else 0.60
    if phase < lift:
        z = low + (apex - low) * _ease(phase / lift)
    else:
        z = apex - clearance * _ease((phase - lift) / (1.0 - lift))
    return (start + steps * (across if ascending else 1.0 - across)) * tread, z


def _cap(height, limit, margin):
    # Smooth minimum below both heights, with exact values outside the blend.
    overlap = max(0.0, margin - abs(height - limit))
    return min(height, limit) - overlap * overlap / (4.0 * margin)


def sample(t, count, tread, rise, seconds, size, lead):
    """Return progress, hip height, hip-relative ankles and signed arm swing.

    Progress and height are measured in metres from the first tread centre.
    ``count`` is the number of risers, ``rise`` is signed, and ``seconds`` is
    the duration of each step. A lead of +1 starts with the left foot.
    """
    hip_height = 0.845 * size
    ankle_height = 0.09 * size
    neutral_ankle = ankle_height - hip_height
    if t <= 0.0 or count == 0:
        return 0.0, hip_height, 0.0, neutral_ankle, 0.0, neutral_ankle, 0.0
    if t >= (count + 1) * seconds:
        return (
            count * tread,
            count * rise + hip_height,
            0.0,
            neutral_ankle,
            0.0,
            neutral_ankle,
            0.0,
        )

    beat = t / seconds
    support = min(int(beat), count)
    u = beat - support
    # The hips travel at a steady pace between contacts. Take half a step
    # to accelerate onto the stairs and half a step to settle at the end.
    if support == 0:
        progress = u**3 * (1.0 - 0.5 * u)
    elif support == count:
        v = 1.0 - u
        progress = count - v**3 * (1.0 - 0.5 * v)
    else:
        progress = support + u - 0.5
    distance = progress * tread

    moving_y, moving_z = _swing(
        max(0, support - 1),
        min(count, support + 1),
        tread,
        rise,
        0.045 * size,
        u,
    )
    planted_y = support * tread - distance
    planted_z = support * rise + ankle_height
    moving_y -= distance
    moving_z += ankle_height

    # Follow the stair slope and flex the knees as needed to keep both
    # ankles within reach of the hips without moving the supporting shoe.
    reach_sq = (0.775 * size) ** 2
    margin = 0.018 * size
    hip_z = hip_height + progress * rise
    hip_z = _cap(hip_z, planted_z + sqrt(reach_sq - planted_y**2), margin)
    hip_z = _cap(hip_z, moving_z + sqrt(reach_sq - moving_y**2), margin)

    left_swing = (support % 2 == 0) == (lead > 0)
    if left_swing:
        left_y, left_z, right_y, right_z = moving_y, moving_z, planted_y, planted_z
    else:
        left_y, left_z, right_y, right_z = planted_y, planted_z, moving_y, moving_z
    swing = max(-1.0, min(1.0, (left_y - right_y) / tread))
    return distance, hip_z, left_y, left_z - hip_z, right_y, right_z - hip_z, swing
