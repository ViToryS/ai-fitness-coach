import math
import time

from src.exercises.base.analysis_event import (
    PhaseChanged,
    SessionStatusChanged,
    ViewpointChanged,
)
from src.exercises.base.frame_analyzer import FrameAnalyzer
from src.exercises.squat.phase.heel_lift_calculator import (
    HeelLiftCalculator,
)
from src.exercises.squat.phase.joint_angle_calculator import (
    JointAngleCalculator,
)
from src.exercises.squat.phase.knee_angle_calculator import (
    KneeAngleCalculator,
)
from src.exercises.squat.phase.knee_medial_displacement_calculator import (
    KneeMedialDisplacementCalculator,
)
from src.exercises.squat.phase.torso_inclination_calculator import (
    TorsoInclinationCalculator,
)
from src.exercises.base.technique.technique_analyzer import (
    TechniqueAnalyzer,
)
from src.exercises.squat.squat_phase_detector import SquatPhaseDetector
from src.exercises.squat.squat_repetition_counter import (
    SquatRepetitionCounter,
)
from src.exercises.squat.squat_viewpoint_detector import (
    SquatViewpointDetector,
)
from src.exercises.squat.squat_profile import SquatProfile
from src.infra.profile_repository import ProfileRepository
from src.models.viewpoint import Viewpoint


class SquatSessionAnalyzer(FrameAnalyzer):

    VIEWPOINT_RECHECK_AFTER_SEC = 3.0

    def __init__(self, clock=None):
        self._clock = clock or time.monotonic

        repository = ProfileRepository()

        self.profile = SquatProfile(
            repository.load_exercise_profile("squat")
        )

        catalog = repository.load_metric_catalog()

        readiness = self.profile.readiness

        self.required_duration = (
            readiness["stable_pose_duration_sec"]
        )

        initial_range = readiness[
            "initial_knee_angle_2d_deg"
        ]

        self.minimum_angle = initial_range["min"]
        self.maximum_angle = initial_range["max"]

        self.angle_calculator = KneeAngleCalculator(
            visibility_threshold=readiness[
                "knee_angle_visibility_min"
            ]
        )

        pose_requirements = self.profile.pose_requirements

        phase_signal_metric = pose_requirements[
            "phase_signal_metric"
        ]

        metric_definition = next(
            metric
            for metric in catalog["metrics"]
            if metric["code"] == phase_signal_metric
        )

        visibility = pose_requirements[
            "required_landmarks_visibility_min"
        ]

        torso_metric_definition = next(
            (
                metric
                for metric in catalog["metrics"]
                if metric["code"]
                == "torso_inclination_sagittal_3d"
            ),
            None,
        )

        if torso_metric_definition is None:
            raise ValueError(
                "В каталоге метрик отсутствует "
                "torso_inclination_sagittal_3d."
            )

        heel_lift_metric_definition = next(
            (
                metric
                for metric in catalog["metrics"]
                if metric["code"]
                == "heel_lift_relative_to_ready_2d"
            ),
            None,
        )

        if heel_lift_metric_definition is None:
            raise ValueError(
                "В каталоге метрик отсутствует "
                "heel_lift_relative_to_ready_2d."
            )

        self.torso_inclination_calculator = (
            TorsoInclinationCalculator(
                metric_definition=torso_metric_definition,
                visibility_threshold=visibility,
            )
        )

        self.knee_medial_displacement_calculator = (
            KneeMedialDisplacementCalculator(
                visibility_threshold=max(
                    float(visibility),
                    0.6,
                ),
            )
        )

        self.heel_lift_calculator = HeelLiftCalculator(
            visibility_threshold=max(
                float(visibility),
                float(
                    heel_lift_metric_definition[
                        "reliability"
                    ][
                        "required_landmark_visibility_min"
                    ]
                ),
            ),
            min_baseline_samples=heel_lift_metric_definition[
                "calibration"
            ]["min_baseline_samples"],
            max_baseline_samples=heel_lift_metric_definition[
                "calibration"
            ]["max_baseline_samples"],
        )

        self._signal_calculators = {
            viewpoint_code: JointAngleCalculator(
                metric_definition=metric_definition,
                viewpoint_policy=viewpoint_config,
                visibility_threshold=visibility,
            )
            for viewpoint_code, viewpoint_config in self.profile
            .viewpoint_policy["viewpoints"].items()
        }

        self.viewpoint_detector = SquatViewpointDetector()

        self.phase_detector = SquatPhaseDetector(
            clock=self._clock,
            config=self.profile.phase_detection,
        )

        self.technique_analyzer = TechniqueAnalyzer(
            rules=self.profile.technique_checks,
            clock=self._clock,
        )

        self.repetition_counter = SquatRepetitionCounter(
            pose_loss_grace_sec=self.profile.tracking[
                "pose_loss_grace_sec"
            ]
        )

        self.world_landmarks = None
        self.viewpoint = Viewpoint.UNKNOWN
        self.viewpoint_count = 0

        self.ready_since = None
        self.is_ready = False
        self.last_phase = None
        self.last_status = None

        self.last_signal_angle = None

        # Время непрерывного нахождения в фазе READY.
        self._ready_phase_since = None

    def set_world_landmarks(self, landmarks) -> None:
        if landmarks is None:
            self.world_landmarks = None
        else:
            self.world_landmarks = landmarks.copy()

    def update(self, landmarks, frame_shape) -> list:
        events = []

        if landmarks is None:
            if self.is_ready:
                # Потеря позы прерывает непрерывное нахождение в READY.
                self._ready_phase_since = None
                self.viewpoint_detector.reset()

                self._process_active_frame(
                    None,
                    events,
                    frame_shape,
                )
            else:
                self.viewpoint_detector.reset()
                self.viewpoint = Viewpoint.UNKNOWN
                self.ready_since = None
                self._ready_phase_since = None
                self.knee_medial_displacement_calculator.reset()
                self.heel_lift_calculator.reset()

            return events

        if self.is_ready:
            phase_code = self._process_active_frame(
                landmarks,
                events,
                frame_shape,
            )

            self._check_viewpoint_during_ready(
                landmarks,
                frame_shape,
                phase_code,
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

                events.extend(self.technique_analyzer.reset())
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
            self.knee_medial_displacement_calculator.reset()
            self.heel_lift_calculator.reset()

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
            self.knee_medial_displacement_calculator.reset()
            self.heel_lift_calculator.reset()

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
            self.knee_medial_displacement_calculator.reset()
            self.heel_lift_calculator.reset()

        # Сбор индивидуальной исходной геометрии выполняется только
        # во время устойчивого принятия исходной стойки.
        self.knee_medial_displacement_calculator.collect_baseline(
            self.world_landmarks
        )

        # Подъём пятки калибруется только в боковом ракурсе.
        if self.viewpoint == Viewpoint.SIDE:
            self.heel_lift_calculator.collect_baseline(
                landmarks,
                frame_shape,
            )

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

        self.knee_medial_displacement_calculator.finalize_baseline()

        if self.viewpoint == Viewpoint.SIDE:
            self.heel_lift_calculator.finalize_baseline()

        self.is_ready = True

        self._emit_status(
            events,
            f"Исходное положение принято. "
            f"Ракурс: {self.viewpoint.value}.",
            "ready",
            0,
        )

        phase_code = self._process_active_frame(
            landmarks,
            events,
            frame_shape,
        )

        self._check_viewpoint_during_ready(
            landmarks,
            frame_shape,
            phase_code,
            events,
        )

        return events

    def _check_viewpoint_during_ready(
        self,
        landmarks,
        frame_shape,
        phase_code,
        events,
    ):
        """
        Перепроверяет ракурс, только если фаза READY
        непрерывно сохраняется дольше заданного времени.
        """

        if phase_code != "READY":
            self._ready_phase_since = None
            self.viewpoint_detector.reset()
            return

        now = self._clock()

        if self._ready_phase_since is None:
            self._ready_phase_since = now

            # Не используем голоса детектора, накопленные до READY.
            self.viewpoint_detector.reset()
            return

        elapsed = now - self._ready_phase_since

        if elapsed < self.VIEWPOINT_RECHECK_AFTER_SEC:
            return

        viewpoint_result = self.viewpoint_detector.update(
            landmarks,
            frame_shape,
        )

        detected_viewpoint = viewpoint_result.viewpoint

        if detected_viewpoint == Viewpoint.UNKNOWN:
            return

        if detected_viewpoint == self.viewpoint:
            # Ракурс прежний. Продолжаем тренировку без сброса.
            return

        # Подтверждена смена ракурса.
        self.viewpoint = detected_viewpoint
        self.viewpoint_count += 1

        self._reset_readiness()
        self.phase_detector.reset()
        self.repetition_counter.reset_current()

        events.extend(self.technique_analyzer.reset())

        self.last_phase = None
        self.viewpoint_detector.reset()

        events.append(
            ViewpointChanged(
                viewpoint=detected_viewpoint,
                count=self.viewpoint_count,
            )
        )

        self._emit_status(
            events,
            f"Обнаружена смена ракурса: {self.viewpoint.value}. "
            f"Примите исходное положение.",
            "waiting",
            0,
        )

    def _knee_signal(self):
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
        frame_shape=None,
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

        measurements = {
            "rep_min_angle": algorithm.rep_min_raw,
        }

        knee_shift_percent = (
            self.knee_medial_displacement_calculator.calculate(
                self.world_landmarks
            )
            if landmarks is not None
            else None
        )

        if knee_shift_percent is not None:
            measurements["knee_medial_shift_percent"] = (
                knee_shift_percent
            )

        # Наклон корпуса проверяется только в боковом
        # и диагональном ракурсах.
        torso_inclination = None

        if (
            landmarks is not None
            and self.viewpoint in (
                Viewpoint.SIDE,
                Viewpoint.DIAGONAL,
            )
        ):
            torso_inclination = (
                self.torso_inclination_calculator.calculate(
                    self.world_landmarks
                )
            )

        if torso_inclination is not None:
            measurements["torso_inclination_deg"] = (
                torso_inclination
            )

        # Подъём пятки оценивается только по боковой проекции.
        heel_lift_percent = None

        if (
            landmarks is not None
            and self.viewpoint == Viewpoint.SIDE
        ):
            heel_lift_percent = (
                self.heel_lift_calculator.calculate(
                    landmarks,
                    frame_shape,
                )
            )

        if heel_lift_percent is not None:
            measurements["heel_lift_percent"] = (
                heel_lift_percent
            )

        if phase is not None and phase != self.last_phase:
            self.last_phase = phase
            events.append(PhaseChanged(phase=phase))

        # Анализатор вызывается и при phase_code=None: непрерывные проверки
        # должны сбросить активное предупреждение при потере фазы/позы.
        events.extend(
            self.technique_analyzer.update(
                phase_code=phase_code,
                viewpoint=self.viewpoint,
                measurements=measurements,
            )
        )

        return phase_code

    def _reset_readiness(self):
        self.ready_since = None
        self._ready_phase_since = None
        self.is_ready = False
        self.last_status = None
        self.knee_medial_displacement_calculator.reset()
        self.heel_lift_calculator.reset()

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

        self.technique_analyzer.reset()
        self.world_landmarks = None
        self.last_signal_angle = None