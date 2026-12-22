from __future__ import annotations

import math
import time
from collections import deque

import numpy as np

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
    """Анализатор отжиманий с калибровкой упора лёжа и защитой от ложных фаз."""

    VIEWPOINT_RECHECK_AFTER_SEC = 3.0

    def __init__(self, clock=None):
        self._clock = clock or time.monotonic
        repository = ProfileRepository()
        self.profile = repository.load_exercise_profile("push_up")
        self.catalog = repository.load_metric_catalog()

        pose_config = self.profile["pose_requirements"]
        visibility = float(pose_config["required_landmarks_visibility_min"])
        readiness = self.profile["readiness"]

        self.required_ready_duration = float(
            readiness["stable_pose_duration_sec"]
        )
        self.ready_elbow_min = float(readiness["elbow_angle_min_deg"])
        self.ready_body_line_min = float(readiness["body_line_min_deg"])
        self.ready_vertical_ratio_max = float(
            readiness["body_axis_vertical_ratio_max"]
        )
        self.ready_angle_range_max = float(
            readiness["elbow_angle_range_max_deg"]
        )
        self.ready_visibility = float(
            readiness["required_landmark_visibility_min"]
        )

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
        self._tracking_reset_after_loss = False
        self._ready_since = None
        self._ready_angles = deque()
        self._is_ready = False
        self._ready_phase_since = None
        self._invalid_posture_since = None
        self._last_completed_top_angle = None

    def set_world_landmarks(self, landmarks) -> None:
        self.world_landmarks = (
            None if landmarks is None else np.asarray(landmarks).copy()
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

            if (
                not self._tracking_reset_after_loss
                and now - self._lost_since
                >= float(self.profile["tracking"]["lost_timeout"])
            ):
                events.extend(self._reset_after_tracking_loss())
                self._tracking_reset_after_loss = True
            return events

        self._lost_since = None
        self._tracking_reset_after_loss = False

        if self.viewpoint == Viewpoint.UNKNOWN:
            result = self.viewpoint_detector.update(landmarks, frame_shape)
            if result.viewpoint == Viewpoint.UNKNOWN:
                self._emit_status(
                    events,
                    "Определяю ракурс. Покажите плечи, таз и корпус полностью.",
                    "waiting",
                    0,
                )
                return events

            self.viewpoint = result.viewpoint
            self.viewpoint_count += 1
            self._reset_readiness()
            self.phase_detector.reset()
            self.last_phase = None
            events.append(
                ViewpointChanged(
                    viewpoint=self.viewpoint,
                    count=self.viewpoint_count,
                )
            )
            self._emit_status(
                events,
                f"Ракурс определён: {self.viewpoint.value}. "
                "Примите положение упора лёжа.",
                "waiting",
                0,
            )

        elbow_angle = self.elbow_angle_calculator.calculate(
            landmarks,
            viewpoint=self.viewpoint,
            world_landmarks=self.world_landmarks,
        )

        if elbow_angle is None:
            self._reset_readiness()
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
                "Не удаётся определить угол локтя. Покажите плечо, локоть и кисть.",
                "waiting",
                0,
            )
            return events

        posture_valid, body_line_angle = self._is_ready_posture(
            landmarks,
            frame_shape,
            elbow_angle,
        )

        if not self._is_ready:
            if not posture_valid:
                self._reset_readiness()
                self.phase_detector.update_angle(
                    elbow_angle,
                    posture_valid=False,
                )
                events.extend(
                    self.technique_analyzer.update(
                        phase_code=None,
                        viewpoint=self.viewpoint,
                        measurements={},
                    )
                )
                self._emit_status(
                    events,
                    "Примите положение упора лёжа: руки почти выпрямлены, "
                    "плечи, таз и ноги находятся на одной линии.",
                    "waiting",
                    0,
                )
                return events

            self._collect_ready_sample(elbow_angle, now)
            elapsed = now - self._ready_since
            stable = self._ready_angles_stable()

            if elapsed < self.required_ready_duration or not stable:
                remaining = max(
                    0,
                    math.ceil(self.required_ready_duration - elapsed),
                )
                self._emit_status(
                    events,
                    "Фиксирую исходное положение. Не начинайте движение.",
                    "waiting",
                    remaining,
                )
                self.phase_detector.update_angle(
                    elbow_angle,
                    posture_valid=False,
                )
                return events

            self._is_ready = True
            self.phase_detector.reset()
            self._ready_phase_since = now
            self._emit_status(
                events,
                f"Исходное положение принято. Ракурс: {self.viewpoint.value}.",
                "ready",
                0,
            )

        phase = self.phase_detector.update_angle(
            elbow_angle,
            posture_valid=posture_valid,
        )
        algorithm = self.phase_detector.algorithm
        phase_code = phase.code.upper() if phase is not None else None

        if phase_code == "READY" and not posture_valid:
            if self._invalid_posture_since is None:
                self._invalid_posture_since = now
            elif now - self._invalid_posture_since >= 0.45:
                self._reset_readiness()
                self.phase_detector.reset()
                phase_code = None
                phase = None
                events.extend(
                    self.technique_analyzer.update(
                        phase_code=None,
                        viewpoint=self.viewpoint,
                        measurements={},
                    )
                )
        else:
            self._invalid_posture_since = None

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
        elif algorithm.rep_aborted:
            self._last_completed_top_angle = None

        if phase_code == "READY" and self._last_completed_top_angle is not None:
            measurements["top_elbow_angle_deg"] = (
                self._last_completed_top_angle
            )

        if self.viewpoint == Viewpoint.SIDE:
            measured_body_line = self.body_line_calculator.calculate(
                landmarks,
                frame_shape,
            )
            if measured_body_line is not None:
                measurements["body_line_angle_deg"] = measured_body_line

        if self.viewpoint in (Viewpoint.FRONT, Viewpoint.DIAGONAL):
            elbow_flare = self.elbow_flare_calculator.calculate(
                landmarks,
                frame_shape,
            )
            if elbow_flare is not None:
                measurements["elbow_flare_angle_deg"] = elbow_flare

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

        self._check_viewpoint_during_ready(
            landmarks,
            frame_shape,
            phase_code,
            events,
            now,
        )

        return events

    def _is_ready_posture(self, landmarks, frame_shape, elbow_angle):
        """Проверяет именно горизонтальный упор лёжа, а не только угол рук."""
        if elbow_angle < self.ready_elbow_min:
            return False, None

        points = np.asarray(landmarks, dtype=np.float64)
        required = [11, 12, 15, 16, 23, 24, 27, 28]
        if (
            points.ndim != 2
            or points.shape[0] <= max(required)
            or points.shape[1] < 4
        ):
            return False, None

        visible = points[required, 3]
        if not np.all(np.isfinite(visible)) or np.min(visible) < self.ready_visibility:
            return False, None

        if self.world_landmarks is not None:
            world = np.asarray(self.world_landmarks, dtype=np.float64)
            if (
                world.ndim == 2
                and world.shape[0] > 28
                and world.shape[1] >= 4
            ):
                joints = world[[11, 12, 23, 24, 27, 28]]
                if (
                    np.all(np.isfinite(joints[:, :4]))
                    and np.min(joints[:, 3]) >= self.ready_visibility
                ):
                    shoulder = (joints[0, :3] + joints[1, :3]) / 2.0
                    hip = (joints[2, :3] + joints[3, :3]) / 2.0
                    ankle = (joints[4, :3] + joints[5, :3]) / 2.0
                    body_angle = self._angle(shoulder, hip, ankle)
                    axis = ankle - shoulder
                    axis_length = float(np.linalg.norm(axis))
                    if body_angle is None or axis_length <= 1e-6:
                        return False, body_angle
                    vertical_ratio = abs(float(axis[1])) / axis_length
                    return (
                        body_angle >= self.ready_body_line_min
                        and vertical_ratio <= self.ready_vertical_ratio_max,
                        body_angle,
                    )

        # Резервная проверка по 2D: пригодна прежде всего для бокового ракурса.
        body_line = self.body_line_calculator.calculate(
            landmarks,
            frame_shape,
        )
        if body_line is None or body_line < self.ready_body_line_min:
            return False, body_line

        height, width = frame_shape[:2]
        shoulder = (points[11, :2] + points[12, :2]) / 2.0
        ankle = (points[27, :2] + points[28, :2]) / 2.0
        axis = (ankle - shoulder) * np.array([width, height], dtype=np.float64)
        axis_length = float(np.linalg.norm(axis))
        if axis_length <= 1e-6:
            return False, body_line
        vertical_ratio = abs(float(axis[1])) / axis_length
        return (
            vertical_ratio <= self.ready_vertical_ratio_max,
            body_line,
        )

    @staticmethod
    def _angle(a, b, c):
        ba = a - b
        bc = c - b
        denominator = float(np.linalg.norm(ba) * np.linalg.norm(bc))
        if denominator <= 1e-8:
            return None
        cosine = float(np.dot(ba, bc) / denominator)
        return float(np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0))))

    def _collect_ready_sample(self, angle, now):
        if self._ready_since is None:
            self._ready_since = now
            self._ready_angles.clear()
        self._ready_angles.append((now, float(angle)))
        while self._ready_angles and now - self._ready_angles[0][0] > 1.2:
            self._ready_angles.popleft()

    def _ready_angles_stable(self):
        if len(self._ready_angles) < 3:
            return False
        values = [value for _, value in self._ready_angles]
        return max(values) - min(values) <= self.ready_angle_range_max

    def _check_viewpoint_during_ready(
        self,
        landmarks,
        frame_shape,
        phase_code,
        events,
        now,
    ):
        if phase_code != "READY":
            self._ready_phase_since = None
            self.viewpoint_detector.reset()
            return

        if self._ready_phase_since is None:
            self._ready_phase_since = now
            self.viewpoint_detector.reset()
            return

        if now - self._ready_phase_since < self.VIEWPOINT_RECHECK_AFTER_SEC:
            return

        result = self.viewpoint_detector.update(landmarks, frame_shape)
        if result.viewpoint in (Viewpoint.UNKNOWN, self.viewpoint):
            return

        self.viewpoint = result.viewpoint
        self.viewpoint_count += 1
        self._reset_readiness()
        self.phase_detector.reset()
        self.viewpoint_detector.reset()
        events.extend(self.technique_analyzer.reset())
        self.last_phase = None
        self._last_completed_top_angle = None

        events.append(
            ViewpointChanged(
                viewpoint=self.viewpoint,
                count=self.viewpoint_count,
            )
        )
        self._emit_status(
            events,
            f"Обнаружена смена ракурса: {self.viewpoint.value}. "
            "Повторно примите исходное положение.",
            "waiting",
            0,
        )

    def _reset_readiness(self):
        self._ready_since = None
        self._ready_angles.clear()
        self._is_ready = False
        self._ready_phase_since = None
        self._invalid_posture_since = None

    def _reset_after_tracking_loss(self):
        self.viewpoint_detector.reset()
        self.viewpoint = Viewpoint.UNKNOWN
        self._reset_readiness()
        self.phase_detector.reset()
        self.last_phase = None
        self._last_completed_top_angle = None
        self._lost_since = None
        self.last_status = None
        return self.technique_analyzer.reset()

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
        events = self.technique_analyzer.reset()
        self.world_landmarks = None
        self.viewpoint = Viewpoint.UNKNOWN
        self.viewpoint_count = 0
        self.last_phase = None
        self.last_status = None
        self.repetition_count = 0
        self._lost_since = None
        self._tracking_reset_after_loss = False
        self._last_completed_top_angle = None
        self._reset_readiness()
        return events
