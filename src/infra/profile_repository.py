
import json
from pathlib import Path

from src.infra.angle_ranges import RangeProfileAdapter
from src.infra.app_logging import get_logger


logger = get_logger("profiles")
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ProfileRepository:

    range_store = None

    @classmethod
    def use_range_store(cls, store):
        cls.range_store = store

    def load_metric_catalog(self) -> dict:
        paths = [
            PROJECT_ROOT / "config" / "metrics" / "metric_catalog.json",
            PROJECT_ROOT / "metric_catalog.json",
        ]

        return self._load_first_existing(paths)

    def load_exercise_profile(self, exercise_code: str) -> dict:
        paths = [
            PROJECT_ROOT / "config" / "exercises" / f"{exercise_code}_profile.json",
            PROJECT_ROOT / f"{exercise_code}_profile.json",
        ]

        profile = self._load_first_existing(paths)
        overrides = (
            self.range_store.load_ranges(exercise_code)
            if self.range_store is not None
            else {}
        )
        return RangeProfileAdapter().apply(exercise_code, profile, overrides)

    def angle_ranges(self, exercise_code: str) -> list:
        return RangeProfileAdapter().ranges(
            exercise_code,
            self.load_exercise_profile(exercise_code),
        )

    def save_angle_range(self, exercise_code, key, minimum, maximum) -> str:
        item = next(
            item
            for item in self.angle_ranges(exercise_code)
            if item.key == key
        )
        error = RangeProfileAdapter.validate(
            (item.lower_limit, item.upper_limit),
            minimum,
            maximum,
        )

        if not error:
            if self.range_store is None:
                return "база данных недоступна, значение не сохранено"

            self.range_store.save_range(exercise_code, key, minimum, maximum)
            logger.info(
                "Диапазон изменён: %s, %s = %s..%s",
                exercise_code,
                key,
                minimum,
                maximum,
            )

        return error

    def reset_angle_ranges(self, exercise_code: str):
        if self.range_store is not None:
            self.range_store.delete_ranges(exercise_code)
            logger.info("Диапазоны сброшены: %s", exercise_code)

    @staticmethod
    def _load_first_existing(paths: list[Path]) -> dict:
        for path in paths:
            if path.exists():
                with path.open("r", encoding="utf-8") as file:
                    return json.load(file)

        expected_paths = "\n".join(
            f"  - {path}" for path in paths
        )

        raise FileNotFoundError(
            "Файл конфигурации не найден. Проверены пути:\n"
            f"{expected_paths}"
        )
