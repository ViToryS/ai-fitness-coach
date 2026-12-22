from __future__ import annotations

from collections import defaultdict, deque

import numpy as np


class KneeMedialDisplacementCalculator:
    """Оценивает медиальное смещение колена относительно направления стопы.

    Измерение является скрининговым геометрическим показателем, а не
    медицински точным углом отведения коленного сустава.

    Для каждого кадра строится локальная поперечная ось:
    - основное направление «лево–право» берётся по тазу;
    - если тазовая ось ненадёжна, используется ось плеч;
    - ось проецируется перпендикулярно продольному направлению стопы.

    В исходной стойке собирается индивидуальная базовая величина. Во время
    приседания измеряется изменение медиального смещения относительно неё,
    нормированное на длину голени.
    """

    SIDES = {
        "left": {
            "hip": 23,
            "knee": 25,
            "ankle": 27,
            "heel": 29,
            "toe": 31,
            "medial_sign": 1.0,
        },
        "right": {
            "hip": 24,
            "knee": 26,
            "ankle": 28,
            "heel": 30,
            "toe": 32,
            "medial_sign": -1.0,
        },
    }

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

    def collect_baseline(self, landmarks) -> None:
        """Сохраняет измерения текущего кадра исходной стойки."""
        values = self._calculate_raw_values(landmarks)

        for side, value in values.items():
            self._baseline_samples[side].append(value)

    def finalize_baseline(self) -> bool:
        """Фиксирует медиану измерений исходной стойки."""
        baseline = {}

        for side, samples in self._baseline_samples.items():
            if len(samples) < self.min_baseline_samples:
                continue

            baseline[side] = float(np.median(list(samples)))

        self._baseline = baseline
        return self.is_calibrated

    def calculate(self, landmarks) -> float | None:
        """Возвращает максимальное медиальное смещение в процентах.

        Возвращается None, если исходная стойка не откалибрована или в
        текущем кадре нет пригодных точек хотя бы одной ноги.
        """
        if not self.is_calibrated:
            self.last_by_side = {}
            return None

        current = self._calculate_raw_values(landmarks)
        differences = {}

        for side, value in current.items():
            baseline = self._baseline.get(side)

            if baseline is None:
                continue

            # Положительное значение означает движение колена внутрь.
            differences[side] = max(0.0, value - baseline) * 100.0

        self.last_by_side = differences

        if not differences:
            return None

        return float(max(differences.values()))

    def _calculate_raw_values(self, landmarks) -> dict[str, float]:
        if landmarks is None:
            return {}

        points = np.asarray(landmarks, dtype=np.float64)

        if (
            points.ndim != 2
            or points.shape[0] < 33
            or points.shape[1] < 4
        ):
            return {}

        body_axis = self._body_lateral_axis(points)

        if body_axis is None:
            return {}

        values = {}

        for side, roles in self.SIDES.items():
            indices = [
                roles["hip"],
                roles["knee"],
                roles["ankle"],
                roles["heel"],
                roles["toe"],
            ]
            joints = points[indices]

            if not np.all(np.isfinite(joints[:, :4])):
                continue

            if (
                np.min(joints[:, 3])
                < self.visibility_threshold
            ):
                continue

            hip = points[roles["hip"], :3]
            knee = points[roles["knee"], :3]
            ankle = points[roles["ankle"], :3]
            heel = points[roles["heel"], :3]
            toe = points[roles["toe"], :3]

            foot_direction = toe - heel
            foot_length = float(np.linalg.norm(foot_direction))

            if foot_length <= 1e-6:
                continue

            foot_direction /= foot_length

            medial_axis = (
                body_axis * roles["medial_sign"]
            )

            # Учитываем разворот стопы: поперечная ось должна быть
            # перпендикулярна продольному направлению именно этой стопы.
            medial_axis = (
                medial_axis
                - np.dot(medial_axis, foot_direction)
                * foot_direction
            )

            medial_length = float(np.linalg.norm(medial_axis))

            if medial_length <= 1e-6:
                continue

            medial_axis /= medial_length

            shank = knee - ankle
            shank_length = float(np.linalg.norm(shank))

            if shank_length <= 1e-6:
                continue

            # Знаковая составляющая положения колена внутрь относительно
            # голеностопа, нормированная на длину голени.
            ratio = float(
                np.dot(shank, medial_axis) / shank_length
            )

            if np.isfinite(ratio):
                values[side] = ratio

        return values

    def _body_lateral_axis(
        self,
        points: np.ndarray,
    ) -> np.ndarray | None:
        """Возвращает единичную ось слева направо по тазу или плечам."""
        for left_index, right_index in ((23, 24), (11, 12)):
            pair = points[[left_index, right_index]]

            if not np.all(np.isfinite(pair[:, :4])):
                continue

            if (
                np.min(pair[:, 3])
                < self.visibility_threshold
            ):
                continue

            axis = (
                points[right_index, :3]
                - points[left_index, :3]
            )
            length = float(np.linalg.norm(axis))

            if length > 1e-6:
                return axis / length

        return None
