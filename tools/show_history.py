import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.infra.database import Database


def main():
    database = Database()
    print(f"Файл базы данных: {database.path}")
    sessions = database.recent_sessions()

    if not sessions:
        print("Записей пока нет.")
        return

    for item in sessions:
        print(
            f"тренировка №{item['workout_id']} от {item['started_at']} | "
            f"{item['exercise']}, подход {item['set_no']} | "
            f"засчитано: {item['rep_count']} из {item['performed_count']} | "
            f"с ошибками: {item['reps_with_errors']} | "
            f"удержание: {item['hold_sec']:.0f} с "
            f"(правильно {item['correct_hold_sec']:.0f} с) | "
            f"ошибки: {item['errors'] or 'нет'}"
        )


if __name__ == "__main__":
    main()
