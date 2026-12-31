
from __future__ import annotations

import numpy as np


class JointAngleCalculator:

    def __init__(
        self,
        metric_definition: dict,
        viewpoint_policy: dict,
        visibility_threshold: float,
    ):
        self.metric_definition = metric_definition
        self.viewpoint_policy = viewpoint_policy
        self.visibility_threshold = max(
            visibility_threshold,
            metric_definition["reliability"][
                "required_landmark_visibility_min"
            ],
        )

        self.calculation = metric_definition["calculation"]
        self.landmark_sets = metric_definition["landmark_sets"]

        phase_signal = viewpoint_policy["phase_signal"]

        self.selection = phase_signal["selection"]
        self.landmark_sides = phase_signal["landmark_sides"]

    def calculate(self, landmarks) -> float | None:
        if landmarks is None:
            return None

        points = np.asarray(landmarks)

        if (
            points.ndim != 2
            or points.shape[1] < 4
        ):
            return None

        angles = {}

        for side in self.landmark_sides:
            landmark_roles = self.landmark_sets.get(side)

            if landmark_roles is None:
                continue

            angle, visibility = self._calculate_side(
                points,
                landmark_roles,
            )

            if angle is not None:
                angles[side] = (angle, visibility)

        if not angles:
            return None

        if self.selection == "most_visible_reliable_side":
            return max(
                angles.values(),
                key=lambda item: item[1],
            )[0]

        if (
            self.selection
            == "most_visible_reliable_side_or_compare_both_if_reliable"
        ):
            if len(angles) == len(self.landmark_sides):
                return float(
                    np.mean([
                        item[0]
                        for item in angles.values()
                    ])
                )

            return max(
                angles.values(),
                key=lambda item: item[1],
            )[0]

        if self.selection == "use_reliable_3d_angles":
            return float(
                np.mean([
                    item[0]
                    for item in angles.values()
                ])
            )

        return None

    def _calculate_side(
        self,
        points: np.ndarray,
        landmark_roles: dict,
    ) -> tuple[float | None, float]:
        vertex_role = self.calculation["vertex_role"]
        arm_roles = self.calculation["arm_roles"]

        indices = [
            landmark_roles[arm_roles[0]],
            landmark_roles[vertex_role],
            landmark_roles[arm_roles[1]],
        ]

        if max(indices) >= len(points):
            return None, 0.0

        joints = points[indices]

        if not np.all(np.isfinite(joints)):
            return None, 0.0

        visibility = float(np.min(joints[:, 3]))

        if visibility < self.visibility_threshold:
            return None, visibility

        angle = self._angle(
            joints[0, :3],
            joints[1, :3],
            joints[2, :3],
        )

        return angle, visibility

    @staticmethod
    def _angle(a, b, c) -> float | None:
        ba = a - b
        bc = c - b

        denominator = (
            np.linalg.norm(ba)
            * np.linalg.norm(bc)
        )

        if denominator <= 1e-8:
            return None

        cosine = np.dot(ba, bc) / denominator
        cosine = np.clip(cosine, -1.0, 1.0)

        return float(np.degrees(np.arccos(cosine)))
