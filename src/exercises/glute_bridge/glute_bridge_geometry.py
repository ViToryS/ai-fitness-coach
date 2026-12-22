import numpy as np

from src.exercises.base.geometry import (
    joint_angle,
    to_pixels,
    to_points,
    visibility,
)


class GluteBridgeGeometry:

    SIDES = {
        "left": (11, 23, 25, 27),
        "right": (12, 24, 26, 28),
    }

    def __init__(self, config):
        self.visibility_min = float(config["visibility_min"])

    def calculate(
        self,
        landmarks,
        world_landmarks,
        frame_shape,
        side_view,
        preferred_side=None,
    ):
        image = to_points(landmarks)

        if image is None:
            return None

        side = preferred_side or max(
            self.SIDES,
            key=lambda name: visibility(image, self.SIDES[name]),
        )
        shoulder, hip, knee, ankle = self.SIDES[side]

        if visibility(image, (shoulder, hip, knee)) < self.visibility_min:
            return None

        if side_view:
            coordinates = to_pixels(image, frame_shape)
            torso = coordinates[shoulder] - coordinates[hip]
            horizontal = abs(torso[0])
        else:
            world = to_points(world_landmarks)

            if world is None:
                return None

            coordinates = world[:, :3]
            torso = coordinates[shoulder] - coordinates[hip]
            horizontal = np.linalg.norm(torso[[0, 2]])

        hip_angle = joint_angle(
            coordinates[shoulder], coordinates[hip], coordinates[knee]
        )

        if hip_angle is None:
            return None

        extension = hip_angle

        if side_view and self._hip_above_line(
            coordinates[shoulder], coordinates[hip], coordinates[knee]
        ):
            extension = 360.0 - hip_angle

        knee_angle = None

        if visibility(image, (knee, ankle)) >= self.visibility_min:
            knee_angle = joint_angle(
                coordinates[hip], coordinates[knee], coordinates[ankle]
            )

        return {
            "side": side,
            "extension": float(extension),
            "knee_angle": knee_angle,
            "torso_tilt": float(
                np.degrees(np.arctan2(abs(torso[1]), horizontal))
            ),
        }

    @staticmethod
    def _hip_above_line(shoulder, hip, knee):
        span = knee[0] - shoulder[0]

        if abs(span) < 1.0:
            return False

        ratio = (hip[0] - shoulder[0]) / span
        line_y = shoulder[1] + ratio * (knee[1] - shoulder[1])

        return bool(hip[1] < line_y)
