
import platform
import threading
import time
import traceback
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal

from src.core.pose_estimator import PoseEstimator
from src.core.shooting_conditions import ShootingConditionsChecker
from src.core.skeleton_highlight import SkeletonHighlighter
from src.core.skeleton_visualizer import draw_skeleton
from src.exercises.base.analysis_event import (
    PhaseChanged,
    SessionStatusChanged,
    ViewpointChanged,
    TechniqueErrorDetected,
    TechniqueErrorCleared,
)
from src.exercises.base.exercise import Exercise
from src.exercises.squat.squat_exercise import SquatExercise
from src.infra.app_logging import get_logger
from src.infra.profile_repository import ProfileRepository

logger = get_logger("video")

VIDEO_CHECK_LIMIT_MS = 5000


class PoseWorker(QThread):
    frame_ready = Signal(np.ndarray)
    error_occurred = Signal(str)
    phase_ready = Signal(str)
    viewpoint_ready = Signal(str, int)
    session_status_ready = Signal(str, str, int)
    technique_error_ready = Signal(str, str, float, str, str)
    technique_error_cleared = Signal(str)
    quality_ready = Signal(list)
    conditions_ready = Signal(list, bool)

    def __init__(
        self,
        exercise: Exercise,
        confirmation_sec: float = 0.3,
        block_until_ready: bool = False,
        skip_event: Optional[threading.Event] = None,
    ):
        super().__init__()

        self.block_until_ready = block_until_ready
        self.skip_event = skip_event or threading.Event()

        self.exercise = exercise
        self.confirmation_sec = confirmation_sec
        self._condition = threading.Condition()
        self._latest_frame = None
        self._latest_timestamp_ms = None
        self._running = True
        self.error_message = None

    def submit_frame(
        self,
        frame: np.ndarray,
        timestamp_ms: int,
    ):
        with self._condition:
            self._latest_frame = frame.copy()
            self._latest_timestamp_ms = timestamp_ms
            self._condition.notify()

    def stop(self):
        with self._condition:
            self._running = False
            self._latest_frame = None
            self._condition.notify_all()

        if self.isRunning():
            self.wait()

    def run(self):
        pose = None

        try:
            pose = PoseEstimator(
                smoothing_alpha=0.8,
                visibility_threshold=self.exercise.landmark_hold_threshold,
            )
            analyzer = self.exercise.create_analyzer()
            analyzer.set_confirmation_sec(self.confirmation_sec)
            highlighter = SkeletonHighlighter(
                ProfileRepository().load_exercise_profile(
                    self.exercise.id
                )["technique_checks"]
            )

            last_phase = None
            checker = ShootingConditionsChecker(self.exercise.id)
            first_timestamp = None

            while True:
                with self._condition:
                    while (
                        self._running
                        and self._latest_frame is None
                    ):
                        self._condition.wait()

                    if not self._running:
                        break

                    frame = self._latest_frame
                    timestamp_ms = self._latest_timestamp_ms

                    self._latest_frame = None
                    self._latest_timestamp_ms = None

                landmarks = pose.process_frame(
                    frame,
                    timestamp_ms,
                )

                if first_timestamp is None:
                    first_timestamp = timestamp_ms

                if checker is not None:
                    checker, blocked = self._check_conditions(
                        checker,
                        frame,
                        landmarks,
                        timestamp_ms - first_timestamp,
                    )

                    if blocked:
                        if landmarks is not None:
                            frame = draw_skeleton(
                                frame,
                                landmarks,
                                visibility_threshold=0.6,
                            )

                        self.frame_ready.emit(frame)
                        continue

                analyzer.set_world_landmarks(
                    pose.get_world_landmarks()
                )

                events = analyzer.update(
                    landmarks,
                    frame.shape,
                )

                if landmarks is None:
                    phase_name = "Поза не обнаружена"

                    if phase_name != last_phase:
                        self.phase_ready.emit(phase_name)
                        last_phase = phase_name

                if landmarks is not None:
                    self.quality_ready.emit(analyzer.violating_codes())

                events = sorted(
                    events,
                    key=lambda item: (
                        isinstance(item, SessionStatusChanged)
                        and item.state == "repetition"
                    ),
                )

                for event in events:
                    if isinstance(event, PhaseChanged):
                        phase_name = event.phase.name

                        if phase_name != last_phase:
                            self.phase_ready.emit(phase_name)
                            last_phase = phase_name

                    elif isinstance(event, ViewpointChanged):
                        self.viewpoint_ready.emit(
                            event.viewpoint.value,
                            event.count,
                        )

                    elif isinstance(event, SessionStatusChanged):
                        self.session_status_ready.emit(
                            event.message,
                            event.state,
                            event.countdown,
                        )

                    elif isinstance(event, TechniqueErrorDetected):
                        highlighter.detected(
                            event.code,
                            analyzer.highlight_aliases(),
                        )
                        self.technique_error_ready.emit(
                            event.code,
                            event.message,
                            event.value,
                            event.unit,
                            event.viewpoint,
                        )

                    elif isinstance(event, TechniqueErrorCleared):
                        highlighter.cleared(event.code)
                        self.technique_error_cleared.emit(
                            event.code,
                        )

                if landmarks is not None:
                    frame = draw_skeleton(
                        frame,
                        landmarks,
                        visibility_threshold=0.6,
                        error_segments=highlighter.segments(),
                    )

                self.frame_ready.emit(frame)

        except Exception as exc:
            logger.exception("Ошибка обработки позы")
            self.error_message = (
                f"Ошибка обработки позы: {exc}\n"
                f"{traceback.format_exc()}"
            )

            self.error_occurred.emit(self.error_message)

        finally:
            if pose is not None:
                pose.close()

            with self._condition:
                self._running = False
                self._latest_frame = None
                self._condition.notify_all()

    def _check_conditions(self, checker, frame, landmarks, elapsed_ms):
        if self.skip_event.is_set():
            self.conditions_ready.emit([], True)
            return None, False

        result = checker.update(frame, landmarks)

        if result is not None:
            passed, issues = result
            self.conditions_ready.emit(issues, passed)

            if passed:
                return None, False

        if not self.block_until_ready and elapsed_ms > VIDEO_CHECK_LIMIT_MS:
            self.conditions_ready.emit([], True)
            return None, False

        return checker, self.block_until_ready


class VideoManager(QThread):
    frame_ready = Signal(np.ndarray)
    error_occurred = Signal(str)
    phase_ready = Signal(str)
    viewpoint_ready = Signal(str, int)
    session_status_ready = Signal(str, str, int)
    technique_error_ready = Signal(str, str, float, str, str)
    technique_error_cleared = Signal(str)
    quality_ready = Signal(list)
    conditions_ready = Signal(list, bool)

    CAMERA_STARTUP_DELAY = 1.0
    CAMERA_STARTUP_ATTEMPTS = 10
    CAMERA_ERROR_LIMIT = 30

    def __init__(
        self,
        video_path: Optional[str | Path] = None,
        source_mode: str = "video",
        camera_index: int = 0,
        exercise: Optional[Exercise] = None,
        confirmation_sec: float = 0.3,
    ):
        super().__init__()

        if source_mode not in ("video", "camera"):
            raise ValueError(
                "Источник должен быть 'video' или 'camera'."
            )

        self.source_mode = source_mode
        self.video_path = (
            Path(video_path)
            if video_path is not None
            else None
        )
        self.camera_index = camera_index
        self.exercise = exercise or SquatExercise()
        self.confirmation_sec = confirmation_sec
        self._skip_check = threading.Event()

        self.cap: Optional[cv2.VideoCapture] = None
        self.pose_worker: Optional[PoseWorker] = None

        self._running = False
        self._play_event = threading.Event()
        self._play_event.set()

    def _open_capture(self) -> cv2.VideoCapture:
        if self.source_mode == "camera":
            backend = (
                cv2.CAP_DSHOW
                if platform.system() == "Windows"
                else cv2.CAP_ANY
            )

            capture = cv2.VideoCapture(
                self.camera_index,
                backend,
            )
            capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            capture.set(
                cv2.CAP_PROP_FOURCC,
                cv2.VideoWriter_fourcc(*"MJPG"),
            )
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

            if not capture.isOpened():
                capture.release()
                raise RuntimeError(
                    f"Не удалось открыть камеру {self.camera_index}."
                )

            time.sleep(self.CAMERA_STARTUP_DELAY)

            for _ in range(self.CAMERA_STARTUP_ATTEMPTS):
                ret, frame = capture.read()

                if (
                    ret
                    and frame is not None
                    and float(np.mean(frame)) > 5.0
                ):
                    logger.info(
                        "Камера %s открыта, кадр %sx%s",
                        self.camera_index,
                        frame.shape[1],
                        frame.shape[0],
                    )
                    return capture

                time.sleep(0.1)

            capture.release()
            raise RuntimeError(
                "Камера открылась, но не передаёт изображение. "
                "Возможно, она занята другим приложением."
            )

        if self.video_path is None:
            raise RuntimeError("Не выбран видеофайл.")

        capture = cv2.VideoCapture(str(self.video_path))

        if not capture.isOpened():
            capture.release()
            raise RuntimeError(
                f"Не удалось открыть видео: {self.video_path}"
            )

        return capture

    def run(self):
        self._running = True

        try:
            self.cap = self._open_capture()

            fps = 30.0
            if self.source_mode == "video":
                fps = self.cap.get(cv2.CAP_PROP_FPS)

                if not np.isfinite(fps) or fps <= 0:
                    fps = 30.0

            frame_delay = 1.0 / fps
            next_frame_time = time.monotonic()
            frame_index = 0
            consecutive_camera_errors = 0

            self.pose_worker = PoseWorker(
                self.exercise,
                self.confirmation_sec,
                block_until_ready=self.source_mode == "camera",
                skip_event=self._skip_check,
            )

            self.pose_worker.frame_ready.connect(
                self.frame_ready
            )
            self.pose_worker.phase_ready.connect(
                self.forward_phase
            )
            self.pose_worker.viewpoint_ready.connect(
                self.forward_viewpoint
            )
            self.pose_worker.error_occurred.connect(
                self.error_occurred.emit
            )
            self.pose_worker.session_status_ready.connect(
                self.forward_session_status
            )
            self.pose_worker.technique_error_ready.connect(
                self.technique_error_ready
            )
            self.pose_worker.technique_error_cleared.connect(
                self.technique_error_cleared
            )

            self.pose_worker.quality_ready.connect(
                self.quality_ready
            )

            self.pose_worker.conditions_ready.connect(
                self.conditions_ready
            )

            self.pose_worker.start()

            while self._running:
                if not self._play_event.is_set():
                    while (
                        self._running
                        and not self._play_event.wait(0.1)
                    ):
                        pass

                    next_frame_time = time.monotonic()

                if not self._running:
                    break

                if (
                    self.pose_worker is not None
                    and not self.pose_worker.isRunning()
                ):
                    error = self.pose_worker.error_message

                    if error:
                        raise RuntimeError(error)

                    raise RuntimeError(
                        "Обработчик позы завершился без сообщения "
                        "об исключении. Проверьте логи."
                    )

                ret, frame = self.cap.read()

                if self.source_mode == "video":
                    if not ret or frame is None:
                        break

                    timestamp_ms = max(
                        1,
                        int(round(frame_index * 1000.0 / fps)),
                    )
                    frame_index += 1
                else:
                    if not ret or frame is None:
                        consecutive_camera_errors += 1

                        if (
                            consecutive_camera_errors
                            > self.CAMERA_ERROR_LIMIT
                        ):
                            raise RuntimeError(
                                "Потерян видеопоток с камеры. "
                                "Проверьте подключение устройства."
                            )

                        time.sleep(0.01)
                        continue

                    consecutive_camera_errors = 0
                    timestamp_ms = (
                        time.monotonic_ns() // 1_000_000
                    )

                self.pose_worker.submit_frame(
                    frame,
                    timestamp_ms,
                )

                if self.source_mode == "video":
                    next_frame_time += frame_delay

                    while (
                        self._running
                        and self._play_event.is_set()
                    ):
                        remaining = (
                            next_frame_time - time.monotonic()
                        )

                        if remaining <= 0:
                            break

                        time.sleep(min(remaining, 0.005))
                else:
                    time.sleep(0.001)

        except Exception as exc:
            if self.source_mode == "camera":
                logger.error("Ошибка видеопотока: %s", exc)
            else:
                logger.error("Ошибка видеопотока из файла")

            self.error_occurred.emit(str(exc))

        finally:
            self._cleanup()

    def skip_check(self):
        self._skip_check.set()

    def pause(self):
        self._play_event.clear()

    def resume(self):
        self._play_event.set()

    def stop(self):
        self._running = False
        self._play_event.set()

        if self.isRunning():
            self.wait()

    def _cleanup(self):
        self._running = False

        if self.pose_worker is not None:
            self.pose_worker.stop()
            self.pose_worker = None

        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def forward_phase(self, phase: str):
        self.phase_ready.emit(phase)

    def forward_session_status(
        self,
        message: str,
        state: str,
        countdown: int,
    ):
        self.session_status_ready.emit(
            message,
            state,
            countdown,
        )

    def forward_viewpoint(
        self,
        viewpoint: str,
        count: int,
    ):
        self.viewpoint_ready.emit(viewpoint, count)
