from collections import deque

import numpy as np

from src.exercises.base.phase import ExercisePhase
from src.exercises.base.rep_session_analyzer import RepSessionAnalyzer
from src.exercises.lunge.lunge_geometry import LungeGeometry
from src.exercises.squat.squat_viewpoint_detector import (
    SquatViewpointDetector,
)
from src.models.viewpoint import Viewpoint


class LungeSessionAnalyzer(RepSessionAnalyzer):

    PROFILE_CODE = "lunge"
    PHASES = {
        "READY": ExercisePhase("ready", "Исходное положение"),
        "DESCENT": ExercisePhase("descent", "Опускание"),
        "BOTTOM": ExercisePhase("bottom", "Нижняя точка"),
        "ASCENT": ExercisePhase("ascent", "Подъём"),
    }

    def __init__(self, clock=None):
        super().__init__(clock)
        self.geometry = LungeGeometry(self.profile["geometry"])
        readiness = self.profile["readiness"]
        self.ready_knee_min = float(readiness["knee_angle_min_deg"])
        self.ready_torso_max = float(readiness["torso_lean_max_deg"])
        self.split_knee_max = float(
            self.profile["geometry"]["split_knee_angle_max_deg"]
        )
        self._front_window = deque(maxlen=3)
        self._rear_window = deque(maxlen=3)
        self._front_min = None
        self._rear_min = None
        self._split_frames = 0
        self._front_side = None

    def highlight_aliases(self):
        if self._front_side is None:
            return {}

        rear = "right" if self._front_side == "left" else "left"
        return {
            "front_leg": f"{self._front_side}_leg",
            "rear_leg": f"{rear}_leg",
        }

    def create_viewpoint_detector(self):
        return SquatViewpointDetector()

    def _angles(self, landmarks, frame_shape):
        return self.geometry.knee_angles(
            landmarks,
            self.world_landmarks,
            frame_shape,
            self.viewpoint == Viewpoint.SIDE,
        )

    def ready_value(self, landmarks, frame_shape):
        angles = self._angles(landmarks, frame_shape)

        if len(angles) < 2:
            return None, "Покажите обе ноги полностью."

        if min(angles.values()) < self.ready_knee_min:
            return None, "Встаньте прямо, выпрямите ноги."

        lean = self.geometry.torso_lean_2d(landmarks, frame_shape)

        if lean is None or lean > self.ready_torso_max:
            return None, "Держите корпус вертикально."

        return float(np.mean(list(angles.values()))), ""

    def signal(self, landmarks, frame_shape):
        angles = self._angles(landmarks, frame_shape)

        if not angles:
            return None

        return float(np.mean(list(angles.values())))

    def rep_is_valid(self):
        return self.viewpoint != Viewpoint.SIDE or self._split_frames >= 2

    def viewpoint_guidance(self):
        if self.viewpoint == Viewpoint.DIAGONAL:
            return (
                "Для проверки техники поставьте камеру сбоку "
                "или прямо перед собой."
            )

        return None

    def reset_exercise_state(self):
        self._front_window.clear()
        self._rear_window.clear()
        self._front_min = None
        self._rear_min = None
        self._split_frames = 0

    def measure(self, phase_code, landmarks, frame_shape):
        if phase_code == "READY":
            self.reset_exercise_state()
            return {}

        if phase_code is None:
            return {}

        measurements = {}

        if self.viewpoint == Viewpoint.SIDE:
            self._track_depth(landmarks, frame_shape)

            if self._front_min is not None:
                measurements["front_knee_min_angle"] = self._front_min

            if self._rear_min is not None:
                measurements["rear_knee_min_angle"] = self._rear_min

            lean = self.geometry.torso_lean_2d(landmarks, frame_shape)

            if lean is not None:
                measurements["torso_inclination_deg"] = lean

        if self.viewpoint == Viewpoint.FRONT:
            side = self.geometry.front_view_leg(
                landmarks, self.world_landmarks
            )
            self._front_side = side or self._front_side
            inward = self.geometry.knee_inward_percent(
                landmarks, frame_shape, side
            )

            if inward is not None:
                measurements["front_knee_inward_percent"] = inward

        return measurements

    def _track_depth(self, landmarks, frame_shape):
        legs = self.geometry.side_legs(landmarks, frame_shape)
        angles = self._angles(landmarks, frame_shape)

        if legs is None or len(angles) < 2:
            return

        front, rear = legs
        self._front_side = front

        if max(angles[front], angles[rear]) > self.split_knee_max:
            return

        self._split_frames += 1
        self._front_window.append(angles[front])
        self._rear_window.append(angles[rear])

        if len(self._front_window) < 2:
            return

        front_value = float(np.median(self._front_window))
        rear_value = float(np.median(self._rear_window))

        if self._front_min is None or front_value < self._front_min:
            self._front_min = front_value

        if self._rear_min is None or rear_value < self._rear_min:
            self._rear_min = rear_value
