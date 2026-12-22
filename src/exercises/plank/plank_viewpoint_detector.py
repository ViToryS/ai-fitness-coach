from collections import Counter, deque

import numpy as np

from src.exercises.base.viewpoint_detector import ViewpointDetector
from src.models.viewpoint import Viewpoint, ViewpointResult


class PlankViewpointDetector(ViewpointDetector):
    """Определяет ракурс по поперечной ширине плеч и таза относительно длины тела."""

    VISIBILITY_THRESHOLD = 0.5
    HISTORY_SIZE = 9
    REQUIRED_VOTES = 6
    SIDE_THRESHOLD = 0.20
    FRONT_THRESHOLD = 0.45

    def __init__(
        self,
        visibility_threshold: float = VISIBILITY_THRESHOLD,
        side_threshold: float = SIDE_THRESHOLD,
        front_threshold: float = FRONT_THRESHOLD,
    ):
        self.visibility_threshold = float(visibility_threshold)
        self.side_threshold = float(side_threshold)
        self.front_threshold = float(front_threshold)
        if not 0.0 <= self.visibility_threshold <= 1.0:
            raise ValueError("visibility_threshold должен быть в диапазоне 0..1")
        if not 0.0 < self.side_threshold < self.front_threshold:
            raise ValueError("Пороги ракурсов заданы некорректно")
        self._history = deque(maxlen=self.HISTORY_SIZE)

    def update(self, landmarks, frame_shape) -> ViewpointResult:
        result = self._detect(landmarks, frame_shape)
        if result.viewpoint == Viewpoint.UNKNOWN:
            return result

        self._history.append(result.viewpoint)
        viewpoint, votes = Counter(self._history).most_common(1)[0]
        if votes < self.REQUIRED_VOTES:
            return ViewpointResult(Viewpoint.UNKNOWN, 0.0)

        return ViewpointResult(
            viewpoint,
            float(votes / len(self._history)),
        )

    def reset(self):
        self._history.clear()

    def _detect(self, landmarks, frame_shape):
        try:
            points = np.asarray(landmarks, dtype=np.float64)
        except (TypeError, ValueError):
            return ViewpointResult(Viewpoint.UNKNOWN, 0.0)

        if points.ndim != 2 or points.shape[0] < 33 or points.shape[1] < 4:
            return ViewpointResult(Viewpoint.UNKNOWN, 0.0)

        if not np.all(np.isfinite(points[[11, 12, 23, 24, 27, 28], :4])):
            return ViewpointResult(Viewpoint.UNKNOWN, 0.0)

        coordinates = points[:, :2].copy()
        if frame_shape is not None and len(frame_shape) >= 2:
            height, width = frame_shape[:2]
            if height <= 0 or width <= 0:
                return ViewpointResult(Viewpoint.UNKNOWN, 0.0)
            coordinates[:, 0] *= float(width)
            coordinates[:, 1] *= float(height)

        shoulder_center = self._center(points, coordinates, (11, 12))
        ankle_center = self._center(points, coordinates, (27, 28))
        if shoulder_center is None or ankle_center is None:
            return ViewpointResult(Viewpoint.UNKNOWN, 0.0)

        body_length = float(np.linalg.norm(ankle_center - shoulder_center))
        if body_length <= 1e-6:
            return ViewpointResult(Viewpoint.UNKNOWN, 0.0)

        width_ratios = []
        shoulder_width = self._pair_width(points, coordinates, 11, 12)
        hip_width = self._pair_width(points, coordinates, 23, 24)

        if shoulder_width is not None:
            width_ratios.append(shoulder_width / body_length)
        if hip_width is not None:
            width_ratios.append(hip_width / body_length)

        if not width_ratios:
            return ViewpointResult(Viewpoint.UNKNOWN, 0.0)

        width_ratio = float(np.mean(width_ratios))
        if width_ratio < self.side_threshold:
            confidence = 1.0 - width_ratio / self.side_threshold
            return ViewpointResult(
                Viewpoint.SIDE,
                float(np.clip(confidence, 0.0, 1.0)),
            )

        if width_ratio > self.front_threshold:
            confidence = (
                width_ratio - self.front_threshold
            ) / self.front_threshold
            return ViewpointResult(
                Viewpoint.FRONT,
                float(np.clip(confidence, 0.0, 1.0)),
            )

        return ViewpointResult(Viewpoint.DIAGONAL, 0.65)

    def _center(self, points, coordinates, indices):
        visible = [
            index
            for index in indices
            if points[index, 3] >= self.visibility_threshold
        ]
        if not visible:
            return None
        return np.mean(coordinates[visible], axis=0)

    def _pair_width(self, points, coordinates, first, second):
        joints = points[[first, second]]
        if np.min(joints[:, 3]) < self.visibility_threshold:
            return None
        return float(
            np.linalg.norm(coordinates[first] - coordinates[second])
        )
