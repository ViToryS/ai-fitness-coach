from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.core.camera_utils import get_available_cameras
from src.ui_redesign.dialogs.camera_preview import CameraPreview
from src.ui_redesign.help_content import CAMERA_STEPS, WARNING_TEXT
from src.ui_redesign.widgets.combo_box import ComboBox
from src.ui_redesign.widgets.video_widget import VideoWidget


class FirstRunWizard(QDialog):

    def __init__(self, saved_camera=0, parent=None):
        super().__init__(parent)
        self.saved_camera = saved_camera
        self.preview = None
        self.setWindowTitle("Первый запуск")
        self.setModal(True)
        self.setMinimumSize(640, 560)
        self.setStyleSheet("QDialog { background-color: #15162F; }")

        self.title = QLabel()
        self.title.setStyleSheet("font-size: 18pt; font-weight: 800;")
        self.pages = QStackedWidget()
        self.pages.addWidget(self._warning_page())
        self.pages.addWidget(self._camera_page())
        self.pages.addWidget(self._instruction_page())

        self.back_button = QPushButton("Назад")
        self.back_button.clicked.connect(lambda: self._go(-1))
        self.next_button = QPushButton()
        self.next_button.setObjectName("PrimaryButton")
        self.next_button.clicked.connect(lambda: self._go(1))
        buttons = QHBoxLayout()
        buttons.addWidget(self.back_button)
        buttons.addStretch()
        buttons.addWidget(self.next_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(16)
        layout.addWidget(self.title)
        layout.addWidget(self.pages, 1)
        layout.addLayout(buttons)

        self.finished.connect(lambda _: self._stop_preview())
        self._show_page(0)

    @staticmethod
    def _text(text):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet("font-size: 12pt;")
        return label

    def _warning_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(self._text(WARNING_TEXT))
        layout.addStretch()
        return page

    def _camera_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.camera_combo = ComboBox()
        self.camera_combo.currentIndexChanged.connect(self._start_preview)
        refresh = QPushButton("Обновить список")
        refresh.clicked.connect(self._load_cameras)
        row = QHBoxLayout()
        row.addWidget(self.camera_combo)
        row.addWidget(refresh)
        row.addStretch()
        self.preview_widget = VideoWidget()
        self.indicator = QLabel()
        self.indicator.setStyleSheet("color: #FF8298; font-weight: 700;")
        layout.addLayout(row)
        layout.addWidget(self.preview_widget, 1)
        layout.addWidget(self.indicator)
        return page

    def _instruction_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        for step in CAMERA_STEPS:
            layout.addWidget(self._text(f"•  {step}"))

        layout.addStretch()
        return page

    def _go(self, step):
        index = self.pages.currentIndex() + step

        if index >= self.pages.count():
            self.accept()
            return

        self._show_page(max(index, 0))

    def _show_page(self, index):
        self._stop_preview()
        self.pages.setCurrentIndex(index)
        self.title.setText(
            ("Важно знать", "Выберите камеру", "Как поставить камеру")[index]
        )
        self.back_button.setVisible(index > 0)
        self.next_button.setText(
            "Начать работу" if index == self.pages.count() - 1 else "Далее"
        )

        if index == 1:
            self.preview_widget.clear("Ищу камеры…")
            self.repaint()
            self._load_cameras()

    def _load_cameras(self):
        self._stop_preview()

        try:
            cameras = get_available_cameras()
        except Exception:
            cameras = []

        self.camera_combo.blockSignals(True)
        self.camera_combo.clear()

        for camera in cameras:
            if camera["status"] == "available":
                self.camera_combo.addItem(
                    f"Камера {camera['index']}", camera["index"]
                )

        saved = self.camera_combo.findData(self.saved_camera)

        if saved >= 0:
            self.camera_combo.setCurrentIndex(saved)

        self.camera_combo.blockSignals(False)
        self._start_preview()

    def _start_preview(self, *_):
        self._stop_preview()
        index = self.camera_combo.currentData()

        if index is None:
            self.preview_widget.clear(
                "Камера не найдена. Подключите её или продолжите и выберите "
                "позже."
            )
            return

        self.saved_camera = index
        self.preview_widget.clear("Открываю камеру…")
        self.indicator.setText("● Камера включена")
        self.preview = CameraPreview(index, self)
        self.preview.frame_ready.connect(
            self.preview_widget.set_frame,
            Qt.ConnectionType.QueuedConnection,
        )
        self.preview.failed.connect(
            lambda: self.preview_widget.clear("Не удалось открыть камеру.")
        )
        self.preview.start()

    def _stop_preview(self):
        if self.preview is not None:
            self.preview.frame_ready.disconnect()
            self.preview.stop()
            self.preview = None

        if hasattr(self, "indicator"):
            self.indicator.clear()

    def selected_camera(self):
        return self.camera_combo.currentData()
