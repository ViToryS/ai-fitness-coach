import operator
import time

from src.exercises.base.analysis_event import (
    TechniqueErrorCleared,
    TechniqueErrorDetected,
)
from src.infra.profile_repository import ProfileRepository


class SquatDepthAnalyzer:
    """Проверяет глубину приседания ОДИН РАЗ НА ПОВТОРЕНИЕ.

    Было: угол сравнивался с порогом в каждом кадре фазы «Нижняя точка»
    (она длится 0.1-0.5 с), таймер подтверждения сбрасывался от шума,
    а сама фаза включалась ещё и в положении стоя - поэтому ошибка
    появлялась при значениях 150-166° и мигала долю секунды.

    Стало: когда начинается «Подъём», известен минимум угла за повторение
    (rep_min_angle). Он сравнивается с порогом из профиля. При нарушении
    событие TechniqueErrorDetected остаётся на экране, пока пользователь
    не начнёт следующее опускание (но не меньше ERROR_HOLD_SEC).
    """

    ERROR_HOLD_SEC = 2.5

    def __init__(self, clock=None):
        self._clock = clock or time.monotonic

        repository = ProfileRepository()
        profile = repository.load_exercise_profile("squat")
        catalog = repository.load_metric_catalog()

        self.rule = next(
            rule
            for rule in profile["rules"]
            if rule["id"] == "squat_depth"
        )

        metric = next(
            item
            for item in catalog["metrics"]
            if item["code"] == self.rule["metric"]
        )

        self.unit = metric["unit"]
        self.error_hold_sec = profile.get("calibration", {}).get(
            "error_display_hold_sec",
            self.ERROR_HOLD_SEC,
        )
        self.operators = {
            "greater_than": operator.gt,
            "less_than": operator.lt,
            "greater_than_or_equal": operator.ge,
            "less_than_or_equal": operator.le,
            "equal": operator.eq,
        }

        self._active = False
        self._outside_since = None  # для совместимости с диагностикой
        self._detected_at = None
        self._evaluated = False

        self.last_evaluation = None

    # ------------------------------------------------------------------
    def update(
        self,
        phase_code,
        viewpoint,
        rep_min_angle,
    ) -> list:
        """phase_code — код текущей фазы, rep_min_angle — минимум угла
        колена за повторение (или None)."""
        events = []

        if not self.rule.get("enabled", True) or phase_code is None:
            return events

        phase_code = phase_code.upper()
        now = self._clock()

        if phase_code == "DESCENT":
            self._evaluated = False
            events.extend(self._clear())

        elif phase_code == "READY":
            self._evaluated = False

            if (
                self._active
                and now - self._detected_at >= self.ERROR_HOLD_SEC
            ):
                events.extend(self._clear())

        elif phase_code == "ASCENT":
            if not self._evaluated and rep_min_angle is not None:
                self._evaluated = True
                events.extend(
                    self._evaluate(rep_min_angle, viewpoint, now)
                )

        return events

    # ------------------------------------------------------------------
    def _evaluate(self, angle, viewpoint, now) -> list:
        violation = self._find_violation(angle)

        self.last_evaluation = {
            "min_angle": float(angle),
            "violation": None if violation is None else violation["code"],
        }

        if violation is None:
            return self._clear()

        events = self._clear()

        self._active = True
        self._detected_at = now

        events.append(
            TechniqueErrorDetected(
                code=violation["code"],
                message=violation["message"],
                phase="BOTTOM",
                viewpoint=getattr(viewpoint, "value", str(viewpoint)),
                value=float(angle),
                unit=self.unit,
            )
        )

        return events

    def _find_violation(self, angle: float) -> dict | None:
        for violation in self.rule.get("violations", []):
            comparison = self.operators.get(violation["operator"])

            if comparison is None:
                continue

            if comparison(angle, violation["value"]):
                return violation

        return None

    def _clear(self) -> list:
        if not self._active:
            return []

        self._active = False
        self._detected_at = None

        return [TechniqueErrorCleared(code=self.rule["code"])]

    def reset(self) -> list:
        self._evaluated = False
        return self._clear()