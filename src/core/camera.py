import time
import platform
import logging
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal

from src.core.pose_estimator import PoseEstimator
from src.core.skeleton_visualizer import draw_skeleton

from src.exercises.squat.squat_phase_detector import SquatPhaseDetector
from src.exercises.squat.squat_viewpoint_detector import SquatViewpointDetector
from src.models.viewpoint import Viewpoint

from src.feedback.feedback_manager import FeedbackManager
from src.feedback.voice_announcer import VoiceAnnouncer
from src.infra.profile_validator import load_profile, default_profile

log = logging.getLogger(__name__)


class CameraManager(QThread):
    frame_ready = Signal(np.ndarray)
    landmarks_ready = Signal(np.ndarray)
    error_occurred = Signal(str)

    phase_ready = Signal(str)
    viewpoint_ready = Signal(str, int)
    repetition_ready = Signal(int, int, int, int)

    def __init__(
        self,
        camera_index: int = 0,
        enable_pose: bool = True,
        profile_path: Optional[str] = None,
    ):
        super().__init__()
        self.camera_index = camera_index
        self.enable_pose = enable_pose
        self.profile_path = profile_path

        self._is_running = False
        self.cap: Optional[cv2.VideoCapture] = None
        self.pose: Optional[PoseEstimator] = None

        self.frame_skip = 1
        self._frame_counter = 0

        self._phase_detector: Optional[SquatPhaseDetector] = None
        self._viewpoint_detector: Optional[SquatViewpointDetector] = None
        self._last_phase_code: Optional[str] = None
        self._last_viewpoint: Viewpoint = Viewpoint.UNKNOWN
        self._viewpoint_count = 0

        self._feedback: Optional[FeedbackManager] = None
        self._announcer: Optional[VoiceAnnouncer] = None

    def _init_feedback(self):
        if self.profile_path and Path(self.profile_path).exists():
            profile = load_profile(self.profile_path)
        else:
            profile = default_profile()

        audio = profile.get("audio", {})
        self._announcer = VoiceAnnouncer(
            enabled=audio.get("enabled", True),
            rate=audio.get("rate", 180),
            volume=audio.get("volume", 1.0),
        )
        self._feedback = FeedbackManager(profile, self._announcer)

    def run(self):
        self._is_running = True

        if self.enable_pose:
            try:
                self.pose = PoseEstimator()
                self._phase_detector = SquatPhaseDetector()
                self._viewpoint_detector = SquatViewpointDetector()
                self._init_feedback()
            except Exception as exc:
                self.error_occurred.emit(f"Ошибка инициализации позы: {exc}")
                self._is_running = False
                return

        backend = (
            cv2.CAP_DSHOW
            if platform.system() == "Windows"
            else cv2.CAP_ANY
        )
        self.cap = cv2.VideoCapture(self.camera_index, backend)

        if not self.cap.isOpened():
            self.error_occurred.emit(
                f"Не удалось открыть камеру {self.camera_index}."
            )
            self._cleanup()
            return

        time.sleep(1.0)
        start_success = False
        for _ in range(10):
            ret, frame = self.cap.read()
            if ret and frame is not None and np.mean(frame) > 5.0:
                start_success = True
                break
            time.sleep(0.1)

        if not start_success:
            self.error_occurred.emit("Камера занята другим приложением.")
            self._cleanup()
            return

        consecutive_errors = 0
        last_landmarks: Optional[np.ndarray] = None

        while self._is_running:
            try:
                ret, frame = self.cap.read()

                if not ret or frame is None:
                    consecutive_errors += 1
                    if consecutive_errors > 30:
                        self.error_occurred.emit(
                            "Камера перехвачена другим приложением! "
                            "Потерян видеопоток."
                        )
                        break
                    time.sleep(0.01)
                    continue

                if np.mean(frame) < 5.0:
                    consecutive_errors += 1
                    if consecutive_errors > 30:
                        self.error_occurred.emit(
                            "Камера перехвачена другим приложением! "
                            "Потерян видеопоток."
                        )
                        break
                    time.sleep(0.01)
                    continue

                consecutive_errors = 0

                self._frame_counter += 1
                should_process = (self._frame_counter % self.frame_skip) == 0

                if self.pose is not None and should_process:
                    try:
                        landmarks = self.pose.process_frame(frame)

                        if landmarks is not None:
                            last_landmarks = landmarks
                            frame = draw_skeleton(
                                frame,
                                landmarks,
                                visibility_threshold=self.pose.visibility_threshold,
                            )
                            self.landmarks_ready.emit(landmarks)

                        phase = self._phase_detector.update(landmarks)
                        phase_code = phase.code if phase is not None else None

                        if phase_code != self._last_phase_code:
                            self._last_phase_code = phase_code
                            phase_name = (
                                phase.name if phase is not None
                                else "Поза не обнаружена"
                            )
                            self.phase_ready.emit(phase_name)

                        if landmarks is not None:
                            vp = self._viewpoint_detector.update(
                                landmarks, frame.shape
                            )
                            if (
                                vp.viewpoint != Viewpoint.UNKNOWN
                                and vp.viewpoint != self._last_viewpoint
                            ):
                                self._last_viewpoint = vp.viewpoint
                                self._viewpoint_count += 1
                                self.viewpoint_ready.emit(
                                    vp.viewpoint.value,
                                    int(vp.confidence * 100),
                                )

                            if self._feedback is not None:
                                frame, rep_state, _ = self._feedback.process(
                                    frame, landmarks, phase_code
                                )
                                if rep_state.event:
                                    self.repetition_ready.emit(
                                        rep_state.reps,
                                        rep_state.sets,
                                        rep_state.target_reps,
                                        rep_state.target_sets,
                                    )
                        else:
                            self._viewpoint_detector.reset()
                            self._last_viewpoint = Viewpoint.UNKNOWN

                    except Exception as exc:
                        print(f"[CameraManager] Ошибка pose: {exc}")

                elif self.pose is not None and last_landmarks is not None:
                    frame = draw_skeleton(
                        frame,
                        last_landmarks,
                        visibility_threshold=self.pose.visibility_threshold,
                    )

                self.frame_ready.emit(frame)
                time.sleep(0.01)

            except cv2.error as exc:
                self.error_occurred.emit(f"Критическая ошибка видеопотока: {exc}")
                break

        self._cleanup()

    def stop(self):
        self._is_running = False
        self.wait()

    def _cleanup(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None
            log.info("Ресурсы камеры %s освобождены.", self.camera_index)
        if self.pose is not None:
            self.pose.close()
            self.pose = None
        if self._phase_detector is not None:
            self._phase_detector.reset()
            self._phase_detector = None
        if self._viewpoint_detector is not None:
            self._viewpoint_detector.reset()
            self._viewpoint_detector = None