
import operator
import time

from src.exercises.base.analysis_event import (
    TechniqueErrorCleared,
    TechniqueErrorDetected,
)


class SquatDepthAnalyzer:
    """Проверяет глубину приседания один раз за повторение."""

    OPERATORS = {
        "greater_than": operator.gt,
        "less_than": operator.lt,
        "greater_than_or_equal": operator.ge,
        "less_than_or_equal": operator.le,
        "equal": operator.eq,
    }

    def __init__(self, clock=None, profile=None):
        if profile is None:
            raise ValueError(
                "Для SquatDepthAnalyzer необходим профиль приседания."
            )

        self._clock = clock or time.monotonic

        self.rule = profile.depth_check

        self.error_hold_sec = self.rule[
            "display_hold_sec"
        ]

        self.unit = self.rule["unit"]

        self._active = False
        self._detected_at = None
        self._evaluated = False

        self.last_evaluation = None

    def update(
        self,
        phase_code,
        viewpoint,
        rep_min_angle,
    ) -> list:
        events = []

        if not self.rule["enabled"] or phase_code is None:
            return events

        phase_code = phase_code.upper()
        now = self._clock()

        ## TODO Исправить: очищение сообщения об ошибке при появление любого другого сообщения
        if phase_code == "DESCENT":
            self._evaluated = False
            events.extend(self._clear())

            if self._hold_elapsed(now):
                events.extend(self._clear())

        elif phase_code == "READY":
            self._evaluated = False

            if self._hold_elapsed(now):
                events.extend(self._clear())

        elif phase_code == "ASCENT":
            if not self._evaluated and rep_min_angle is not None:
                self._evaluated = True

                events.extend(
                    self._evaluate(
                        rep_min_angle,
                        viewpoint,
                        now,
                    )
                )

        return events

    def _hold_elapsed(self, now) -> bool:
        if not self._active:
            return False

        return (
            now - self._detected_at
            >= self.error_hold_sec
        )

    def _evaluate(self, angle, viewpoint, now) -> list:
        violation = self._find_violation(angle)

        self.last_evaluation = {
            "min_angle": float(angle),
            "violation": (
                self.rule["code"] if violation else None
            ),
        }

        if not violation:
            return self._clear()

        events = self._clear()

        self._active = True
        self._detected_at = now

        events.append(
            TechniqueErrorDetected(
                code=self.rule["code"],
                message=self.rule["message"],
                phase=self.rule["measurement_phase"],
                viewpoint=getattr(
                    viewpoint,
                    "value",
                    str(viewpoint),
                ),
                value=float(angle),
                unit=self.unit,
            )
        )

        return events

    def _find_violation(self, angle: float) -> bool:
        condition = self.rule["violation"]

        comparison = self.OPERATORS.get(
            condition["operator"]
        )

        if comparison is None:
            raise ValueError(
                f"Неизвестный оператор: {condition['operator']}"
            )

        return comparison(
            angle,
            condition["value"],
        )

    def _clear(self) -> list:
        if not self._active:
            return []

        self._active = False
        self._detected_at = None

        return [
            TechniqueErrorCleared(
                code=self.rule["code"]
            )
        ]

    def reset(self) -> list:
        self._evaluated = False
        return self._clear()
