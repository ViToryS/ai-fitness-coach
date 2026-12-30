from __future__ import annotations

import time

import numpy as np

from src.exercises.base.analysis_event import (
    PhaseChanged,
    SessionStatusChanged,
    TechniqueErrorCleared,
    TechniqueErrorDetected,
    ViewpointChanged,
)
from src.exercises.base.frame_analyzer import FrameAnalyzer
from src.exercises.base.phase import ExercisePhase
from src.exercises.base.technique.technique_analyzer import TechniqueAnalyzer
from src.exercises.plank.phase.plank_angle_calculator import PlankAngleCalculator
from src.exercises.plank.phase.plank_phase_algorithm import PlankPhaseAlgorithm
from src.exercises.plank.plank_viewpoint_detector import PlankViewpointDetector
from src.infra.profile_repository import ProfileRepository
from src.models.viewpoint import Viewpoint


class PlankSessionAnalyzer(FrameAnalyzer):
    """Комплексный анализ статической планки, ракурса и двух ошибок техники."""

    PHASES = {
        PlankPhaseAlgorithm.READY: ExercisePhase(
            "ready",
            "Исходное положение",
        ),
        PlankPhaseAlgorithm.HOLD: ExercisePhase(
            "hold",
            "Удержание планки",
        ),
        PlankPhaseAlgorithm.NO_POSE: ExercisePhase(
            "no_pose",
            "Поза не обнаружена",
        ),
    }

    TIME_STATUS_INTERVAL_SEC = 1.0

    def __init__(self, clock=None):
        self._clock = clock or time.monotonic
        self.profile = ProfileRepository().load_exercise_profile("plank")
        pose_config = self.profile["pose_requirements"]
        visibility = float(
            pose_config["required_landmarks_visibility_min"]
        )

        arm_limits = next(
            (
                rule["arm_limits"]
                for rule in self.profile["technique_checks"]
                if "arm_limits" in rule
            ),
            None,
        )
        self.calculator = PlankAngleCalculator(visibility, arm_limits)
        self.phase_algorithm = PlankPhaseAlgorithm(
            clock=self._clock,
            config=self.profile["phase_detection"],
        )
        viewpoint_config = self.profile["viewpoint_policy"]
        self.viewpoint_detector = PlankViewpointDetector(
            visibility_threshold=visibility,
            side_threshold=float(
                viewpoint_config["side_width_ratio_max"]
            ),
            front_threshold=float(
                viewpoint_config["front_width_ratio_min"]
            ),
        )
        self.viewpoint_reset_after_loss_sec = float(
            self.profile["tracking"]["viewpoint_reset_after_loss_sec"]
        )
        self.technique_analyzer = TechniqueAnalyzer(
            rules=self.profile["technique_checks"],
            clock=self._clock,
        )

        self.world_landmarks = None
        self.viewpoint = Viewpoint.UNKNOWN
        self.viewpoint_count = 0
        self.selected_side = None
        self.last_phase = None
        self.last_status = None
        self.active_errors = set()
        self._last_valid_pose_time = None
        self._last_frame_time = None
        self._last_time_status = None
        self._total_hold_sec = 0.0
        self._correct_hold_sec = 0.0
        self._front_guidance_sent = False

    def set_world_landmarks(self, landmarks) -> None:
        self.world_landmarks = (
            None if landmarks is None else np.asarray(landmarks).copy()
        )

    def update(self, landmarks, frame_shape) -> list:
        events = []
        now = self._clock()

        if landmarks is None:
            phase_code = self.phase_algorithm.update(None)
            self._append_phase_event(events, phase_code)
            events.extend(self._update_technique(phase_code, {}))
            if (
                self._last_valid_pose_time is not None
                and now - self._last_valid_pose_time
                >= self.viewpoint_reset_after_loss_sec
            ):
                self._reset_viewpoint_tracking()
            self._last_frame_time = now
            return events

        self._last_valid_pose_time = now
        self._update_viewpoint(landmarks, frame_shape, events)

        metrics = self.calculator.calculate(
            landmarks,
            frame_shape,
            world_landmarks=self.world_landmarks,
            preferred_side=self.selected_side,
        )
        phase_code = self.phase_algorithm.update(metrics)
        if phase_code != PlankPhaseAlgorithm.HOLD:
            self.selected_side = None
        elif metrics is not None and self.selected_side is None:
            self.selected_side = metrics["side"]
        previous_phase = self.last_phase
        self._append_phase_event(events, phase_code)

        measurements = metrics or {}
        technique_events = self.technique_analyzer.update(
            phase_code=phase_code,
            viewpoint=self.viewpoint,
            measurements=measurements,
        )
        events.extend(technique_events)
        self._update_active_errors(technique_events)
        self._update_hold_time(events, now, previous_phase, phase_code, metrics)

        if (
            self.viewpoint == Viewpoint.FRONT
            and not self._front_guidance_sent
        ):
            events.append(
                SessionStatusChanged(
                    message=(
                        "Для оценки положения рук и линии тела "
                        "расположите камеру сбоку или по диагонали."
                    ),
                    state="guidance",
                    countdown=0,
                )
            )
            self._front_guidance_sent = True

        self._last_frame_time = now
        return events

    def _update_viewpoint(self, landmarks, frame_shape, events):
        if (
            self.viewpoint != Viewpoint.UNKNOWN
            and self.last_phase == PlankPhaseAlgorithm.HOLD
        ):
            return

        result = self.viewpoint_detector.update(landmarks, frame_shape)
        if result.viewpoint == self.viewpoint != Viewpoint.UNKNOWN:
            return

        if result.viewpoint == Viewpoint.UNKNOWN:
            if self.viewpoint != Viewpoint.UNKNOWN:
                return
            self._emit_status(
                events,
                "Определяю ракурс. Покажите плечи, таз и ноги полностью.",
                "waiting",
                0,
            )
            return

        self.viewpoint = result.viewpoint
        self.viewpoint_count += 1
        self._front_guidance_sent = False
        events.append(
            ViewpointChanged(
                viewpoint=self.viewpoint,
                count=self.viewpoint_count,
            )
        )
        self._emit_status(
            events,
            f"Ракурс определён: {self.viewpoint.value}. "
            "Примите положение планки на предплечьях.",
            "waiting",
            0,
        )

    def _append_phase_event(self, events, phase_code):
        if phase_code == self.last_phase:
            return

        self.last_phase = phase_code
        phase = self.PHASES.get(phase_code)
        if phase is not None:
            events.append(PhaseChanged(phase=phase))

    def _update_technique(self, phase_code, measurements):
        technique_events = self.technique_analyzer.update(
            phase_code=phase_code,
            viewpoint=self.viewpoint,
            measurements=measurements,
        )
        self._update_active_errors(technique_events)
        return technique_events

    def _update_active_errors(self, events):
        for event in events:
            if isinstance(event, TechniqueErrorDetected):
                self.active_errors.add(event.code)
            elif isinstance(event, TechniqueErrorCleared):
                self.active_errors.discard(event.code)

    def _update_hold_time(
        self,
        events,
        now,
        previous_phase,
        phase_code,
        metrics,
    ):
        if (
            previous_phase == PlankPhaseAlgorithm.HOLD
            and phase_code == PlankPhaseAlgorithm.HOLD
            and metrics is not None
            and self._last_frame_time is not None
        ):
            delta = min(max(now - self._last_frame_time, 0.0), 0.25)
            self._total_hold_sec += delta
            if not self.active_errors:
                self._correct_hold_sec += delta

        if phase_code != PlankPhaseAlgorithm.HOLD:
            return

        if (
            self._last_time_status is None
            or now - self._last_time_status >= self.TIME_STATUS_INTERVAL_SEC
        ):
            events.append(
                SessionStatusChanged(
                    message=(
                        f"{self._format_time(self._total_hold_sec)}|"
                        f"{self._format_time(self._correct_hold_sec)}"
                    ),
                    state="hold_time",
                    countdown=0,
                )
            )
            self._last_time_status = now

    @staticmethod
    def _format_time(seconds):
        total_seconds = max(0, int(seconds))
        minutes, remaining = divmod(total_seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours:02d}:{minutes:02d}:{remaining:02d}"
        return f"{minutes:02d}:{remaining:02d}"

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

    def _reset_viewpoint_tracking(self):
        self.viewpoint_detector.reset()
        self.viewpoint = Viewpoint.UNKNOWN
        self.viewpoint_count = 0
        self.selected_side = None
        self._front_guidance_sent = False
        self._last_valid_pose_time = None

    def reset(self):
        cleared_events = self.technique_analyzer.reset()
        self.phase_algorithm.reset()
        self.viewpoint_detector.reset()
        self.world_landmarks = None
        self.viewpoint = Viewpoint.UNKNOWN
        self.viewpoint_count = 0
        self.selected_side = None
        self.last_phase = None
        self.last_status = None
        self.active_errors.clear()
        self._last_valid_pose_time = None
        self._last_frame_time = None
        self._last_time_status = None
        self._total_hold_sec = 0.0
        self._correct_hold_sec = 0.0
        self._front_guidance_sent = False
        return cleared_events
