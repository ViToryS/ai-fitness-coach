from src.infra.app_logging import get_logger

logger = get_logger("settings")

DEFAULTS = {
    "sound_enabled": True,
    "volume": 70,
    "signal_interval_sec": 2.0,
    "reminder_interval_sec": 6.0,
    "count_voice_mode": "off",
    "count_voice_step": 5,
    "count_reps_with_errors": True,
    "confirmation_sec": 0.3,
    "sidebar_collapsed": False,
    "auto_finish_sec": 15,
    "first_run_completed": False,
}

LIMITS = {
    "volume": (0, 100),
    "signal_interval_sec": (1.0, 10.0),
    "reminder_interval_sec": (0.0, 30.0),
    "count_voice_step": (2, 20),
    "confirmation_sec": (0.1, 1.0),
    "auto_finish_sec": (5, 60),
}

VOICE_MODES = ("off", "every", "every_n")


class AppSettings:

    def __init__(self, database=None):
        self.database = database
        self._values = dict(DEFAULTS)

        if database is None:
            return

        for key, value in database.load_settings().items():
            if key in DEFAULTS and self._is_valid(key, value):
                self._values[key] = value

    def __getitem__(self, key):
        return self._values[key]

    def as_dict(self) -> dict:
        return dict(self._values)

    def set(self, key, value):
        if key not in DEFAULTS or not self._is_valid(key, value):
            raise ValueError(f"Недопустимое значение настройки {key}: {value}")

        if self.database is not None:
            self.database.save_settings({key: value})

        self._values[key] = value
        logger.info("Настройка изменена: %s = %s", key, value)

    @staticmethod
    def _is_valid(key, value):
        if isinstance(DEFAULTS[key], bool):
            return isinstance(value, bool)

        if key == "count_voice_mode":
            return value in VOICE_MODES

        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False

        low, high = LIMITS[key]
        return low <= value <= high
