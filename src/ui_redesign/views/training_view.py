from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.ui_redesign.widgets.diagnostics_panel import DiagnosticsPanel
from src.ui_redesign.widgets.metric_card import MetricCard
from src.ui_redesign.widgets.video_widget import VideoWidget


class TrainingView(QWidget):
    source_mode_changed = Signal(str)
    exercise_changed = Signal(str)
    video_file_requested = Signal()
    camera_refresh_requested = Signal()
    start_requested = Signal()
    pause_requested = Signal()
    stop_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TrainingView")

        self.source_combo = QComboBox()
        self.source_combo.addItem("Камера", "camera")
        self.source_combo.addItem("Видеофайл", "video")
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)

        self.exercise_combo = QComboBox()
        self.exercise_combo.addItem("Приседания", "squat")
        self.exercise_combo.addItem("Отжимания", "push_up")
        self.exercise_combo.addItem("Планка на предплечьях", "plank")
        self.exercise_combo.addItem("Выпады", "lunge")
        self.exercise_combo.addItem("Ягодичный мостик", "glute_bridge")
        self.exercise_combo.currentIndexChanged.connect(self._on_exercise_changed)

        self.camera_combo = QComboBox()
        self.camera_combo.setMinimumWidth(190)
        self.refresh_cameras_button = QPushButton("Обновить")
        self.refresh_cameras_button.clicked.connect(self.camera_refresh_requested.emit)
        self.video_file_button = QPushButton("Выбрать видео")
        self.video_file_button.clicked.connect(self.video_file_requested.emit)

        self.video_file_label = QLabel("Файл не выбран")
        self.video_file_label.setStyleSheet("color: #737B80;")
        self.video_file_label.setWordWrap(True)

        self.video_widget = VideoWidget()
        self.video_widget.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )

        self.repetitions_card = MetricCard(
            title="ПОВТОРЕНИЯ",
            value="0",
            description="Засчитано за подход",
            accent=True,
        )
        self.phase_card = MetricCard(
            title="ТЕКУЩАЯ ФАЗА",
            value="Ожидание",
            description="Фаза движения",
        )
        self.phase_card.value_label.setStyleSheet(
            "color: #F1F3F4; font-size: 14pt; font-weight: 700;"
        )
        self.error_card = MetricCard(
            title="ТЕХНИКА",
            value="—",
            description="Замечания по выполнению",
        )
        self.error_card.value_label.setWordWrap(True)
        self.error_card.setMinimumHeight(120)
        for card in (
            self.repetitions_card,
            self.phase_card,
            self.error_card,
        ):
            card.layout().setContentsMargins(14, 10, 14, 10)
            card.layout().setSpacing(4)
        self.set_errors([])

        self.status_label = QLabel("Готово к тренировке")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            "color: #9AA3A9; font-size: 9pt;"
        )

        self.start_button = QPushButton("Начать")
        self.start_button.setObjectName("PrimaryButton")
        self.start_button.clicked.connect(self.start_requested.emit)
        self.pause_button = QPushButton("Пауза")
        self.pause_button.setEnabled(False)
        self.pause_button.clicked.connect(self.pause_requested.emit)
        self.stop_button = QPushButton("Завершить")
        self.stop_button.setObjectName("DangerButton")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_requested.emit)

        self.diagnostics_panel = DiagnosticsPanel()
        self.diagnostics_panel.setMinimumHeight(100)
        self.diagnostics_panel.setMaximumHeight(210)
        self._build_layout()
        self._on_source_changed(self.source_combo.currentIndex())

    def _build_layout(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(28, 24, 28, 20)
        root_layout.setSpacing(18)

        header_layout = QHBoxLayout()
        title_label = QLabel("Тренировка")
        title_label.setStyleSheet(
            "color: #F1F3F4; font-size: 22pt; font-weight: 700;"
        )
        subtitle_label = QLabel("Контроль техники выполнения упражнений")
        subtitle_label.setStyleSheet("color: #737B80; font-size: 9pt;")
        title_layout = QVBoxLayout()
        title_layout.setSpacing(3)
        title_layout.addWidget(title_label)
        title_layout.addWidget(subtitle_label)
        header_layout.addLayout(title_layout)
        header_layout.addStretch()
        header_layout.addWidget(self.status_label)
        root_layout.addLayout(header_layout)

        content_layout = QHBoxLayout()
        content_layout.setSpacing(20)
        left_layout = QVBoxLayout()
        left_layout.setSpacing(12)
        source_layout = QHBoxLayout()
        source_layout.setSpacing(10)
        source_label = QLabel("Источник")
        source_label.setStyleSheet("color: #9AA3A9;")
        exercise_label = QLabel("Упражнение")
        exercise_label.setStyleSheet("color: #9AA3A9;")
        source_layout.addWidget(source_label)
        source_layout.addWidget(self.source_combo)
        source_layout.addSpacing(8)
        source_layout.addWidget(exercise_label)
        source_layout.addWidget(self.exercise_combo)
        source_layout.addStretch()
        left_layout.addLayout(source_layout)

        source_options_layout = QHBoxLayout()
        source_options_layout.setSpacing(8)
        source_options_layout.addWidget(self.camera_combo)
        source_options_layout.addWidget(self.refresh_cameras_button)
        source_options_layout.addWidget(self.video_file_button)
        source_options_layout.addWidget(self.video_file_label, 1)
        source_options_layout.addStretch()
        left_layout.addLayout(source_options_layout)
        left_layout.addWidget(self.video_widget, 1)

        right_layout = QVBoxLayout()
        right_layout.setSpacing(14)
        metrics_title = QLabel("ПОКАЗАТЕЛИ ПОДХОДА")
        metrics_title.setStyleSheet(
            "color: #737B80; font-size: 8pt; font-weight: 700; letter-spacing: 1px;"
        )
        right_layout.addWidget(metrics_title)
        metrics_layout = QHBoxLayout()
        metrics_layout.setSpacing(10)
        metrics_layout.addWidget(self.repetitions_card, 1)
        metrics_layout.addWidget(self.phase_card, 1)
        right_layout.addLayout(metrics_layout)
        right_layout.addWidget(self.error_card)
        controls_title = QLabel("УПРАВЛЕНИЕ")
        controls_title.setStyleSheet(
            "color: #737B80; font-size: 8pt; font-weight: 700; letter-spacing: 1px;"
        )
        right_layout.addSpacing(8)
        right_layout.addWidget(controls_title)
        right_layout.addWidget(self.start_button)
        session_buttons_layout = QHBoxLayout()
        session_buttons_layout.setSpacing(10)
        session_buttons_layout.addWidget(self.pause_button)
        session_buttons_layout.addWidget(self.stop_button)
        right_layout.addLayout(session_buttons_layout)
        right_layout.addStretch()

        content_layout.addLayout(left_layout, 3)
        content_layout.addLayout(right_layout, 2)
        root_layout.addLayout(content_layout, 1)
        root_layout.addWidget(self.diagnostics_panel)

    def _on_source_changed(self, index):
        source_mode = self.source_combo.itemData(index)
        is_camera = source_mode == "camera"
        is_video = source_mode == "video"
        self.camera_combo.setVisible(is_camera)
        self.refresh_cameras_button.setVisible(is_camera)
        self.video_file_button.setVisible(is_video)
        self.video_file_label.setVisible(is_video)
        self.source_mode_changed.emit(source_mode)

    def _on_exercise_changed(self, index):
        exercise = self.exercise_combo.itemData(index)
        if exercise:
            self.exercise_changed.emit(exercise)

    def set_exercise_mode(self, exercise_code):
        if exercise_code == "plank":
            self.repetitions_card.set_title("ВРЕМЯ УДЕРЖАНИЯ")
            self.set_hold_time("00:00", "00:00")
        else:
            self.repetitions_card.set_title("ПОВТОРЕНИЯ")
            self.repetitions_card.set_value("0")
            self.repetitions_card.set_description("Засчитано за подход")

    def set_camera_options(self, cameras, selected_index=0):
        self.camera_combo.clear()
        if not cameras:
            self.camera_combo.addItem("Камеры не найдены", -1)
            return
        selected_combo_index = -1
        for camera in cameras:
            camera_index = camera["index"]
            status = camera["status"]
            title = (
                f"Камера {camera_index} (доступна)"
                if status == "available"
                else f"Камера {camera_index} (недоступна)"
            )
            self.camera_combo.addItem(title, camera_index)
            if camera_index == selected_index:
                selected_combo_index = self.camera_combo.count() - 1
        if selected_combo_index >= 0:
            self.camera_combo.setCurrentIndex(selected_combo_index)
        else:
            for index in range(self.camera_combo.count()):
                if cameras[index]["status"] == "available":
                    self.camera_combo.setCurrentIndex(index)
                    break

    def set_video_file(self, file_path):
        if file_path:
            self.video_file_label.setText(file_path)

    def set_repetitions(self, count):
        self.repetitions_card.set_value(count)

    def set_hold_time(self, total_time, correct_time):
        self.repetitions_card.set_value(total_time)
        self.repetitions_card.set_description(
            f"С правильной техникой: {correct_time}"
        )

    def set_phase(self, phase_name):
        self.phase_card.set_value(phase_name)

    def set_errors(self, messages):
        text = "\n".join(f"⚠ {message}" for message in messages)
        color = "#FF5C5C" if messages else "#C5F36A"
        self.error_card.set_value(text or "—")
        self.error_card.value_label.setStyleSheet(
            f"color: {color}; font-size: 12pt; font-weight: 700;"
        )

    def set_status(self, message):
        self.status_label.setText(message)

    def set_running(self, running):
        self.source_combo.setEnabled(not running)
        self.exercise_combo.setEnabled(not running)
        self.camera_combo.setEnabled(not running)
        self.refresh_cameras_button.setEnabled(not running)
        self.video_file_button.setEnabled(not running)
        self.start_button.setEnabled(not running)
        self.pause_button.setEnabled(running)
        self.stop_button.setEnabled(running)

    def set_start_enabled(self, enabled):
        self.start_button.setEnabled(enabled)

    def set_paused(self, paused):
        self.pause_button.setText("Продолжить" if paused else "Пауза")

    def add_diagnostic_message(self, message):
        self.diagnostics_panel.add_message(message)

    def clear_diagnostics(self):
        self.diagnostics_panel.clear()

    def set_frame(self, frame):
        self.video_widget.set_frame(frame)

    def clear_video(self, message="Видео не запущено"):
        self.video_widget.clear(message)
