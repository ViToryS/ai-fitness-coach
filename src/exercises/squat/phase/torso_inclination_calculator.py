from __future__ import annotations

import numpy as np


class TorsoInclinationCalculator:
    """Вычисляет наклон корпуса относительно вертикали в сагиттальной плоскости.

    Используются 3D world landmarks MediaPipe Pose.

    Середина плеч соединяется с серединой таза.
    Поперечная ось таза используется для исключения боковой
    составляющей наклона, чтобы результат меньше зависел
    от поворота человека относительно камеры.

    Возвращается величина угла от вертикали в градусах.
    """

    EPSILON = 1e-6

    def __init__(
        self,
        metric_definition: dict,
        visibility_threshold: float,
    ):
        self.metric_definition = metric_definition

        metric_threshold = float(
            metric_definition["reliability"][
                "required_landmark_visibility_min"
            ]
        )

        self.visibility_threshold = max(
            float(visibility_threshold),
            metric_threshold,
        )

        landmark_groups = metric_definition["landmark_groups"]

        self.shoulder_indices = tuple(
            landmark_groups["shoulder_center"]
        )

        self.hip_indices = tuple(
            landmark_groups["hip_center"]
        )

        self.required_indices = (
            self.shoulder_indices + self.hip_indices
        )

    def calculate(self, landmarks) -> float | None:
        """Возвращает наклон корпуса от вертикали в градусах.

        Если необходимые точки недостаточно видимы или геометрия
        некорректна, возвращается None.
        """

        if landmarks is None:
            return None

        points = np.asarray(
            landmarks,
            dtype=np.float64,
        )

        if (
            points.ndim != 2
            or points.shape[1] < 4
            or points.shape[0] <= max(self.required_indices)
        ):
            return None

        joints = points[list(self.required_indices)]

        if not np.all(np.isfinite(joints[:, :4])):
            return None

        visibility = float(
            np.min(joints[:, 3])
        )

        if visibility < self.visibility_threshold:
            return None

        shoulder_center = np.mean(
            points[list(self.shoulder_indices), :3],
            axis=0,
        )

        hip_center = np.mean(
            points[list(self.hip_indices), :3],
            axis=0,
        )

        torso_vector = (
            shoulder_center - hip_center
        )

        torso_length = float(
            np.linalg.norm(torso_vector)
        )

        if torso_length <= self.EPSILON:
            return None

        # Поперечная ось таза: от левого бедра к правому.
        lateral_axis = (
            points[self.hip_indices[1], :3]
            - points[self.hip_indices[0], :3]
        )

        # Вертикальная составляющая не должна влиять
        # на направление поперечной оси.
        lateral_axis[1] = 0.0

        lateral_length = float(
            np.linalg.norm(lateral_axis)
        )

        if lateral_length <= self.EPSILON:
            return None

        lateral_axis /= lateral_length

        # Исключаем боковую составляющую движения корпуса.
        # Остаётся проекция в сагиттальной плоскости.
        sagittal_vector = (
            torso_vector
            - np.dot(torso_vector, lateral_axis)
            * lateral_axis
        )

        sagittal_length = float(
            np.linalg.norm(sagittal_vector)
        )

        if sagittal_length <= self.EPSILON:
            return None

        # В world landmarks MediaPipe вертикальная ось — Y.
        # Плечи должны находиться выше таза.
        vertical_component = -float(
            sagittal_vector[1]
        )

        if vertical_component <= self.EPSILON:
            return None

        horizontal_component = float(
            np.linalg.norm(
                sagittal_vector[[0, 2]]
            )
        )

        angle = np.degrees(
            np.arctan2(
                horizontal_component,
                vertical_component,
            )
        )

        if not np.isfinite(angle):
            return None

        return float(angle)