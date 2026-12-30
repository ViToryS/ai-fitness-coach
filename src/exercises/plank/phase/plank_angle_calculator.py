from __future__ import annotations

import numpy as np


class PlankAngleCalculator:
    """Вычисляет геометрию корпуса и рук для планки на предплечьях."""

    VISIBILITY_THRESHOLD = 0.5
    SIDES = {
        "left": {
            "shoulder": 11,
            "elbow": 13,
            "wrist": 15,
            "hip": 23,
            "ankle": 27,
        },
        "right": {
            "shoulder": 12,
            "elbow": 14,
            "wrist": 16,
            "hip": 24,
            "ankle": 28,
        },
    }

    def __init__(
        self,
        visibility_threshold: float = VISIBILITY_THRESHOLD,
        arm_limits: dict | None = None,
    ):
        self.visibility_threshold = float(visibility_threshold)
        limits = arm_limits or {}
        self.elbow_min = float(limits.get("elbow_min", 80.0))
        self.elbow_max = float(limits.get("elbow_max", 100.0))
        self.tilt_max = float(limits.get("tilt_max", 20.0))

    def calculate(
        self,
        landmarks,
        frame_shape=None,
        world_landmarks=None,
        preferred_side=None,
    ) -> dict | None:
        image_points = self._prepare_points(landmarks)
        if image_points is None:
            return None

        image_coordinates = self._image_coordinates(image_points, frame_shape)
        if image_coordinates is None:
            return None

        world_points = self._prepare_points(world_landmarks)
        side = self._select_side(image_points, preferred_side)
        if side is None:
            return None

        indices = self.SIDES[side]
        shoulder_index = indices["shoulder"]
        hip_index = indices["hip"]
        ankle_index = indices["ankle"]
        body_indices = [shoulder_index, hip_index, ankle_index]
        body_joints = image_coordinates[body_indices]

        body_line_angle = self._angle(
            body_joints[0],
            body_joints[1],
            body_joints[2],
        )
        body_axis_angle = self._axis_angle(
            body_joints[0],
            body_joints[2],
        )
        torso_axis_angle = self._axis_angle(
            body_joints[0],
            body_joints[1],
        )
        leg_axis_angle = self._axis_angle(
            body_joints[1],
            body_joints[2],
        )

        if (
            world_points is not None
            and self._points_visible(world_points, body_indices)
        ):
            world_body = world_points[body_indices, :3]
            body_line_angle = self._angle(
                world_body[0],
                world_body[1],
                world_body[2],
            )
            body_axis_angle = self._axis_angle(
                world_body[0],
                world_body[2],
            )
            torso_axis_angle = self._axis_angle(
                world_body[0],
                world_body[1],
            )
            leg_axis_angle = self._axis_angle(
                world_body[1],
                world_body[2],
            )

        if any(
            value is None
            for value in (
                body_line_angle,
                body_axis_angle,
                torso_axis_angle,
                leg_axis_angle,
            )
        ):
            return None

        result = {
            "side": side,
            "body_line_angle_deg": float(body_line_angle),
            "body_axis_angle_deg": float(body_axis_angle),
            "torso_axis_angle_deg": float(torso_axis_angle),
            "leg_axis_angle_deg": float(leg_axis_angle),
            "elbow_angle_deg": None,
            "upper_arm_tilt_deg": None,
            "arm_deviation_deg": None,
        }

        arm_indices = [
            shoulder_index,
            indices["elbow"],
            indices["wrist"],
        ]
        if not self._points_visible(image_points, arm_indices):
            return result

        image_arm = image_coordinates[arm_indices]
        elbow_angle = self._angle(
            image_arm[0],
            image_arm[1],
            image_arm[2],
        )
        upper_arm_tilt = self._vertical_tilt(
            image_arm[0],
            image_arm[1],
        )

        if (
            world_points is not None
            and self._points_visible(world_points, arm_indices)
        ):
            world_arm = world_points[arm_indices, :3]
            elbow_angle = self._angle(
                world_arm[0],
                world_arm[1],
                world_arm[2],
            )
            upper_arm_tilt = self._vertical_tilt(
                world_arm[0],
                world_arm[1],
            )

        if elbow_angle is None or upper_arm_tilt is None:
            return result

        arm_deviation = max(
            self.elbow_min - elbow_angle,
            elbow_angle - self.elbow_max,
            upper_arm_tilt - self.tilt_max,
        )
        result.update(
            {
                "elbow_angle_deg": float(elbow_angle),
                "upper_arm_tilt_deg": float(upper_arm_tilt),
                "arm_deviation_deg": float(arm_deviation),
            }
        )
        return result

    def _prepare_points(self, landmarks):
        if landmarks is None:
            return None
        try:
            points = np.asarray(landmarks, dtype=np.float64)
        except (TypeError, ValueError):
            return None
        if (
            points.ndim != 2
            or points.shape[0] < 33
            or points.shape[1] < 4
        ):
            return None
        return points

    def _image_coordinates(self, points, frame_shape):
        if frame_shape is None or len(frame_shape) < 2:
            return None
        height, width = frame_shape[:2]
        if height <= 0 or width <= 0:
            return None
        coordinates = points[:, :2].copy()
        coordinates[:, 0] *= float(width)
        coordinates[:, 1] *= float(height)
        return coordinates

    def _select_side(self, points, preferred_side):
        if preferred_side in self.SIDES:
            return (
                preferred_side
                if self._body_side_is_visible(points, preferred_side)
                else None
            )

        candidates = []
        for side in self.SIDES:
            if self._body_side_is_visible(points, side):
                indices = self.SIDES[side]
                required = [
                    indices["shoulder"],
                    indices["hip"],
                    indices["ankle"],
                ]
                visibility = float(np.min(points[required, 3]))
                candidates.append((visibility, side))

        if not candidates:
            return None
        return max(candidates, key=lambda item: item[0])[1]

    def _body_side_is_visible(self, points, side):
        indices = self.SIDES[side]
        return self._points_visible(
            points,
            [indices["shoulder"], indices["hip"], indices["ankle"]],
        )

    def _points_visible(self, points, indices):
        joints = points[indices]
        return bool(
            np.all(np.isfinite(joints[:, :4]))
            and np.min(joints[:, 3]) >= self.visibility_threshold
        )

    @staticmethod
    def _angle(first, vertex, last):
        first_vector = first - vertex
        last_vector = last - vertex
        denominator = float(
            np.linalg.norm(first_vector) * np.linalg.norm(last_vector)
        )
        if denominator <= 1e-8:
            return None
        cosine = float(np.dot(first_vector, last_vector) / denominator)
        return float(np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0))))

    @staticmethod
    def _axis_angle(start, end):
        vector = end - start
        if vector.shape[0] == 2:
            horizontal = abs(float(vector[0]))
            vertical = abs(float(vector[1]))
        else:
            horizontal = float(np.linalg.norm(vector[[0, 2]]))
            vertical = abs(float(vector[1]))
        if horizontal + vertical <= 1e-8:
            return None
        return float(np.degrees(np.arctan2(vertical, horizontal)))

    @staticmethod
    def _vertical_tilt(shoulder, elbow):
        vector = elbow - shoulder
        if vector.shape[0] == 2:
            horizontal = abs(float(vector[0]))
            vertical = abs(float(vector[1]))
        else:
            horizontal = float(np.linalg.norm(vector[[0, 2]]))
            vertical = abs(float(vector[1]))
        if horizontal + vertical <= 1e-8:
            return None
        return float(np.degrees(np.arctan2(horizontal, vertical)))
