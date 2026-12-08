from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np


@dataclass
class FeedbackIssue:
    message: str
    points: list[int]
    severity: str = "warning"


class VisualFeedback:

    def __init__(
        self,
        min_depth_angle: float = 110.0,
        max_torso_lean: float = 35.0,
        knee_tracking_threshold: float = 0.12,
        visibility_threshold: float = 0.5,
    ):
        self.min_depth_angle = min_depth_angle
        self.max_torso_lean = max_torso_lean
        self.knee_tracking_threshold = knee_tracking_threshold
        self.visibility_threshold = visibility_threshold

    def analyze(self, landmarks, phase_code: Optional[str]) -> list[FeedbackIssue]:
        if landmarks is None:
            return []

        pts = np.asarray(landmarks)
        if pts.ndim != 2 or pts.shape[0] < 29 or pts.shape[1] < 4:
            return []

        issues: list[FeedbackIssue] = []

        if phase_code == "bottom":
            angle = self._knee_angle(pts)
            if angle is not None and angle > self.min_depth_angle:
                issues.append(FeedbackIssue("Глубже", [23, 24, 25, 26], "error"))

        lean = self._torso_lean(pts)
        if lean is not None and lean > self.max_torso_lean:
            issues.append(FeedbackIssue("Держите спину прямее", [11, 12, 23, 24], "warning"))

        if self._knees_inward(pts):
            issues.append(FeedbackIssue("Колени не заваливайте внутрь", [25, 26, 27, 28], "error"))

        return issues

    def draw(self, frame: np.ndarray, landmarks, issues: list[FeedbackIssue]) -> np.ndarray:
        if not issues or landmarks is None:
            return frame

        pts = np.asarray(landmarks)
        h, w = frame.shape[:2]
        y = 30

        for issue in issues:
            color = (0, 0, 255) if issue.severity == "error" else (0, 165, 255)

            for idx in issue.points:
                if idx >= pts.shape[0]:
                    continue
                if pts[idx, 3] < self.visibility_threshold:
                    continue
                x = int(pts[idx, 0] * w)
                y_point = int(pts[idx, 1] * h)
                cv2.circle(frame, (x, y_point), 14, color, 3, cv2.LINE_AA)

            cv2.putText(
                frame,
                issue.message,
                (10, y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                color,
                2,
                cv2.LINE_AA,
            )
            y += 28

        return frame

    def _knee_angle(self, pts: np.ndarray) -> Optional[float]:
        angles = []
        for hip, knee, ankle in ((23, 25, 27), (24, 26, 28)):
            joints = pts[[hip, knee, ankle]]
            if np.min(joints[:, 3]) < self.visibility_threshold:
                continue
            angle = self._calculate_angle(joints[0, :2], joints[1, :2], joints[2, :2])
            if angle is not None:
                angles.append(angle)
        return float(np.mean(angles)) if angles else None

    def _torso_lean(self, pts: np.ndarray) -> Optional[float]:
        idx = [11, 12, 23, 24]
        if np.min(pts[idx, 3]) < self.visibility_threshold:
            return None

        shoulder = (pts[11, :2] + pts[12, :2]) / 2
        hip = (pts[23, :2] + pts[24, :2]) / 2
        dx = abs(float(shoulder[0] - hip[0]))
        dy = abs(float(shoulder[1] - hip[1]))

        if dy < 1e-6:
            return None

        return float(np.degrees(np.arctan2(dx, dy)))

    def _knees_inward(self, pts: np.ndarray) -> bool:
        if np.min(pts[[23, 24, 25, 26, 27, 28], 3]) < self.visibility_threshold:
            return False

        hip_y = (pts[23, 1] + pts[24, 1]) / 2
        shoulder_y = (pts[11, 1] + pts[12, 1]) / 2
        torso_height = abs(float(shoulder_y - hip_y))
        if torso_height < 1e-6:
            return False

        threshold = self.knee_tracking_threshold * torso_height
        for knee, ankle in ((25, 27), (26, 28)):
            if abs(float(pts[knee, 0] - pts[ankle, 0])) < threshold:
                return True
        return False

    @staticmethod
    def _calculate_angle(a, b, c) -> Optional[float]:
        ba = a - b
        bc = c - b
        denominator = np.linalg.norm(ba) * np.linalg.norm(bc)
        if denominator < 1e-6:
            return None
        cosine = np.clip(np.dot(ba, bc) / denominator, -1.0, 1.0)
        return float(np.degrees(np.arccos(cosine)))