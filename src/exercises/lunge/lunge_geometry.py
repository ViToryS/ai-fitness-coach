import numpy as np

from src.exercises.base.geometry import (
    joint_angle,
    to_pixels,
    to_points,
    visibility,
)


class LungeGeometry:

    LEGS = {
        "left": (23, 25, 27, 29, 31),
        "right": (24, 26, 28, 30, 32),
    }

    def __init__(self, config):
        self.visibility_min = float(config["leg_visibility_min"])
        self.split_ratio_min = float(config["split_ratio_min"])
        self.depth_gap_min = float(config["front_leg_depth_gap_m"])

    def knee_angles(self, landmarks, world_landmarks, frame_shape, side_view):
        image = to_points(landmarks)

        if image is None:
            return {}

        if side_view:
            coordinates = to_pixels(image, frame_shape)
        else:
            world = to_points(world_landmarks)

            if world is None:
                return {}

            coordinates = world[:, :3]

        angles = {}

        for side, (hip, knee, ankle, _, _) in self.LEGS.items():
            if visibility(image, (hip, knee, ankle)) < self.visibility_min:
                continue

            angle = joint_angle(
                coordinates[hip], coordinates[knee], coordinates[ankle]
            )

            if angle is not None:
                angles[side] = angle

        return angles

    def side_legs(self, landmarks, frame_shape):
        image = to_points(landmarks)

        if image is None:
            return None

        if min(
            visibility(image, (25, 27)),
            visibility(image, (26, 28)),
        ) < self.visibility_min:
            return None

        pixels = to_pixels(image, frame_shape)
        shank = max(
            np.linalg.norm(pixels[25] - pixels[27]),
            np.linalg.norm(pixels[26] - pixels[28]),
        )
        gap = pixels[27, 0] - pixels[28, 0]

        if shank <= 1.0 or abs(gap) / shank < self.split_ratio_min:
            return None

        direction = (
            pixels[31, 0] - pixels[29, 0]
            + pixels[32, 0] - pixels[30, 0]
        )

        if abs(direction) < 0.05 * shank:
            direction = pixels[0, 0] - (pixels[11, 0] + pixels[12, 0]) / 2

        if direction == 0:
            return None

        if gap * direction > 0:
            return "left", "right"

        return "right", "left"

    def front_view_leg(self, landmarks, world_landmarks):
        world = to_points(world_landmarks)

        if world is not None:
            gap = world[27, 2] - world[28, 2]

            if abs(gap) >= self.depth_gap_min:
                return "left" if gap < 0 else "right"

        image = to_points(landmarks)

        if image is None:
            return None

        gap = image[27, 1] - image[28, 1]

        if abs(gap) < 0.04:
            return None

        return "left" if gap > 0 else "right"

    def knee_inward_percent(self, landmarks, frame_shape, side):
        image = to_points(landmarks)

        if image is None or side is None:
            return None

        hip, knee, ankle, _, toe = self.LEGS[side]
        other_hip = 24 if side == "left" else 23

        if visibility(image, (hip, knee, ankle, toe)) < self.visibility_min:
            return None

        pixels = to_pixels(image, frame_shape)
        inward = np.sign(pixels[other_hip, 0] - pixels[hip, 0])
        leg_length = np.linalg.norm(pixels[hip] - pixels[ankle])

        if inward == 0 or leg_length <= 1.0:
            return None

        knee_offset = inward * pixels[knee, 0]
        foot_limit = max(
            inward * pixels[ankle, 0],
            inward * pixels[toe, 0],
        )

        return float(max(0.0, knee_offset - foot_limit) / leg_length * 100.0)

    def torso_lean_2d(self, landmarks, frame_shape):
        image = to_points(landmarks)

        if image is None:
            return None

        if max(
            visibility(image, (11, 23)),
            visibility(image, (12, 24)),
        ) < self.visibility_min:
            return None

        pixels = to_pixels(image, frame_shape)
        shoulders = (pixels[11] + pixels[12]) / 2
        hips = (pixels[23] + pixels[24]) / 2
        vector = shoulders - hips

        if np.linalg.norm(vector) <= 1.0:
            return None

        return float(np.degrees(np.arctan2(abs(vector[0]), -vector[1])))
