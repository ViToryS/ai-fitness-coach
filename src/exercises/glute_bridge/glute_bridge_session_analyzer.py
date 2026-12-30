from src.exercises.base.phase import ExercisePhase
from src.exercises.base.rep_session_analyzer import RepSessionAnalyzer
from src.exercises.glute_bridge.glute_bridge_geometry import (
    GluteBridgeGeometry,
)
from src.exercises.glute_bridge.glute_bridge_viewpoint_detector import (
    GluteBridgeViewpointDetector,
)
from src.models.viewpoint import Viewpoint


class GluteBridgeSessionAnalyzer(RepSessionAnalyzer):

    PROFILE_CODE = "glute_bridge"
    PHASES = {
        "READY": ExercisePhase("ready", "Исходное положение"),
        "DESCENT": ExercisePhase("lift", "Подъём таза"),
        "BOTTOM": ExercisePhase("top", "Верхняя точка"),
        "ASCENT": ExercisePhase("lower", "Опускание таза"),
    }

    def __init__(self, clock=None):
        super().__init__(clock)
        self.geometry = GluteBridgeGeometry(self.profile["geometry"])
        self.readiness = self.profile["readiness"]
        self.movement_tilt_max = float(
            self.profile["geometry"]["movement_torso_tilt_max_deg"]
        )
        self.selected_side = None
        self._candidate_side = None

    def create_viewpoint_detector(self):
        policy = self.profile["viewpoint_policy"]
        return GluteBridgeViewpointDetector(
            side_ratio_max=policy["side_width_ratio_max"],
            front_ratio_min=policy["front_width_ratio_min"],
        )

    def _geometry(self, landmarks, frame_shape):
        return self.geometry.calculate(
            landmarks,
            self.world_landmarks,
            frame_shape,
            self.viewpoint == Viewpoint.SIDE,
            preferred_side=self.selected_side,
        )

    def ready_value(self, landmarks, frame_shape):
        data = self._geometry(landmarks, frame_shape)

        if data is None or data["knee_angle"] is None:
            return None, "Покажите плечи, таз, колени и стопы."

        if data["torso_tilt"] > self.readiness["torso_tilt_max_deg"]:
            return None, "Лягте на спину."

        if not (
            self.readiness["knee_angle_min_deg"]
            <= data["knee_angle"]
            <= self.readiness["knee_angle_max_deg"]
        ):
            return None, "Согните ноги в коленях, стопы поставьте на пол."

        if not (
            self.readiness["hip_angle_min_deg"]
            <= data["extension"]
            <= self.readiness["hip_angle_max_deg"]
        ):
            return None, "Опустите таз на пол."

        self._candidate_side = data["side"]
        return data["extension"], ""

    def on_ready(self):
        self.selected_side = self._candidate_side

    def reset_exercise_state(self):
        self.selected_side = None

    def signal(self, landmarks, frame_shape):
        data = self._geometry(landmarks, frame_shape)

        if data is None or data["torso_tilt"] > self.movement_tilt_max:
            return None

        return 180.0 - data["extension"]

    def viewpoint_guidance(self):
        if self.viewpoint != Viewpoint.SIDE:
            return "Для проверки техники поставьте камеру сбоку."

        return None

    def measure(self, phase_code, landmarks, frame_shape):
        if self.viewpoint != Viewpoint.SIDE or phase_code in (None, "READY"):
            return {}

        measurements = {}

        if self.algorithm.rep_min_raw is not None:
            measurements["rep_max_hip_angle"] = (
                180.0 - self.algorithm.rep_min_raw
            )

        data = self._geometry(landmarks, frame_shape)

        if data is not None:
            measurements["hip_overextension_deg"] = max(
                0.0, data["extension"] - 180.0
            )

        return measurements
