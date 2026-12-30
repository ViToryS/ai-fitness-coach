from __future__ import annotations

import numpy as np


class ElbowAngleCalculator:
    """Вычисляет угол локтя по 3D world landmarks или боковой 2D-проекции."""

    LEFT = (11, 13, 15)
    RIGHT = (12, 14, 16)

    def __init__(self, visibility_threshold: float = 0.6):
        self.visibility_threshold = float(visibility_threshold)
        self.last_side = None
        self.selected_side = None
        self.locked_side = None

    def calculate(
        self,
        landmarks,
        viewpoint=None,
        world_landmarks=None,
    ) -> float | None:
        self.last_side = None

        if world_landmarks is not None:
            angle = self._calculate_from_points(
                world_landmarks,
                use_3d=True,
                preferred_side=self.locked_side,
            )
            if angle is not None:
                return angle

        viewpoint_name = self._viewpoint_name(viewpoint)
        if viewpoint_name == "side":
            return self._calculate_from_points(
                landmarks,
                use_3d=False,
                preferred_side=self.locked_side,
            )

        return None

    def lock_selection(self):
        if self.last_side is not None:
            self.locked_side = self.last_side

    def reset_selection(self):
        self.last_side = None
        self.selected_side = None
        self.locked_side = None

    def _calculate_from_points(
        self,
        landmarks,
        use_3d: bool,
        preferred_side=None,
    ) -> float | None:
        if landmarks is None:
            return None

        points = np.asarray(landmarks, dtype=np.float64)
        if points.ndim != 2 or points.shape[0] < 17 or points.shape[1] < 4:
            return None

        coordinate_count = 3 if use_3d else 2
        side_indices = (
            ("left", self.LEFT),
            ("right", self.RIGHT),
        )
        candidates = []

        for side_name, indices in side_indices:
            if preferred_side is not None and side_name != preferred_side:
                continue

            joints = points[list(indices)]
            if not np.all(np.isfinite(joints[:, :4])):
                continue

            visibility = float(np.min(joints[:, 3]))
            if visibility < self.visibility_threshold:
                continue

            angle = self._angle(
                joints[0, :coordinate_count],
                joints[1, :coordinate_count],
                joints[2, :coordinate_count],
            )
            if angle is not None:
                candidates.append((angle, visibility, side_name))

        if not candidates:
            return None

        angle, _, side_name = max(
            candidates,
            key=lambda item: item[1],
        )

        self.selected_side = side_name
        self.last_side = side_name
        return float(angle)

    @staticmethod
    def _viewpoint_name(viewpoint) -> str:
        name = getattr(viewpoint, "name", None)
        return str(name if name is not None else viewpoint).lower()

    @staticmethod
    def _angle(a, b, c) -> float | None:
        ba = a - b
        bc = c - b
        denominator = float(np.linalg.norm(ba) * np.linalg.norm(bc))
        if denominator <= 1e-8:
            return None
        cosine = float(np.dot(ba, bc) / denominator)
        return float(np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0))))
