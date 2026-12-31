from collections import Counter, deque

import numpy as np

from src.exercises.base.geometry import to_pixels, to_points, visibility
from src.exercises.base.viewpoint_detector import ViewpointDetector
from src.models.viewpoint import Viewpoint, ViewpointResult


class GluteBridgeViewpointDetector(ViewpointDetector):

    HISTORY_SIZE = 9
    REQUIRED_VOTES = 6

    def __init__(self, side_ratio_max=0.45, front_ratio_min=0.9):
        self.side_ratio_max = float(side_ratio_max)
        self.front_ratio_min = float(front_ratio_min)
        self._history = deque(maxlen=self.HISTORY_SIZE)

    def update(self, landmarks, frame_shape) -> ViewpointResult:
        unknown = ViewpointResult(Viewpoint.UNKNOWN, 0.0)
        points = to_points(landmarks)

        if points is None:
            return unknown

        if max(
            visibility(points, (11, 23)),
            visibility(points, (12, 24)),
        ) < 0.5:
            return unknown

        pixels = to_pixels(points, frame_shape)
        torso = np.linalg.norm(
            (pixels[11] + pixels[12]) / 2 - (pixels[23] + pixels[24]) / 2
        )

        width = (
            np.linalg.norm(pixels[11] - pixels[12])
            + np.linalg.norm(pixels[23] - pixels[24])
        ) / 2

        if max(torso, width) < 1.0:
            return unknown

        ratio = width / max(torso, 1.0)

        if ratio <= self.side_ratio_max:
            current = Viewpoint.SIDE
        elif ratio >= self.front_ratio_min:
            current = Viewpoint.FRONT
        else:
            current = Viewpoint.DIAGONAL

        self._history.append(current)
        viewpoint, votes = Counter(self._history).most_common(1)[0]

        if votes < self.REQUIRED_VOTES:
            return unknown

        return ViewpointResult(viewpoint, votes / len(self._history))

    def reset(self):
        self._history.clear()
