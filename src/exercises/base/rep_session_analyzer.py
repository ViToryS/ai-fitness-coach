import math
import time

from src.exercises.base.analysis_event import (
    PhaseChanged,
    SessionStatusChanged,
    ViewpointChanged,
)
from src.exercises.base.frame_analyzer import FrameAnalyzer
from src.exercises.base.technique.technique_analyzer import TechniqueAnalyzer
from src.exercises.squat.phase.squat_phase_algorithm import SquatPhaseAlgorithm
from src.exercises.squat.squat_repetition_counter import SquatRepetitionCounter
from src.infra.profile_repository import ProfileRepository
from src.models.viewpoint import Viewpoint


class RepSessionAnalyzer(FrameAnalyzer):

    PROFILE_CODE = ""
    PHASES = {}
    VIEWPOINT_RECHECK_AFTER_SEC = 3.0

    ALGORITHM_CODES = {
        SquatPhaseAlgorithm.READY: "READY",
        SquatPhaseAlgorithm.DESCENT: "DESCENT",
        SquatPhaseAlgorithm.BOTTOM: "BOTTOM",
        SquatPhaseAlgorithm.ASCENT: "ASCENT",
    }

    def __init__(self, clock=None):
        self._clock = clock or time.monotonic
        self.profile = ProfileRepository().load_exercise_profile(
            self.PROFILE_CODE
        )

        readiness = self.profile["readiness"]
        self.required_duration = float(readiness["stable_pose_duration_sec"])
        self.ready_range_max = float(readiness["angle_range_max_deg"])
        self.lost_reset_sec = float(
            self.profile["tracking"]["viewpoint_reset_after_loss_sec"]
        )

        self.algorithm = SquatPhaseAlgorithm(
            clock=self._clock,
            config=self.profile["phase_detection"],
        )
        self.technique_analyzer = TechniqueAnalyzer(
            rules=self.profile["technique_checks"],
            clock=self._clock,
        )
        self.repetition_counter = SquatRepetitionCounter(
            pose_loss_grace_sec=self.profile["tracking"]["pose_loss_grace_sec"]
        )
        self.viewpoint_detector = self.create_viewpoint_detector()

        self.world_landmarks = None
        self.viewpoint = Viewpoint.UNKNOWN
        self.viewpoint_count = 0
        self.last_phase = None
        self.last_status = None
        self.is_ready = False
        self._ready_samples = []
        self._ready_phase_since = None
        self._lost_since = None

    def create_viewpoint_detector(self):
        raise NotImplementedError

    def ready_value(self, landmarks, frame_shape):
        raise NotImplementedError

    def signal(self, landmarks, frame_shape):
        raise NotImplementedError

    def measure(self, phase_code, landmarks, frame_shape):
        raise NotImplementedError

    def rep_is_valid(self):
        return True

    def viewpoint_guidance(self):
        return None

    def on_ready(self):
        pass

    def reset_exercise_state(self):
        pass

    def set_world_landmarks(self, landmarks) -> None:
        self.world_landmarks = (
            None if landmarks is None else landmarks.copy()
        )

    def update(self, landmarks, frame_shape) -> list:
        events = []

        if landmarks is None:
            self._handle_lost(events)
            return events

        self._lost_since = None

        if not self.is_ready and not self._prepare(
            landmarks, frame_shape, events
        ):
            return events

        phase_code = self._process(landmarks, frame_shape, events)
        self._check_viewpoint(landmarks, frame_shape, phase_code, events)
        return events

    def _handle_lost(self, events):
        now = self._clock()

        if self._lost_since is None:
            self._lost_since = now

        self.viewpoint_detector.reset()
        self._ready_phase_since = None

        if self.is_ready:
            self._process(None, None, events)
        else:
            self._ready_samples.clear()

        if (
            self.viewpoint != Viewpoint.UNKNOWN
            and now - self._lost_since >= self.lost_reset_sec
        ):
            self._restart(events)
            self.viewpoint = Viewpoint.UNKNOWN

    def _prepare(self, landmarks, frame_shape, events):
        result = self.viewpoint_detector.update(landmarks, frame_shape)

        if result.viewpoint != Viewpoint.UNKNOWN:
            if result.viewpoint != self.viewpoint:
                self._change_viewpoint(result.viewpoint, events)
        elif self.viewpoint == Viewpoint.UNKNOWN:
            self._emit_status(
                events, "Определяю ракурс камеры...", "waiting", 0
            )
            return False

        value, hint = self.ready_value(landmarks, frame_shape)

        if value is None:
            self._ready_samples.clear()
            self.reset_exercise_state()
            self._emit_status(
                events,
                f"{hint} Ракурс: {self.viewpoint.value}.",
                "waiting",
                0,
            )
            return False

        now = self._clock()
        self._ready_samples.append((now, value))
        values = [sample for _, sample in self._ready_samples]

        if max(values) - min(values) > self.ready_range_max:
            self._ready_samples = [(now, value)]

        elapsed = now - self._ready_samples[0][0]

        if elapsed < self.required_duration:
            remaining = max(0, math.ceil(self.required_duration - elapsed))
            self._emit_status(
                events,
                f"Примите исходное положение. "
                f"Ракурс: {self.viewpoint.value}. "
                f"Подтверждение через {remaining} сек.",
                "waiting",
                remaining,
            )
            return False

        self.is_ready = True
        self.on_ready()
        self._emit_status(
            events,
            f"Исходное положение принято. Ракурс: {self.viewpoint.value}.",
            "ready",
            0,
        )

        guidance = self.viewpoint_guidance()

        if guidance:
            events.append(
                SessionStatusChanged(
                    message=guidance, state="guidance", countdown=0
                )
            )

        return True

    def _process(self, landmarks, frame_shape, events):
        angle = (
            self.signal(landmarks, frame_shape)
            if landmarks is not None
            else None
        )
        algorithm_phase = self.algorithm.update(angle)
        internal_code = self.ALGORITHM_CODES.get(algorithm_phase)
        phase = self.PHASES.get(internal_code)

        completed = self.algorithm.rep_finished and self.rep_is_valid()

        measurements = (
            self.measure(internal_code, landmarks, frame_shape)
            if landmarks is not None
            else {}
        )

        rep_info = None

        if completed:
            rep_info = {
                "amplitude": self.algorithm.rep_amplitude,
                "duration_sec": self.algorithm.rep_duration,
                "viewpoint": self.viewpoint.name,
            }

        count = self.repetition_counter.update(
            phase_code=internal_code,
            angle=angle,
            timestamp=self._clock(),
            rep_completed=completed,
            rep_info=rep_info,
        )

        if count is not None:
            events.append(
                SessionStatusChanged(
                    message=f"Повторения: {count}",
                    state="repetition",
                    countdown=count,
                )
            )

        if phase is not None and phase != self.last_phase:
            self.last_phase = phase
            events.append(PhaseChanged(phase=phase))

        events.extend(
            self.technique_analyzer.update(
                phase_code=phase.code.upper() if phase else None,
                viewpoint=self.viewpoint,
                measurements=measurements,
            )
        )

        return internal_code

    def _check_viewpoint(self, landmarks, frame_shape, phase_code, events):
        if phase_code != "READY":
            self._ready_phase_since = None
            self.viewpoint_detector.reset()
            return

        now = self._clock()

        if self._ready_phase_since is None:
            self._ready_phase_since = now
            self.viewpoint_detector.reset()
            return

        if now - self._ready_phase_since < self.VIEWPOINT_RECHECK_AFTER_SEC:
            return

        result = self.viewpoint_detector.update(landmarks, frame_shape)

        if result.viewpoint in (Viewpoint.UNKNOWN, self.viewpoint):
            return

        self._change_viewpoint(result.viewpoint, events)
        self._emit_status(
            events,
            f"Обнаружена смена ракурса: {self.viewpoint.value}. "
            f"Примите исходное положение.",
            "waiting",
            0,
        )

    def _change_viewpoint(self, viewpoint, events):
        self._restart(events)
        self.viewpoint = viewpoint
        self.viewpoint_count += 1
        events.append(
            ViewpointChanged(
                viewpoint=viewpoint,
                count=self.viewpoint_count,
            )
        )

    def _restart(self, events):
        self.is_ready = False
        self._ready_samples.clear()
        self._ready_phase_since = None
        self.last_phase = None
        self.last_status = None
        self.algorithm.reset()
        self.repetition_counter.reset_current()
        self.viewpoint_detector.reset()
        self.reset_exercise_state()
        events.extend(self.technique_analyzer.reset())

    def _emit_status(self, events, message, state, countdown):
        status = (message, state, countdown)

        if status == self.last_status:
            return

        self.last_status = status
        events.append(
            SessionStatusChanged(
                message=message, state=state, countdown=countdown
            )
        )

    def reset(self):
        self._restart([])
        self.repetition_counter.reset()
        self.viewpoint = Viewpoint.UNKNOWN
        self.viewpoint_count = 0
        self.world_landmarks = None
        self._lost_since = None
