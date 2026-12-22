from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class PushUpViewpointFeatures:
    horizontal_ratio: float
    shoulder_ratio: float
    hip_ratio: float
    pair_consistency: float
    body_axis_length: float
    visibility: float


class PushUpViewpointCandidate(ABC):
    @abstractmethod
    def score(self, features: PushUpViewpointFeatures) -> float:
        raise NotImplementedError


def extract_push_up_features(landmarks, frame_shape):
    """Извлекает признаки ракурса с нормализацией по геометрии корпуса."""
    if landmarks is None or frame_shape is None or len(frame_shape) < 2:
        return None

    points = np.asarray(landmarks, dtype=np.float64)
    if points.ndim != 2 or points.shape[0] < 25 or points.shape[1] < 4:
        return None

    height, width = int(frame_shape[0]), int(frame_shape[1])
    if height <= 0 or width <= 0:
        return None

    indices = [11, 12, 23, 24]
    joints = points[indices]
    if not np.all(np.isfinite(joints[:, :4])):
        return None

    visibility = float(np.min(joints[:, 3]))
    if visibility < 0.65:
        return None

    left_shoulder, right_shoulder, left_hip, right_hip = joints

    # x и z приводятся к масштабу ширины кадра, y — к высоте.
    scale = np.array([width, height, width], dtype=np.float64)
    ls, rs, lh, rh = (
        left_shoulder[:3] * scale,
        right_shoulder[:3] * scale,
        left_hip[:3] * scale,
        right_hip[:3] * scale,
    )

    def pair_ratio(left, right):
        horizontal = abs(float(left[0] - right[0]))
        depth = abs(float(left[2] - right[2]))
        total = horizontal + depth
        if total < 2.0:
            return None
        return horizontal / total

    shoulder_ratio = pair_ratio(ls, rs)
    hip_ratio = pair_ratio(lh, rh)
    if shoulder_ratio is None or hip_ratio is None:
        return None

    pair_consistency = abs(shoulder_ratio - hip_ratio)
    if pair_consistency > 0.42:
        return None

    horizontal_ratio = float(
        np.median([shoulder_ratio, hip_ratio])
    )

    shoulder_center = (ls + rs) / 2.0
    hip_center = (lh + rh) / 2.0
    body_axis_length = float(np.linalg.norm(shoulder_center - hip_center))

    # Слишком короткая или вырожденная проекция не позволяет надёжно
    # различить передний, боковой и диагональный ракурсы.
    if body_axis_length < max(8.0, width * 0.025):
        return None

    return PushUpViewpointFeatures(
        horizontal_ratio=horizontal_ratio,
        shoulder_ratio=float(shoulder_ratio),
        hip_ratio=float(hip_ratio),
        pair_consistency=float(pair_consistency),
        body_axis_length=body_axis_length,
        visibility=visibility,
    )


def normalize_score(value):
    return float(np.clip(value, 0.0, 1.0))
