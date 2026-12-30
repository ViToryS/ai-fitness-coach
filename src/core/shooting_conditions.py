import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

CONFIG_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "shooting_conditions.json"
)

BODY_PARTS = {
    "shoulder": (11, 12, "плечи"),
    "elbow": (13, 14, "локти"),
    "wrist": (15, 16, "кисти"),
    "hip": (23, 24, "таз"),
    "knee": (25, 26, "колени"),
    "ankle": (27, 28, "стопы"),
}


@dataclass
class FrameData:
    brightness: float
    points: list
    missing: list


class BrightnessCheck:

    def __init__(self, config):
        self.minimum = config["brightness"]["min"]
        self.maximum = config["brightness"]["max"]

    def evaluate(self, data: FrameData):
        if data.brightness < self.minimum:
            return "Слишком темно. Включите свет или повернитесь к окну."

        if data.brightness > self.maximum:
            return (
                "Слишком светло. Уберите яркий свет из кадра и не снимайте "
                "против окна."
            )

        return None


class FullBodyCheck:

    def evaluate(self, data: FrameData):
        if not data.points:
            return "Человек не виден. Встаньте перед камерой."

        if data.missing:
            return (
                f"Тело не полностью в кадре, не видны: "
                f"{', '.join(data.missing)}. Отойдите или поправьте камеру."
            )

        return None


class DistanceCheck:

    def __init__(self, config):
        self.minimum = config["distance"]["min_body_share"]
        self.maximum = config["distance"]["max_body_share"]

    def evaluate(self, data: FrameData):
        if not data.points or data.missing:
            return None

        points = np.asarray(data.points)
        share = float(max(np.ptp(points[:, 0]), np.ptp(points[:, 1])))

        if share > self.maximum:
            return "Вы слишком близко. Отойдите от камеры (обычно на 2–3 м)."

        if share < self.minimum:
            return "Вы слишком далеко. Подойдите ближе (обычно на 2–3 м)."

        return None


class ShootingConditionsChecker:

    def __init__(self, exercise_code, clock=None, config_path=CONFIG_PATH):
        with Path(config_path).open("r", encoding="utf-8") as file:
            config = json.load(file)

        self._clock = clock or time.monotonic
        self.parts = config["required_parts"].get(
            exercise_code, ["shoulder", "hip", "knee", "ankle"]
        )
        self.margin = config["edge_margin"]
        self.visibility_min = config["visibility_min"]
        self.stable_sec = config["stable_sec"]
        self.report_interval = config["report_interval_sec"]
        self.checks = (
            BrightnessCheck(config),
            FullBodyCheck(),
            DistanceCheck(config),
        )
        self._good_since = None
        self._last_report = None
        self.issues = []

    def _inside(self, point):
        return (
            point[3] >= self.visibility_min
            and self.margin <= point[0] <= 1 - self.margin
            and self.margin <= point[1] <= 1 - self.margin
        )

    def _frame_data(self, frame, landmarks):
        brightness = float(np.mean(frame[::4, ::4]))
        points = []
        missing = []

        if landmarks is not None:
            for part in self.parts:
                left, right, title = BODY_PARTS[part]
                visible = [
                    landmarks[index][:2]
                    for index in (left, right)
                    if self._inside(landmarks[index])
                ]

                if not visible:
                    missing.append(title)

                points.extend(visible)

            if self._inside(landmarks[0]):
                points.append(landmarks[0][:2])

            if not points:
                points = [landmarks[0][:2]]

        return FrameData(brightness, points, missing)

    def evaluate(self, frame, landmarks) -> list:
        data = self._frame_data(frame, landmarks)
        return [
            issue
            for check in self.checks
            if (issue := check.evaluate(data)) is not None
        ]

    def update(self, frame, landmarks):
        now = self._clock()
        issues = self.evaluate(frame, landmarks)

        if issues:
            self._good_since = None
        elif self._good_since is None:
            self._good_since = now

        passed = (
            self._good_since is not None
            and now - self._good_since >= self.stable_sec
        )
        due = (
            self._last_report is None
            or now - self._last_report >= self.report_interval
        )

        if passed or due:
            self._last_report = now
            self.issues = issues
            return passed, issues

        return None
