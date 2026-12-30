import logging
import os
import platform
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_NAME = "ai_trainer"
LOG_FILE_NAME = "ai_trainer.log"
MAX_FILE_BYTES = 5 * 1024 * 1024
BACKUP_COUNT = 4


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"{LOGGER_NAME}.{name}")


def log_directory() -> Path:
    base = os.environ.get("APPDATA")

    if base:
        return Path(base) / "AITrainer" / "logs"

    return Path.home() / ".ai_trainer" / "logs"


class PrivacyFormatter(logging.Formatter):

    def format(self, record):
        text = super().format(record)
        home = str(Path.home())

        for variant in {home, home.replace("\\", "/")}:
            if len(variant) > 3:
                text = text.replace(variant, "~")

        return text


def configure_logging(directory=None) -> Path | None:
    logger = logging.getLogger(LOGGER_NAME)

    if logger.handlers:
        return None

    logger.setLevel(logging.INFO)
    logger.propagate = False
    folder = Path(directory) if directory else log_directory()

    try:
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            folder / LOG_FILE_NAME,
            maxBytes=MAX_FILE_BYTES,
            backupCount=BACKUP_COUNT,
            encoding="utf-8",
        )
    except OSError:
        logger.addHandler(logging.NullHandler())
        return None

    handler.setFormatter(
        PrivacyFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(handler)
    logger.info(
        "Запуск приложения: Python %s, %s %s",
        platform.python_version(),
        platform.system(),
        platform.release(),
    )
    return folder / LOG_FILE_NAME


def install_exception_hooks(notify=None):
    logger = get_logger("crash")

    def handle(exc_type, value, traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, value, traceback)
            return

        logger.critical(
            "Необработанное исключение",
            exc_info=(exc_type, value, traceback),
        )

        if notify and threading.current_thread() is threading.main_thread():
            notify()

    sys.excepthook = handle
    threading.excepthook = lambda args: handle(
        args.exc_type, args.exc_value, args.exc_traceback
    )
