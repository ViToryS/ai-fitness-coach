from PySide6.QtWidgets import QApplication, QMessageBox

from src.infra.app_logging import log_directory

_shown = False


def show_unexpected_error():
    global _shown

    if _shown or QApplication.instance() is None:
        return

    _shown = True

    try:
        QMessageBox.warning(
            QApplication.activeWindow(),
            "Что-то пошло не так",
            "Произошла непредвиденная ошибка. Если приложение ведёт себя "
            "странно, перезапустите его.\n\n"
            f"Подробности записаны в журнал: {log_directory()}",
        )
    finally:
        _shown = False
