import json
from dataclasses import dataclass
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "config" / "angle_ranges.json"


@dataclass(frozen=True)
class AngleRange:
    key: str
    phase: str
    parameter: str
    minimum: float
    maximum: float
    lower_limit: float
    upper_limit: float
    min_editable: bool
    max_editable: bool


class FixedBound:
    editable = False

    def __init__(self, value):
        self.value = value

    def read(self, profile):
        return self.value

    def write(self, profile, value):
        pass


class PathBound:
    editable = True

    def __init__(self, path):
        self.path = path

    def _target(self, profile):
        node = profile

        for key in self.path[:-1]:
            node = node[key]

        return node

    def read(self, profile):
        return self._target(profile)[self.path[-1]]

    def write(self, profile, value):
        self._target(profile)[self.path[-1]] = value


class RuleBound:
    editable = True

    def __init__(self, rule_id, field=None):
        self.rule_id = rule_id
        self.field = field or ["violation", "value"]

    def _rule(self, profile):
        return next(
            rule
            for rule in profile["technique_checks"]
            if rule["id"] == self.rule_id
        )

    def read(self, profile):
        node = self._rule(profile)

        for key in self.field:
            node = node[key]

        return node

    def write(self, profile, value):
        rule = self._rule(profile)
        old = self.read(profile)
        node = rule

        for key in self.field[:-1]:
            node = node[key]

        node[self.field[-1]] = value

        if self.field == ["violation", "value"] and "recovery" in rule:
            rule["recovery"]["value"] += value - old


class BoundFactory:

    @staticmethod
    def create(description):
        if "fixed" in description:
            return FixedBound(description["fixed"])

        if "path" in description:
            return PathBound(description["path"])

        if "rule" in description:
            return RuleBound(description["rule"], description.get("field"))

        raise ValueError(f"Неизвестный тип границы диапазона: {description}")


class RangeProfileAdapter:

    def __init__(self, schema_path=SCHEMA_PATH):
        with Path(schema_path).open("r", encoding="utf-8") as file:
            self._schema = json.load(file)

    def _items(self, exercise_code):
        return [
            (
                item,
                BoundFactory.create(item["min"]),
                BoundFactory.create(item["max"]),
            )
            for item in self._schema.get(exercise_code, [])
        ]

    def ranges(self, exercise_code, profile) -> list[AngleRange]:
        return [
            AngleRange(
                key=item["key"],
                phase=item["phase"],
                parameter=item["parameter"],
                minimum=low.read(profile),
                maximum=high.read(profile),
                lower_limit=item["limits"][0],
                upper_limit=item["limits"][1],
                min_editable=low.editable,
                max_editable=high.editable,
            )
            for item, low, high in self._items(exercise_code)
        ]

    def apply(self, exercise_code, profile, overrides: dict) -> dict:
        for item, low, high in self._items(exercise_code):
            if item["key"] not in overrides:
                continue

            minimum, maximum = overrides[item["key"]]

            if self.validate(item["limits"], minimum, maximum):
                continue

            low.write(profile, minimum)
            high.write(profile, maximum)

        self._describe_arm_rules(profile)
        return profile

    @staticmethod
    def validate(limits, minimum, maximum) -> str:
        lower, upper = limits

        if minimum < lower:
            return f"минимум не может быть меньше {lower:g}°"

        if maximum > upper:
            return f"максимум не может быть больше {upper:g}°"

        if minimum >= maximum:
            return "минимум должен быть меньше максимума"

        return ""

    @staticmethod
    def _describe_arm_rules(profile):
        for rule in profile.get("technique_checks", []):
            limits = rule.get("arm_limits")

            if not limits:
                continue

            rule["criteria_text"] = (
                f"угол локтя вне {limits['elbow_min']:g}–"
                f"{limits['elbow_max']:g}° или плечо отклонено от вертикали "
                f"больше чем на {limits['tilt_max']:g}°"
            )
            rule["message"] = (
                "Неверное положение рук: локти должны находиться под "
                f"плечами, угол локтя — {limits['elbow_min']:g}–"
                f"{limits['elbow_max']:g}°"
            )
