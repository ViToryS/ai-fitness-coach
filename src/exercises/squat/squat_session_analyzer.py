import math
import time

from src.exercises.base.analysis_event import (
    PhaseChanged,
    SessionStatusChanged,
    ViewpointChanged,
)
from src.exercises.base.frame_analyzer import FrameAnalyzer
from src.exercises.squat.phase.joint_angle_calculator import (
    JointAngleCalculator,
)
from src.exercises.squat.phase.knee_angle_calculator import (
    KneeAngleCalculator,
)
from src.exercises.squat.squat_depth_analyzer import (
    SquatDepthAnalyzer,
)
from src.exercises.squat.squat_phase_detector import SquatPhaseDetector
from src.exercises.squat.squat_repetition_counter import (
    SquatRepetitionCounter,
)
from src.exercises.squat.squat_viewpoint_detector import (
    SquatViewpointDetector,
)
from src.infra.profile_repository import ProfileRepository
from src.models.viewpoint import Viewpoint


class SquatSessionAnalyzer(FrameAnalyzer):

    def __init__(self, clock=None):
        self._clock = clock or time.monotonic

        repository = ProfileRepository()
        profile = repository.load_exercise_profile("squat")
        catalog = repository.load_metric_catalog()

        ready_phase = next(
            phase
            for phase in profile["phases"]
            if phase["code"] == "READY"
        )

        self.required_duration = next(
            condition["duration_sec"]
            for condition in ready_phase["entry_condition"]["all"]
            if condition["type"] == "stable_pose_duration"
        )

        start_rule = next(
            rule
            for rule in profile["rules"]
            if rule["id"] == "squat_start_position_knee"
        )

        self.minimum_angle = start_rule["condition"]["min"]
        self.maximum_angle = start_rule["condition"]["max"]

        visibility = profile["pose_requirements"][
            "required_landmarks_visibility_min"
        ]

        # 2D-угол: только для проверки исходного положения (165-180°)
        self.angle_calculator = KneeAngleCalculator(
            visibility_threshold=visibility
        )

        # 3D-угол по world landmarks: сигнал для фаз, счёта и глубины.
        # Раньше фазы считались по 2D, а глубина по 3D - два разных сигнала.
        # При виде спереди 2D-угол колена почти не меняется при приседании.
        phase_signal_metric = profile["pose_requirements"][
            "phase_signal_metric"
        ]
        metric_definition = next(
            metric
            for metric in catalog["metrics"]
            if metric["code"] == phase_signal_metric
        )

        self._signal_calculators = {
            viewpoint_code: JointAngleCalculator(
                metric_definition=metric_definition,
                viewpoint_policy=viewpoint_config,
                visibility_threshold=visibility,
            )
            for viewpoint_code, viewpoint_config in profile[
                "viewpoint_policy"
            ]["viewpoints"].items()
        }

        self.viewpoint_detector = SquatViewpointDetector()
        self.phase_detector = SquatPhaseDetector(clock=self._clock)
        self.depth_analyzer = SquatDepthAnalyzer(clock=self._clock)
        self.repetition_counter = SquatRepetitionCounter()

        self.world_landmarks = None
        self.viewpoint = Viewpoint.UNKNOWN
        self.viewpoint_count = 0

        self.ready_since = None
        self.is_ready = False
        self.last_phase = None
        self.last_status = None

        self.last_signal_angle = None

    def set_world_landmarks(self, landmarks) -> None:
        if landmarks is None:
            self.world_landmarks = None
        else:
            self.world_landmarks = landmarks.copy()

    def update(self, landmarks, frame_shape) -> list:
        events = []

        if landmarks is None:
            if self.is_ready:
                self._process_active_frame(
                    None,
                    events,
                )
            else:
                self.viewpoint_detector.reset()
                self.viewpoint = Viewpoint.UNKNOWN
                self.ready_since = None

            return events

        # После принятия исходного положения ракурс фиксируется.
        # Во время выполнения упражнения повторно его не определяем,
        # чтобы изменение геометрии тела не сбрасывало тренировку.
        if self.is_ready:
            self._process_active_frame(
                landmarks,
                events,
            )

            return events

        viewpoint_result = self.viewpoint_detector.update(
            landmarks,
            frame_shape,
        )

        detected_viewpoint = viewpoint_result.viewpoint

        if detected_viewpoint != Viewpoint.UNKNOWN:
            if detected_viewpoint != self.viewpoint:
                self.viewpoint = detected_viewpoint
                self.viewpoint_count += 1

                self._reset_readiness()
                self.phase_detector.reset()
                self.repetition_counter.reset_current()

                events.extend(self.depth_analyzer.reset())
                self.last_phase = None

                events.append(
                    ViewpointChanged(
                        viewpoint=detected_viewpoint,
                        count=self.viewpoint_count,
                    )
                )

        elif self.viewpoint == Viewpoint.UNKNOWN:
            self._emit_status(
                events,
                "Определяю ракурс камеры...",
                "waiting",
                0,
            )

            return events

        angle = self.angle_calculator.calculate(landmarks)

        if angle is None:
            self.ready_since = None

            self._emit_status(
                events,
                f"Примите исходное положение. "
                f"Ракурс: {self.viewpoint.value}. "
                f"Покажите ноги полностью.",
                "waiting",
                0,
            )

            return events

        if not self.minimum_angle <= angle <= self.maximum_angle:
            self.ready_since = None

            self._emit_status(
                events,
                f"Примите исходное положение. "
                f"Ракурс: {self.viewpoint.value}.",
                "waiting",
                0,
            )

            return events

        now = self._clock()

        if self.ready_since is None:
            self.ready_since = now

        elapsed = now - self.ready_since
        remaining = max(
            0,
            math.ceil(self.required_duration - elapsed),
        )

        if elapsed < self.required_duration:
            self._emit_status(
                events,
                f"Примите исходное положение. "
                f"Ракурс: {self.viewpoint.value}. "
                f"Подтверждение через {remaining} сек.",
                "waiting",
                remaining,
            )

            return events

        self.is_ready = True

        self._emit_status(
            events,
            f"Исходное положение принято. "
            f"Ракурс: {self.viewpoint.value}.",
            "ready",
            0,
        )

        self._process_active_frame(
            landmarks,
            events,
        )

        return events

    def _knee_signal(self):
        """Угол колена (3D) для фаз/счёта/глубины или None."""
        if self.world_landmarks is None:
            return None

        calculator = self._signal_calculators.get(
            self.viewpoint.name.lower()
        )

        if calculator is None:
            return None

        return calculator.calculate(self.world_landmarks)

    def _process_active_frame(
        self,
        landmarks,
        events,
    ):
        angle = (
            self._knee_signal()
            if landmarks is not None
            else None
        )
        self.last_signal_angle = angle

        phase = self.phase_detector.update_angle(angle)
        algorithm = self.phase_detector.algorithm

        phase_code = (
            phase.code.upper()
            if phase is not None
            else None
        )

        rep_info = None

        if algorithm.rep_finished:
            rep_info = {
                "min_angle": algorithm.rep_min_raw,
                "amplitude": algorithm.rep_amplitude,
                "duration_sec": algorithm.rep_duration,
                "viewpoint": self.viewpoint.name,
            }

        new_count = self.repetition_counter.update(
            phase_code=phase_code,
            angle=angle,
            timestamp=self._clock(),
            rep_completed=algorithm.rep_finished,
            rep_info=rep_info,
        )

        if new_count is not None:
            events.append(
                SessionStatusChanged(
                    message=f"Повторения: {new_count}",
                    state="repetition",
                    countdown=new_count,
                )
            )

        if phase is None:
            return

        if phase != self.last_phase:
            self.last_phase = phase

            events.append(
                PhaseChanged(phase=phase)
            )

        events.extend(
            self.depth_analyzer.update(
                phase_code=phase_code,
                viewpoint=self.viewpoint,
                rep_min_angle=algorithm.rep_min_raw,
            )
        )

    def _reset_readiness(self):
        self.ready_since = None
        self.is_ready = False
        self.last_status = None

    def _emit_status(
        self,
        events,
        message: str,
        state: str,
        countdown: int,
    ):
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

        self.repetition_counter.reset()

        self.viewpoint = Viewpoint.UNKNOWN
        self.viewpoint_count = 0

        self._reset_readiness()
        self.last_phase = None

        self.depth_analyzer.reset()
        self.world_landmarks = None
        self.last_signal_angle = None