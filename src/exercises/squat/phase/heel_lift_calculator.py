from __future__ import annotations

from collections import defaultdict, deque

import numpy as np


class HeelLiftCalculator:
    """Оценивает подъём пятки относительно носка в боковой проекции.

    В исходной стойке для каждой ноги определяется индивидуальное
    направление стопы. Во время приседания измеряется изменение
    перпендикулярного смещения пятки относительно носка.

    Результат нормируется на длину стопы и выражается в процентах.
    Это геометрический признак подъёма пятки, а не измерение силы опоры.
    """

    SIDES = {
        "left": {
            "heel": 29,
            "toe": 31,
        },
        "right": {
            "heel": 30,
            "toe": 32,
        },
    }

    MIN_FOOT_LENGTH_PX = 5.0
    MIN_HORIZONTAL_RATIO = 0.55

    def __init__(
        self,
        visibility_threshold: float = 0.6,
        min_baseline_samples: int = 5,
        max_baseline_samples: int = 40,
    ):
        if not 0.0 <= visibility_threshold <= 1.0:
            raise ValueError(
                "visibility_threshold должен находиться в диапазоне 0..1"
            )

        if min_baseline_samples < 1:
            raise ValueError(
                "min_baseline_samples должен быть больше нуля"
            )

        if max_baseline_samples < min_baseline_samples:
            raise ValueError(
                "max_baseline_samples не может быть меньше "
                "min_baseline_samples"
            )

        self.visibility_threshold = float(visibility_threshold)
        self.min_baseline_samples = int(min_baseline_samples)
        self.max_baseline_samples = int(max_baseline_samples)

        self._baseline_samples = {
            side: deque(maxlen=self.max_baseline_samples)
            for side in self.SIDES
        }

        self._baseline = {}
        self.last_by_side = {}

    @property
    def is_calibrated(self) -> bool:
        return bool(self._baseline)

    def reset(self) -> None:
        self.reset_baseline()

    def reset_baseline(self) -> None:
        for samples in self._baseline_samples.values():
            samples.clear()

        self._baseline.clear()
        self.last_by_side = {}

    def collect_baseline(self, landmarks, frame_shape) -> None:
        """Собирает геометрию стоп во время исходной стойки."""
        feet = self._extract_feet(landmarks, frame_shape)

        for side, foot in feet.items():
            self._baseline_samples[side].append(
                foot["vector"].copy()
            )

    def finalize_baseline(self) -> bool:
        """Фиксирует индивидуальное положение стоп по медиане."""
        baseline = {}

        for side, samples in self._baseline_samples.items():
            if len(samples) < self.min_baseline_samples:
                continue

            vectors = [
                np.asarray(vector, dtype=np.float64)
                for vector in samples
            ]

            directions = []

            for vector in vectors:
                length = float(np.linalg.norm(vector))

                if length <= self.MIN_FOOT_LENGTH_PX:
                    continue

                directions.append(vector / length)

            if len(directions) < self.min_baseline_samples:
                continue

            average_direction = np.mean(
                directions,
                axis=0,
            )

            direction_length = float(
                np.linalg.norm(average_direction)
            )

            if direction_length <= 1e-6:
                continue

            foot_axis = (
                average_direction / direction_length
            )

            # Перпендикулярная ось направлена вниз изображения.
            normal = np.array(
                [
                    -foot_axis[1],
                    foot_axis[0],
                ],
                dtype=np.float64,
            )

            if normal[1] < 0:
                normal *= -1.0

            baseline_values = []

            for vector in vectors:
                length = float(np.linalg.norm(vector))

                if length <= self.MIN_FOOT_LENGTH_PX:
                    continue

                value = float(
                    np.dot(vector, normal) / length
                )

                if np.isfinite(value):
                    baseline_values.append(value)

            if len(baseline_values) < self.min_baseline_samples:
                continue

            baseline[side] = {
                "normal": normal,
                "value": float(
                    np.median(baseline_values)
                ),
            }

        self._baseline = baseline
        self.last_by_side = {}

        return self.is_calibrated

    def calculate(self, landmarks, frame_shape) -> float | None:
        """Возвращает подъём пятки в процентах длины стопы.

        Используется сторона с наиболее высокой видимостью точек.
        Если исходная стойка не откалибрована или точки ненадёжны,
        возвращается None.
        """
        if not self.is_calibrated:
            self.last_by_side = {}
            return None

        feet = self._extract_feet(
            landmarks,
            frame_shape,
        )

        measurements = {}

        for side, foot in feet.items():
            baseline = self._baseline.get(side)

            if baseline is None:
                continue

            vector = foot["vector"]
            length = float(np.linalg.norm(vector))

            if length <= self.MIN_FOOT_LENGTH_PX:
                continue

            current_value = float(
                np.dot(
                    vector,
                    baseline["normal"],
                ) / length
            )

            if not np.isfinite(current_value):
                continue

            difference = max(
                0.0,
                current_value - baseline["value"],
            )

            measurements[side] = {
                "value": difference * 100.0,
                "visibility": foot["visibility"],
            }

        self.last_by_side = {
            side: float(data["value"])
            for side, data in measurements.items()
        }

        if not measurements:
            return None

        # В боковом ракурсе дальняя стопа может перекрываться.
        # Поэтому выбираем наиболее видимую откалиброванную сторону,
        # а не усредняем координаты двух ног.
        best_side = max(
            measurements,
            key=lambda side: measurements[side]["visibility"],
        )

        return float(
            measurements[best_side]["value"]
        )

    def _extract_feet(self, landmarks, frame_shape) -> dict:
        if landmarks is None or frame_shape is None:
            return {}

        points = np.asarray(
            landmarks,
            dtype=np.float64,
        )

        if (
            points.ndim != 2
            or points.shape[0] < 33
            or points.shape[1] < 4
        ):
            return {}

        if len(frame_shape) < 2:
            return {}

        height = int(frame_shape[0])
        width = int(frame_shape[1])

        if height <= 0 or width <= 0:
            return {}

        scale = np.array(
            [width, height],
            dtype=np.float64,
        )

        feet = {}

        for side, roles in self.SIDES.items():
            heel_index = roles["heel"]
            toe_index = roles["toe"]

            joints = points[
                [heel_index, toe_index]
            ]

            if not np.all(np.isfinite(joints[:, :4])):
                continue

            visibility = float(
                np.min(joints[:, 3])
            )

            if visibility < self.visibility_threshold:
                continue

            heel = (
                points[heel_index, :2] * scale
            )

            toe = (
                points[toe_index, :2] * scale
            )

            vector = toe - heel
            length = float(np.linalg.norm(vector))

            if length <= self.MIN_FOOT_LENGTH_PX:
                continue

            horizontal_ratio = (
                abs(float(vector[0])) / length
            )

            # Если стопа почти направлена в глубину кадра,
            # боковая проекция недостаточно информативна.
            if horizontal_ratio < self.MIN_HORIZONTAL_RATIO:
                continue

            feet[side] = {
                "vector": vector,
                "visibility": visibility,
            }

        return feet