
import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ProfileRepository:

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

        return self._load_first_existing(paths)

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
