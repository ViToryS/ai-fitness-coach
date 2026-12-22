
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


class TechniqueAnalyzer:
    """Общий механизм проверки ошибок техники упражнения."""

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

        self._validate_rules()

        for rule in self.rules:
            self._states[rule["id"]] = TechniqueCheckState()

    def _validate_rules(self):
        required_fields = {
            "id",
            "code",
            "measurement",
            "measurement_phase",
            "evaluation_trigger",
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
            missing = required_fields - rule.keys()

            if missing:
                raise ValueError(
                    "В правиле проверки отсутствуют поля: "
                    + ", ".join(sorted(missing))
                )

            if rule["id"] in rule_ids:
                raise ValueError(
                    f"Повторяется идентификатор проверки: {rule['id']}"
                )

            if rule["code"] in error_codes:
                raise ValueError(
                    f"Повторяется код ошибки: {rule['code']}"
                )

            rule_ids.add(rule["id"])
            error_codes.add(rule["code"])

            if not isinstance(rule["enabled"], bool):
                raise ValueError(
                    f"Некорректный enabled у правила {rule['id']}"
                )

            if rule["violation"]["operator"] not in self.OPERATORS:
                raise ValueError(
                    "Неизвестный оператор проверки: "
                    f"{rule['violation']['operator']}"
                )

            threshold = rule["violation"]["value"]

            if isinstance(threshold, bool) or not isinstance(
                threshold, (int, float)
            ):
                raise ValueError(
                    f"Некорректный порог проверки {rule['id']}"
                )

            hold = rule["display_hold_sec"]

            if isinstance(hold, bool) or not isinstance(
                hold, (int, float)
            ) or hold < 0:
                raise ValueError(
                    f"Некорректное время отображения {rule['id']}"
                )

    def update(
        self,
        phase_code: str | None,
        viewpoint,
        measurements: dict,
    ) -> list:
        events = []

        if phase_code is None:
            return events

        phase_code = phase_code.upper()
        now = self._clock()

        for rule in self.rules:
            if not rule["enabled"]:
                continue

            state = self._states[rule["id"]]

            if phase_code in rule["evaluation_reset_phases"]:
                state.evaluated = False

            if phase_code in rule["clear_immediately_phases"]:
                events.extend(
                    self._clear(rule, state)
                )

            if phase_code in rule["hold_clear_phases"]:
                if self._hold_elapsed(rule, state, now):
                    events.extend(
                        self._clear(rule, state)
                    )

            if phase_code != rule["evaluation_trigger"]:
                continue

            if state.evaluated:
                continue

            measurement_name = rule["measurement"]
            value = measurements.get(measurement_name)

            if value is None:
                continue

            state.evaluated = True

            events.extend(
                self._evaluate(
                    rule,
                    state,
                    value,
                    viewpoint,
                    now,
                )
            )

        return events

    def _evaluate(
        self,
        rule: dict,
        state: TechniqueCheckState,
        value: float,
        viewpoint,
        now: float,
    ) -> list:
        value = float(value)

        condition = rule["violation"]
        comparison = self.OPERATORS[
            condition["operator"]
        ]

        violation = comparison(
            value,
            condition["value"],
        )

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
            TechniqueErrorDetected(
                code=rule["code"],
                message=rule["message"],
                phase=rule["measurement_phase"],
                viewpoint=getattr(
                    viewpoint,
                    "value",
                    str(viewpoint),
                ),
                value=value,
                unit=rule["unit"],
            )
        )

        return events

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

            events.extend(
                self._clear(rule, state)
            )

        return events
