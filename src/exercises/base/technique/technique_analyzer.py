from __future__ import annotations

import math
import operator
import time

from dataclasses import dataclass

from src.exercises.base.analysis_event import (
    TechniqueErrorCleared,
    TechniqueErrorDetected,
)


@dataclass
class TechniqueCheckState:
    active: bool = False
    detected_at: float | None = None
    evaluated: bool = False
    candidate_since: float | None = None


class TechniqueAnalyzer:
    """Общий механизм проверки ошибок техники упражнения.

    Поддерживаются два режима:
    - single: однократная оценка в заданной фазе (текущая проверка глубины);
    - continuous: непрерывная оценка в заданных фазах с подтверждением
      отклонения в течение confirmation_sec.
    """

    OPERATORS = {
        "greater_than": operator.gt,
        "less_than": operator.lt,
        "greater_than_or_equal": operator.ge,
        "less_than_or_equal": operator.le,
        "equal": operator.eq,
    }

    def __init__(self, rules: list[dict], clock=None):
        self._clock = clock or time.monotonic
        self.rules = tuple(rules)

        self._states = {}
        self.last_evaluations = {}
        self.violating = set()

        self._validate_rules()

        for rule in self.rules:
            self._states[rule["id"]] = TechniqueCheckState()

    def set_confirmation_sec(self, value: float):
        self._validate_non_negative_number(value, "confirmation_sec")
        self.rules = tuple(
            {**rule, "confirmation_sec": value}
            if rule.get("evaluation_mode") == "continuous"
            else rule
            for rule in self.rules
        )

    def _validate_rules(self):
        if not isinstance(self.rules, tuple):
            raise ValueError("Правила проверок должны быть последовательностью")

        common_fields = {
            "id",
            "code",
            "measurement",
            "evaluation_reset_phases",
            "clear_immediately_phases",
            "hold_clear_phases",
            "violation",
            "message",
            "unit",
            "display_hold_sec",
            "enabled",
        }

        rule_ids = set()
        error_codes = set()

        for rule in self.rules:
            if not isinstance(rule, dict):
                raise ValueError(
                    "Каждое правило проверки должно быть объектом"
                )

            mode = rule.get("evaluation_mode", "single")
            required_fields = set(common_fields)

            if mode == "single":
                required_fields.update({
                    "measurement_phase",
                    "evaluation_trigger",
                })
            elif mode == "continuous":
                required_fields.update({
                    "evaluation_phases",
                    "confirmation_sec",
                })
            else:
                raise ValueError(
                    f"Неизвестный режим проверки: {mode}"
                )

            missing = required_fields - rule.keys()

            if missing:
                raise ValueError(
                    "В правиле проверки отсутствуют поля: "
                    + ", ".join(sorted(missing))
                )

            rule_id = rule["id"]
            code = rule["code"]

            if not isinstance(rule_id, str) or not rule_id.strip():
                raise ValueError("Идентификатор проверки должен быть строкой")

            if not isinstance(code, str) or not code.strip():
                raise ValueError("Код ошибки должен быть строкой")

            if rule_id in rule_ids:
                raise ValueError(
                    f"Повторяется идентификатор проверки: {rule_id}"
                )

            if code in error_codes:
                raise ValueError(
                    f"Повторяется код ошибки: {code}"
                )

            rule_ids.add(rule_id)
            error_codes.add(code)

            if not isinstance(rule["enabled"], bool):
                raise ValueError(
                    f"Некорректный enabled у правила {rule_id}"
                )

            for field in (
                "evaluation_reset_phases",
                "clear_immediately_phases",
                "hold_clear_phases",
            ):
                if not isinstance(rule[field], list):
                    raise ValueError(
                        f"{field} должен быть списком в правиле {rule_id}"
                    )

            if mode == "continuous":
                if not isinstance(rule["evaluation_phases"], list):
                    raise ValueError(
                        "evaluation_phases должен быть списком "
                        f"в правиле {rule_id}"
                    )

                self._validate_non_negative_number(
                    rule["confirmation_sec"],
                    f"confirmation_sec в правиле {rule_id}",
                )
            else:
                if (
                    not isinstance(rule["evaluation_trigger"], str)
                    or not rule["evaluation_trigger"].strip()
                ):
                    raise ValueError(
                        f"Некорректный evaluation_trigger у {rule_id}"
                    )

            viewpoints = rule.get("viewpoints")

            if viewpoints is not None:
                if (
                    not isinstance(viewpoints, list)
                    or any(not isinstance(item, str) for item in viewpoints)
                ):
                    raise ValueError(
                        f"viewpoints должен быть списком строк у {rule_id}"
                    )

            condition = rule["violation"]

            if not isinstance(condition, dict):
                raise ValueError(
                    f"violation должен быть объектом у правила {rule_id}"
                )

            operator_name = condition.get("operator")

            if operator_name not in self.OPERATORS:
                raise ValueError(
                    f"Неизвестный оператор проверки: {operator_name}"
                )

            self._validate_number(
                condition.get("value"),
                f"Порог проверки {rule_id}",
            )

            recovery = rule.get("recovery")

            if recovery is not None:
                if not isinstance(recovery, dict):
                    raise ValueError(
                        f"recovery должен быть объектом у правила {rule_id}"
                    )

                if recovery.get("operator") not in self.OPERATORS:
                    raise ValueError(
                        f"Неизвестный оператор recovery у {rule_id}"
                    )

                self._validate_number(
                    recovery.get("value"),
                    f"Порог восстановления {rule_id}",
                )

            if not isinstance(rule["message"], str):
                raise ValueError(
                    f"message должен быть строкой у правила {rule_id}"
                )

            if not isinstance(rule["unit"], str):
                raise ValueError(
                    f"unit должен быть строкой у правила {rule_id}"
                )

            self._validate_non_negative_number(
                rule["display_hold_sec"],
                f"display_hold_sec в правиле {rule_id}",
            )

    @staticmethod
    def _validate_number(value, description):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
        ):
            raise ValueError(f"{description}: ожидалось конечное число")

    @classmethod
    def _validate_non_negative_number(cls, value, description):
        cls._validate_number(value, description)

        if value < 0:
            raise ValueError(f"{description}: значение не может быть отрицательным")

    def update(
        self,
        phase_code: str | None,
        viewpoint,
        measurements: dict,
    ) -> list:
        events = []
        self.violating = set()

        if not isinstance(measurements, dict):
            measurements = {}

        if phase_code is not None:
            phase_code = str(phase_code).upper()

        now = self._clock()

        for rule in self.rules:
            if not rule["enabled"]:
                continue

            state = self._states[rule["id"]]
            mode = rule.get("evaluation_mode", "single")

            if mode == "continuous":
                events.extend(
                    self._update_continuous(
                        rule,
                        state,
                        phase_code,
                        viewpoint,
                        measurements,
                        now,
                    )
                )
                continue

            if phase_code is None:
                continue

            if phase_code in rule["evaluation_reset_phases"]:
                state.evaluated = False

            if phase_code in rule["clear_immediately_phases"]:
                events.extend(self._clear(rule, state))

            if phase_code in rule["hold_clear_phases"]:
                if self._hold_elapsed(rule, state, now):
                    events.extend(self._clear(rule, state))

            if phase_code != rule["evaluation_trigger"]:
                continue

            if state.evaluated:
                continue

            if not self._viewpoint_allowed(rule, viewpoint):
                continue

            measurement_name = rule["measurement"]
            value = measurements.get(measurement_name)

            if not self._valid_measurement(value):
                continue

            state.evaluated = True

            events.extend(
                self._evaluate_single(
                    rule,
                    state,
                    float(value),
                    viewpoint,
                    now,
                )
            )

        return events

    def _update_continuous(
        self,
        rule: dict,
        state: TechniqueCheckState,
        phase_code: str | None,
        viewpoint,
        measurements: dict,
        now: float,
    ) -> list:
        events = []

        if phase_code is None:
            state.candidate_since = None
            return self._clear(rule, state)

        if phase_code in rule["evaluation_reset_phases"]:
            state.candidate_since = None

        if phase_code in rule["clear_immediately_phases"]:
            state.candidate_since = None
            return self._clear(rule, state)

        if not self._viewpoint_allowed(rule, viewpoint):
            state.candidate_since = None
            return self._clear(rule, state)

        if phase_code in rule["hold_clear_phases"]:
            if self._hold_elapsed(rule, state, now):
                events.extend(self._clear(rule, state))

        if phase_code not in rule["evaluation_phases"]:
            state.candidate_since = None
            return events

        value = measurements.get(rule["measurement"])

        if not self._valid_measurement(value):
            state.candidate_since = None
            return events

        value = float(value)
        violation = self._matches(rule["violation"], value)

        if violation:
            self.violating.add(rule["code"])

        self.last_evaluations[rule["id"]] = {
            "value": value,
            "violation": rule["code"] if violation else None,
            "phase": phase_code,
        }

        if state.active:
            recovery = rule.get("recovery")

            if recovery is None:
                should_clear = not violation
            else:
                should_clear = self._matches(recovery, value)

            if should_clear:
                events.extend(self._clear(rule, state))

            return events

        if not violation:
            state.candidate_since = None
            return events

        if state.candidate_since is None:
            state.candidate_since = now

        if (
            now - state.candidate_since
            < rule["confirmation_sec"]
        ):
            return events

        state.active = True
        state.detected_at = now
        state.candidate_since = None

        events.append(
            self._detected_event(
                rule=rule,
                value=value,
                viewpoint=viewpoint,
                phase=phase_code,
            )
        )

        return events

    def _evaluate_single(
        self,
        rule: dict,
        state: TechniqueCheckState,
        value: float,
        viewpoint,
        now: float,
    ) -> list:
        violation = self._matches(rule["violation"], value)

        self.last_evaluations[rule["id"]] = {
            "value": value,
            "violation": rule["code"] if violation else None,
        }

        if not violation:
            return self._clear(rule, state)

        events = self._clear(rule, state)

        state.active = True
        state.detected_at = now

        events.append(
            self._detected_event(
                rule=rule,
                value=value,
                viewpoint=viewpoint,
                phase=rule["measurement_phase"],
            )
        )

        return events

    def _detected_event(
        self,
        rule: dict,
        value: float,
        viewpoint,
        phase: str,
    ) -> TechniqueErrorDetected:
        return TechniqueErrorDetected(
            code=rule["code"],
            message=rule["message"],
            phase=phase,
            viewpoint=self._viewpoint_label(viewpoint),
            value=float(value),
            unit=rule["unit"],
        )

    @staticmethod
    def _matches(condition: dict, value: float) -> bool:
        comparison = TechniqueAnalyzer.OPERATORS[
            condition["operator"]
        ]
        return bool(comparison(value, condition["value"]))

    @staticmethod
    def _valid_measurement(value) -> bool:
        if value is None or isinstance(value, bool):
            return False

        try:
            return math.isfinite(float(value))
        except (TypeError, ValueError):
            return False

    @staticmethod
    def _viewpoint_code(viewpoint) -> str:
        name = getattr(viewpoint, "name", None)

        if name is not None:
            return str(name).lower()

        return str(viewpoint).lower()

    @classmethod
    def _viewpoint_label(cls, viewpoint) -> str:
        return str(
            getattr(
                viewpoint,
                "value",
                viewpoint,
            )
        )

    @classmethod
    def _viewpoint_allowed(cls, rule: dict, viewpoint) -> bool:
        allowed = rule.get("viewpoints")

        if allowed is None:
            return True

        return cls._viewpoint_code(viewpoint) in {
            str(item).lower()
            for item in allowed
        }

    @staticmethod
    def _hold_elapsed(
        rule: dict,
        state: TechniqueCheckState,
        now: float,
    ) -> bool:
        if not state.active or state.detected_at is None:
            return False

        return (
            now - state.detected_at
            >= rule["display_hold_sec"]
        )

    @staticmethod
    def _clear(
        rule: dict,
        state: TechniqueCheckState,
    ) -> list:
        state.candidate_since = None

        if not state.active:
            return []

        state.active = False
        state.detected_at = None

        return [
            TechniqueErrorCleared(
                code=rule["code"]
            )
        ]

    def reset(self) -> list:
        events = []

        for rule in self.rules:
            state = self._states[rule["id"]]
            state.evaluated = False
            state.candidate_since = None

            events.extend(self._clear(rule, state))

        return events
