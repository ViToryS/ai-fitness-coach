from __future__ import annotations

import time

from src.exercises.base.analysis_event import (
    PhaseChanged,
    SessionStatusChanged,
    ViewpointChanged,
)
from src.exercises.base.frame_analyzer import FrameAnalyzer
from src.exercises.base.technique.technique_analyzer import TechniqueAnalyzer
from src.exercises.push_up.phase.body_line_calculator import BodyLineCalculator
from src.exercises.push_up.phase.elbow_angle_calculator import ElbowAngleCalculator
from src.exercises.push_up.phase.elbow_flare_calculator import ElbowFlareCalculator
from src.exercises.push_up.push_up_phase_detector import PushUpPhaseDetector
from src.exercises.push_up.push_up_viewpoint_detector import PushUpViewpointDetector
from src.infra.profile_repository import ProfileRepository
from src.models.viewpoint import Viewpoint


class PushUpSessionAnalyzer(FrameAnalyzer):
    """Единый анализатор фаз, повторений и ошибок техники отжиманий."""

    def __init__(self, clock=None):
        self._clock = clock or time.monotonic
        repository = ProfileRepository()
        self.profile = repository.load_exercise_profile("push_up")
        self.catalog = repository.load_metric_catalog()

        pose_config = self.profile["pose_requirements"]
        visibility = float(pose_config["required_landmarks_visibility_min"])

        self.elbow_angle_calculator = ElbowAngleCalculator(
            visibility_threshold=visibility
        )
        self.body_line_calculator = BodyLineCalculator(
            visibility_threshold=visibility
        )
        self.elbow_flare_calculator = ElbowFlareCalculator(
            visibility_threshold=visibility
        )

        self.viewpoint_detector = PushUpViewpointDetector()
        self.phase_detector = PushUpPhaseDetector(
            clock=self._clock,
            config=self.profile["phase_detection"],
        )
        self.technique_analyzer = TechniqueAnalyzer(
            rules=self.profile["technique_checks"],
            clock=self._clock,
        )

        self.world_landmarks = None
        self.viewpoint = Viewpoint.UNKNOWN
        self.viewpoint_count = 0
        self.last_phase = None
        self.last_status = None
        self.repetition_count = 0
        self._lost_since = None
        self._last_completed_top_angle = None

    def set_world_landmarks(self, landmarks) -> None:
        self.world_landmarks = (
            None if landmarks is None else landmarks.copy()
        )

    def update(self, landmarks, frame_shape) -> list:
        events = []
        now = self._clock()

        if landmarks is None:
            if self._lost_since is None:
                self._lost_since = now

            self.phase_detector.update_angle(None)
            events.extend(
                self.technique_analyzer.update(
                    phase_code=None,
                    viewpoint=self.viewpoint,
                    measurements={},
                )
            )

            if now - self._lost_since > self.profile["tracking"]["lost_timeout"]:
                self.viewpoint_detector.reset()
                self.viewpoint = Viewpoint.UNKNOWN
                self.last_phase = None
                self._last_completed_top_angle = None
            return events

        self._lost_since = None

        if self.viewpoint == Viewpoint.UNKNOWN:
            result = self.viewpoint_detector.update(landmarks, frame_shape)
            if result.viewpoint == Viewpoint.UNKNOWN:
                self._emit_status(
                    events,
                    "Определяю ракурс камеры. Покажите корпус и руки полностью.",
                    "waiting",
                    0,
                )
                return events

            self.viewpoint = result.viewpoint
            self.viewpoint_count += 1
            events.append(
                ViewpointChanged(
                    viewpoint=self.viewpoint,
                    count=self.viewpoint_count,
                )
            )
            self._emit_status(
                events,
                f"Ракурс определён: {self.viewpoint.value}. "
                "Примите верхнее положение для отжимания.",
                "waiting",
                0,
            )

        elbow_angle = self.elbow_angle_calculator.calculate(
            landmarks,
            viewpoint=self.viewpoint,
            world_landmarks=self.world_landmarks,
        )

        if elbow_angle is None:
            self.phase_detector.update_angle(None)
            events.extend(
                self.technique_analyzer.update(
                    phase_code=None,
                    viewpoint=self.viewpoint,
                    measurements={},
                )
            )
            self._emit_status(
                events,
                "Не удаётся надёжно определить угол локтя. "
                "Покажите плечо, локоть и запястье.",
                "waiting",
                0,
            )
            return events

        phase = self.phase_detector.update_angle(elbow_angle)
        algorithm = self.phase_detector.algorithm
        phase_code = phase.code.upper() if phase is not None else None

        measurements = {}

        if phase_code == "ASCENT" and algorithm.rep_min_angle is not None:
            measurements["minimum_elbow_angle_deg"] = float(
                algorithm.rep_min_angle
            )

        if algorithm.rep_finished:
            self.repetition_count += 1
            self._last_completed_top_angle = float(elbow_angle)
            events.append(
                SessionStatusChanged(
                    message=f"Повторения: {self.repetition_count}",
                    state="repetition",
                    countdown=self.repetition_count,
                )
            )

        if self._last_completed_top_angle is not None:
            measurements["top_elbow_angle_deg"] = (
                self._last_completed_top_angle
            )

        if self.viewpoint == Viewpoint.SIDE:
            body_line_angle = self.body_line_calculator.calculate(
                landmarks,
                frame_shape,
            )
            if body_line_angle is not None:
                measurements["body_line_angle_deg"] = body_line_angle

        if self.viewpoint in (Viewpoint.FRONT, Viewpoint.DIAGONAL):
            elbow_flare_angle = self.elbow_flare_calculator.calculate(
                landmarks,
                frame_shape,
            )
            if elbow_flare_angle is not None:
                measurements["elbow_flare_angle_deg"] = elbow_flare_angle

        if phase is not None and phase != self.last_phase:
            self.last_phase = phase
            events.append(PhaseChanged(phase=phase))

        events.extend(
            self.technique_analyzer.update(
                phase_code=phase_code,
                viewpoint=self.viewpoint,
                measurements=measurements,
            )
        )

        return events

    def _emit_status(self, events, message, state, countdown):
        status = (message, state, countdown)
        if status == self.last_status:
            return
        self.last_status = status
        events.append(
            SessionStatusChanged(
                message=message,
                state=state,
                countdown=countdown,
            )
        )

    def reset(self):
        self.viewpoint_detector.reset()
        self.phase_detector.reset()
        self.technique_analyzer.reset()
        self.world_landmarks = None
        self.viewpoint = Viewpoint.UNKNOWN
        self.viewpoint_count = 0
        self.last_phase = None
        self.last_status = None
        self.repetition_count = 0
        self._lost_since = None
        self._last_completed_top_angle = None
