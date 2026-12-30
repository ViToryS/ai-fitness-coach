
from __future__ import annotations

import time
import urllib.request
from pathlib import Path
from typing import Optional

import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision


MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "pose_landmarker/pose_landmarker_full/float16/latest/"
    "pose_landmarker_full.task"
)
MODEL_PATH = Path("models") / "pose_landmarker_full.task"

VISIBILITY_THRESHOLD = 0.6
SMOOTHING_ALPHA = 0.5


class PoseEstimator:
    """Получает 33 точки позы и сглаживает координаты."""

    def __init__(
        self,
        model_path: str | Path = MODEL_PATH,
        visibility_threshold: float = VISIBILITY_THRESHOLD,
        smoothing_alpha: float = SMOOTHING_ALPHA,
    ):
        if not 0.0 <= visibility_threshold <= 1.0:
            raise ValueError(
                "visibility_threshold должен находиться в диапазоне 0..1."
            )

        if not 0.0 < smoothing_alpha <= 1.0:
            raise ValueError(
                "smoothing_alpha должен находиться в диапазоне (0..1]."
            )

        self.visibility_threshold = visibility_threshold
        self.smoothing_alpha = smoothing_alpha

        self._prev_landmarks: Optional[np.ndarray] = None
        self._prev_world_landmarks: Optional[np.ndarray] = None
        self._world_landmarks: Optional[np.ndarray] = None
        self._last_timestamp_ms = -1

        model_path = Path(model_path)
        self._ensure_model(model_path)

        options = vision.PoseLandmarkerOptions(
            base_options=python.BaseOptions(
                model_asset_path=str(model_path)
            ),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
            output_segmentation_masks=False,
        )

        self._landmarker = vision.PoseLandmarker.create_from_options(
            options
        )

    def process_frame(
        self,
        frame_bgr: np.ndarray,
        timestamp_ms: Optional[int] = None,
    ) -> Optional[np.ndarray]:
        if frame_bgr is None or frame_bgr.ndim != 3:
            raise ValueError("В PoseEstimator передан некорректный кадр.")

        rgb = np.ascontiguousarray(frame_bgr[:, :, ::-1])

        image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb,
        )

        if timestamp_ms is None:
            timestamp_ms = time.monotonic_ns() // 1_000_000

        timestamp_ms = max(
            int(timestamp_ms),
            self._last_timestamp_ms + 1,
        )
        self._last_timestamp_ms = timestamp_ms

        result = self._landmarker.detect_for_video(
            image,
            timestamp_ms,
        )

        self._world_landmarks = None

        if not result.pose_landmarks:
            self._prev_landmarks = None
            self._prev_world_landmarks = None
            return None

        pose = result.pose_landmarks[0]

        raw = np.asarray(
            [
                [
                    landmark.x,
                    landmark.y,
                    landmark.z,
                    getattr(
                        landmark,
                        "visibility",
                        getattr(landmark, "presence", 0.0),
                    ),
                ]
                for landmark in pose
            ],
            dtype=np.float32,
        )

        if raw.shape != (33, 4):
            self._prev_landmarks = None
            self._prev_world_landmarks = None
            return None

        valid_mask = (
            raw[:, 3] >= self.visibility_threshold
        )

        if self._prev_landmarks is not None:
            raw[~valid_mask, :3] = (
                self._prev_landmarks[~valid_mask, :3]
            )

        if self._prev_landmarks is None:
            smoothed = raw.copy()
        else:
            smoothed = (
                self.smoothing_alpha * raw
                + (1.0 - self.smoothing_alpha)
                * self._prev_landmarks
            )

        smoothed[~valid_mask, :3] = raw[~valid_mask, :3]
        smoothed[:, 3] = raw[:, 3]

        self._prev_landmarks = smoothed

        if result.pose_world_landmarks:
            world_pose = result.pose_world_landmarks[0]

            world_raw = np.asarray(
                [
                    [
                        landmark.x,
                        landmark.y,
                        landmark.z,
                        getattr(
                            landmark,
                            "visibility",
                            getattr(landmark, "presence", 0.0),
                        ),
                    ]
                    for landmark in world_pose
                ],
                dtype=np.float32,
            )

            if world_raw.shape == (33, 4):
                world_valid_mask = (
                    world_raw[:, 3] >= self.visibility_threshold
                )

                if self._prev_world_landmarks is not None:
                    world_raw[~world_valid_mask, :3] = (
                        self._prev_world_landmarks[
                            ~world_valid_mask, :3
                        ]
                    )

                if self._prev_world_landmarks is None:
                    world_smoothed = world_raw.copy()
                else:
                    world_smoothed = (
                        self.smoothing_alpha * world_raw
                        + (1.0 - self.smoothing_alpha)
                        * self._prev_world_landmarks
                    )

                world_smoothed[~world_valid_mask, :3] = (
                    world_raw[~world_valid_mask, :3]
                )
                world_smoothed[:, 3] = world_raw[:, 3]

                self._prev_world_landmarks = world_smoothed
                self._world_landmarks = world_smoothed.copy()
            else:
                self._prev_world_landmarks = None
        else:
            self._prev_world_landmarks = None

        return smoothed.copy()

    def get_landmarks(self) -> Optional[np.ndarray]:
        if self._prev_landmarks is None:
            return None

        return self._prev_landmarks.copy()

    def get_world_landmarks(self) -> Optional[np.ndarray]:
        if self._world_landmarks is None:
            return None

        return self._world_landmarks.copy()

    def close(self):
        try:
            self._landmarker.close()
        except Exception:
            pass

    @staticmethod
    def _ensure_model(model_path: Path):
        minimum_size = 5_000_000

        if (
            model_path.exists()
            and model_path.stat().st_size >= minimum_size
        ):
            return

        model_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        urllib.request.urlretrieve(
            MODEL_URL,
            model_path,
        )

        size = model_path.stat().st_size

        if size < minimum_size:
            model_path.unlink(missing_ok=True)
            raise RuntimeError(
                "Модель MediaPipe скачалась некорректно. "
                "Проверьте подключение к интернету и повторите запуск."
            )
