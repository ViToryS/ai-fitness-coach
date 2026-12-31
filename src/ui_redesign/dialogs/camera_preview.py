import platform
import threading

import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal

from src.infra.app_logging import get_logger

logger = get_logger("camera_preview")


class CameraPreview(QThread):
    frame_ready = Signal(np.ndarray)
    failed = Signal()

    def __init__(self, camera_index, parent=None):
        super().__init__(parent)
        self.camera_index = camera_index
        self._stop_event = threading.Event()

    def run(self):
        backend = (
            cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
        )
        capture = None

        try:
            capture = cv2.VideoCapture(self.camera_index, backend)

            if not capture.isOpened():
                self.failed.emit()
                return

            while not self._stop_event.is_set():
                ok, frame = capture.read()

                if ok and frame is not None:
                    self.frame_ready.emit(frame)

                self._stop_event.wait(0.04)
        except Exception:
            logger.exception("Ошибка предпросмотра камеры")
            self.failed.emit()
        finally:
            if capture is not None:
                capture.release()

    def stop(self):
        self._stop_event.set()
        self.wait()
