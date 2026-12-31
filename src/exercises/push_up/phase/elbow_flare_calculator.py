from __future__ import annotations

import numpy as np


class ElbowFlareCalculator:
    """Измеряет отведение плеча—локтя относительно оси корпуса.

    В передней проекции угол между вектором плечо→локоть и вектором
    плечо→таз близок к ориентиру 45° при умеренном разведении локтей.
    Значения существенно выше 45° означают более широкое разведение.
    Для диагонального ракурса результат считается менее надёжным.
    """

    SIDES = ((11, 13, 23), (12, 14, 24))

    def __init__(self, visibility_threshold: float = 0.6):
        self.visibility_threshold = float(visibility_threshold)
        self.last_side = None

    def calculate(self, landmarks, frame_shape) -> float | None:
        self.last_side = None
        if landmarks is None or frame_shape is None:
            return None

        points = np.asarray(landmarks, dtype=np.float64)
        if points.ndim != 2 or points.shape[0] < 25 or points.shape[1] < 4:
            return None
        if len(frame_shape) < 2:
            return None

        height, width = int(frame_shape[0]), int(frame_shape[1])
        if height <= 0 or width <= 0:
            return None
        scale = np.array([width, height], dtype=np.float64)

        candidates = []
        for side_name, indices in zip(("left", "right"), self.SIDES):
            joints = points[list(indices)]
            if not np.all(np.isfinite(joints[:, :4])):
                continue
            visibility = float(np.min(joints[:, 3]))
            if visibility < self.visibility_threshold:
                continue

            shoulder, elbow, hip = joints[:, :2] * scale
            angle = self._angle(
                elbow - shoulder,
                hip - shoulder,
            )
            if angle is not None:
                candidates.append((angle, visibility, side_name))

        if not candidates:
            return None

        # Используем худшую из достоверно видимых сторон: достаточно,
        # чтобы один локоть был чрезмерно разведён.
        angle, _, self.last_side = max(candidates, key=lambda item: item[0])
        return float(angle)

    @staticmethod
    def _angle(a, b):
        denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
        if denominator <= 1e-8:
            return None
        cosine = float(np.dot(a, b) / denominator)
        return float(np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0))))
