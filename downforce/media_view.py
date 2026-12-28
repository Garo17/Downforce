"""GP1 TV cutaways on the Adelaide apron and above the garages."""

import numpy as np

from .constructors_1989 import team_for
from .crew_motion import _at
from .incident_camera import IncidentCamera
from .media_feed import BOOTH_VIEW, CONTROL, PIT, PRESS, TITLES, _cycle
from .media_press import _mouth


def _scene(channel):
    if channel == PIT:
        from . import media_pit as scene
    elif channel == BOOTH_VIEW:
        from . import media_booth as scene
    elif channel == CONTROL:
        from . import media_control as scene
    else:
        from . import media_press as scene
    return scene


def _floor(channel, path):
    road, normal, _, terrain = path
    # The cutaway interiors sit over separate bays. Keep the TV interview
    # beyond the last rehearsal stall and on the garage side of the lane.
    station = {PIT: 7, BOOTH_VIEW: -56, CONTROL: -120, PRESS: -152}[channel]
    pit = channel == PIT
    x, y = road[station] + (17.25 if pit else 24.25) * normal[station]
    vx, vy = -normal[station]
    z = terrain.sample(x, y) + (0 if pit else 8.05)
    return np.array(((vy, vx, 0, x), (-vx, vy, 0, y), (0, 0, 1, z), (0, 0, 0, 1)), "f4")


class MediaCamera(IncidentCamera):
    def __init__(self, size, feed, path):
        self.media = feed
        self.stage = TITLES[feed.channel]
        self.base = _floor(feed.channel, path)
        self._compose(
            size, self.base, *_scene(feed.channel).SHOTS[feed.shot], self.base[:3, 3]
        )


def parts(gpu, view):
    """Only load the cast of the chosen feed, sharing props across all cuts."""
    f = view.media
    scene = _scene(f.channel)
    _, turn = _cycle(f.channel, f.time)
    if f.channel == PIT:
        actors = scene.parts(f.time, f.number, f.status)
        speaker = ("media_pit", team_for(f.number).code if turn else "reporter", "head")
    elif f.channel == PRESS:
        actors = scene.parts(f.time, f.leaders)
        speaker = ("press", scene.speaker(f.time, f.leaders) or 0, "head")
    else:
        actors = scene.parts(f.time, f.leaders, f.status)
        speaker = (
            (turn, "head")
            if f.channel == BOOTH_VIEW
            else ("gallery", 1 if turn else 2, "head")
        )
    for key, data, matrix in actors:
        label = (f.channel, key)
        if label not in gpu.media_models:
            gpu.media_models[label] = gpu._mesh(data)
        yield gpu.media_models[label], view.base @ matrix
        if key == speaker and f.mouth:
            if "lips" not in gpu.media_models:
                gpu.media_models["lips"] = gpu._mesh(_mouth())
            lips = _at(0, 0.104, 0.048 - 0.003 * f.mouth)
            lips[2, 2] = 0.14 + f.mouth
            yield gpu.media_models["lips"], view.base @ matrix @ lips
