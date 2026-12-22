
from __future__ import annotations

import numpy as np


class BodyLineCalculator:
    """Оценивает угол плечо—таз—голеностоп в боковой проекции."""

    SIDES = (("left", (11, 23, 27)), ("right", (12, 24, 28)))

    def __init__(self, visibility_threshold: float = 0.6):
        self.visibility_threshold = float(visibility_threshold)
        self.last_side = None

    def calculate(
        self,
        landmarks,
        frame_shape,
        preferred_side=None,
    ) -> float | None:
        self.last_side = None

        if landmarks is None or frame_shape is None:
            return None

        points = np.asarray(landmarks, dtype=np.float64)
        if points.ndim != 2 or points.shape[0] < 29 or points.shape[1] < 4:
            return None
        if len(frame_shape) < 2:
            return None

        height, width = int(frame_shape[0]), int(frame_shape[1])
        if height <= 0 or width <= 0:
            return None

        scale = np.array([width, height], dtype=np.float64)
        candidates = []

        for side_name, indices in self.SIDES:
            if preferred_side is not None and side_name != preferred_side:
                continue

            joints = points[list(indices)]
            if not np.all(np.isfinite(joints[:, :4])):
                continue

            visibility = float(np.min(joints[:, 3]))
            if visibility < self.visibility_threshold:
                continue

            shoulder, hip, ankle = joints[:, :2] * scale
            angle = self._angle(shoulder, hip, ankle)

            if angle is not None:
                candidates.append((angle, visibility, side_name))

        if not candidates:
            return None

        angle, _, self.last_side = max(
            candidates,
            key=lambda item: item[1],
        )
        return float(angle)

    @staticmethod
    def _angle(a, b, c):
        ba = a - b
        bc = c - b
        denominator = float(np.linalg.norm(ba) * np.linalg.norm(bc))

        if denominator <= 1e-8:
            return None

        cosine = float(np.dot(ba, bc) / denominator)
        return float(np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0))))
