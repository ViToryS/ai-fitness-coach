# profile_validator.py
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

PROFILE_SCHEMA: dict[str, dict[str, Any]] = {
    "name": {"type": str, "required": True},
    "version": {"type": int, "required": True, "min": 1},
    "description": {"type": str, "required": False},
    "exercise": {"type": str, "required": False},
    "joints": {"type": list, "required": True, "item_type": str},
    "visibility_threshold": {"type": float, "required": True, "min": 0.0, "max": 1.0},
    "smoothing_alpha": {"type": float, "required": True, "min": 0.0, "max": 1.0},
    "target_angles": {"type": dict, "required": False, "value_type": (int, float)},
    "repetitions": {"type": dict, "required": False},
    "feedback": {"type": dict, "required": False},
    "audio": {"type": dict, "required": False},
}

DEFAULTS: dict[str, Any] = {
    "exercise": "squat",
    "description": "",
    "target_angles": {},
    "repetitions": {
        "target_reps": 10,
        "target_sets": 3,
        "announce_every": 1,
        "count_partial": False,
    },
    "feedback": {
        "min_depth_angle": 110.0,
        "max_torso_lean": 35.0,
        "knee_tracking_threshold": 0.12,
    },
    "audio": {
        "enabled": True,
        "rate": 180,
        "volume": 1.0,
        "language": "ru",
    },
}


class ProfileValidationError(ValueError):
    """Ошибка валидации профиля."""


def default_profile() -> dict[str, Any]:
    profile = copy.deepcopy(DEFAULTS)
    profile.update({
        "name": "default",
        "version": 1,
        "joints": [],
        "visibility_threshold": 0.6,
        "smoothing_alpha": 0.5,
    })
    return profile


def load_profile(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise ProfileValidationError(f"Файл профиля не найден: {path}")
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)

    except json.JSONDecodeError as exc:
        raise ProfileValidationError(f"Некорректный JSON: {exc}") from exc

    return validate_profile(data)


def validate_profile(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ProfileValidationError("Корень профиля должен быть объектом JSON.")

    errors: list[str] = []
    result = copy.deepcopy(DEFAULTS)
    result.update(data)

    for field_name, rules in PROFILE_SCHEMA.items():
        value = result.get(field_name)
        required = rules.get("required", False)

        if value is None:
            if required:
                errors.append(f"Отсутствует обязательное поле '{field_name}'.")
            continue

        expected_type = rules["type"]
        if not isinstance(value, expected_type):
            errors.append(
                f"Поле '{field_name}': ожидается {expected_type.__name__}, "
                f"получено {type(value).__name__}."
            )
            continue

        if expected_type in (int, float):
            min_val = rules.get("min")
            max_val = rules.get("max")
            if min_val is not None and value < min_val:
                errors.append(f"Поле '{field_name}': значение {value} меньше {min_val}.")
            if max_val is not None and value > max_val:
                errors.append(f"Поле '{field_name}': значение {value} больше {max_val}.")

        if expected_type is list and "item_type" in rules:
            item_type = rules["item_type"]
            for idx, item in enumerate(value):
                if not isinstance(item, item_type):
                    errors.append(
                        f"Поле '{field_name}[{idx}]': ожидается "
                        f"{item_type.__name__}, получено {type(item).__name__}."
                    )

        if expected_type is dict and "value_type" in rules:
            value_type = rules["value_type"]
            for key, val in value.items():
                if not isinstance(val, value_type):
                    errors.append(
                        f"Поле '{field_name}.{key}': ожидается {value_type}, "
                        f"получено {type(val).__name__}."
                    )

    _validate_repetitions(result.get("repetitions"), errors)
    _validate_feedback(result.get("feedback"), errors)
    _validate_audio(result.get("audio"), errors)

    if errors:
        raise ProfileValidationError(
            "Профиль содержит ошибки:\n" + "\n".join(f"  • {e}" for e in errors)
        )

    return result


def _validate_repetitions(value, errors: list[str]):
    if value is None:
        return
    if not isinstance(value, dict):
        errors.append("Поле 'repetitions' должно быть объектом.")
        return

    for key, min_value in (
        ("target_reps", 1),
        ("target_sets", 1),
        ("announce_every", 1),
    ):
        v = value.get(key)
        if v is None:
            continue
        if not isinstance(v, int) or isinstance(v, bool):
            errors.append(f"Поле 'repetitions.{key}': ожидается int.")
        elif v < min_value:
            errors.append(f"Поле 'repetitions.{key}': значение должно быть >= {min_value}.")

    v = value.get("count_partial")
    if v is not None and not isinstance(v, bool):
        errors.append("Поле 'repetitions.count_partial': ожидается bool.")


def _validate_feedback(value, errors: list[str]):
    if value is None:
        return
    if not isinstance(value, dict):
        errors.append("Поле 'feedback' должно быть объектом.")
        return

    ranges = {
        "min_depth_angle": (0.0, 180.0),
        "max_torso_lean": (0.0, 90.0),
        "knee_tracking_threshold": (0.0, 1.0),
    }
    for key, (min_value, max_value) in ranges.items():
        v = value.get(key)
        if v is None:
            continue
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            errors.append(f"Поле 'feedback.{key}': ожидается число.")
        elif not (min_value <= float(v) <= max_value):
            errors.append(
                f"Поле 'feedback.{key}': значение должно быть в диапазоне "
                f"{min_value}..{max_value}."
            )


def _validate_audio(value, errors: list[str]):
    if value is None:
        return
    if not isinstance(value, dict):
        errors.append("Поле 'audio' должно быть объектом.")
        return

    if "enabled" in value and not isinstance(value["enabled"], bool):
        errors.append("Поле 'audio.enabled': ожидается bool.")

    if "rate" in value:
        rate = value["rate"]
        if not isinstance(rate, int) or isinstance(rate, bool):
            errors.append("Поле 'audio.rate': ожидается int.")
        elif not (50 <= rate <= 300):
            errors.append("Поле 'audio.rate': значение должно быть 50..300.")

    if "volume" in value:
        volume = value["volume"]
        if not isinstance(volume, (int, float)) or isinstance(volume, bool):
            errors.append("Поле 'audio.volume': ожидается число.")
        elif not (0.0 <= float(volume) <= 1.0):
            errors.append("Поле 'audio.volume': значение должно быть 0.0..1.0.")

    if "language" in value and not isinstance(value["language"], str):
        errors.append("Поле 'audio.language': ожидается str.")