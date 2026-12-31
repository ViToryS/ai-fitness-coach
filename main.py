
import os
import warnings

os.environ["OPENCV_LOG_LEVEL"] = "SILENT"
os.environ["OPENCV_VIDEOIO_DEBUG"] = "0"
os.environ["OPENCV_VIDEOIO_PRIORITY_MSMF"] = "1"
os.environ["OPENCV_VIDEOIO_PRIORITY_DSHOW"] = "1"
os.environ["GLOG_minloglevel"] = "2"
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["ABSL_MIN_LOG_LEVEL"] = "2"

warnings.filterwarnings(
    "ignore",
    message=".*SymbolDatabase\\.GetPrototype\\(\\).*",
)
warnings.filterwarnings(
    "ignore",
    category=UserWarning,
    module="google\\.protobuf.*",
)

import sys

import cv2
from PySide6.QtWidgets import QApplication

try:
    cv2.utils.logging.setLogLevel(
        cv2.utils.logging.LOG_LEVEL_SILENT
    )
except Exception:
    pass

from src.infra.app_logging import (
    configure_logging,
    get_logger,
    install_exception_hooks,
)
from src.ui_redesign.dialogs.error_notice import show_unexpected_error
from src.ui_redesign.main_window import MainWindow


if __name__ == "__main__":
    configure_logging()
    install_exception_hooks(show_unexpected_error)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.showMaximized()
    window.show_first_run_if_needed()
    code = app.exec()
    get_logger("app").info("Приложение закрыто")
    sys.exit(code)
