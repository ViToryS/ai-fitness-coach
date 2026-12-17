
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout


class VideoWidget(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.setObjectName("VideoWidget")
        self.setStyleSheet("""
            QFrame#VideoWidget {
                background-color: #080A0B;
                border: 1px solid #292D31;
                border-radius: 12px;
            }
        """)

        self.video_label = QLabel()
        self.video_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_label.setMinimumSize(320, 320)
        self.video_label.setStyleSheet("""
            QLabel {
                background-color: transparent;
                color: #737B80;
                border: none;
                font-size: 11pt;
            }
        """)
        self.video_label.setText("Видео не запущено")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.video_label)

        self.current_pixmap = None

    def set_frame(self, frame):
        if frame is None:
            return

        height, width, channels = frame.shape

        if channels == 3:
            image = QImage(
                frame.data,
                width,
                height,
                frame.strides[0],
                QImage.Format.Format_BGR888
            )
        elif channels == 4:
            image = QImage(
                frame.data,
                width,
                height,
                frame.strides[0],
                QImage.Format.Format_BGRA8888
            )
        else:
            return

        self.current_pixmap = QPixmap.fromImage(image.copy())
        self._update_pixmap()

    def _update_pixmap(self):
        if self.current_pixmap is None:
            return

        scaled_pixmap = self.current_pixmap.scaled(
            self.video_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )

        self.video_label.setPixmap(scaled_pixmap)

    def clear(self, message="Видео не запущено"):
        self.current_pixmap = None
        self.video_label.clear()
        self.video_label.setText(message)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_pixmap()
