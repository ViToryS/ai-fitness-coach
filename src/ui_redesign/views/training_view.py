from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.ui_redesign.widgets.combo_box import ComboBox
from src.ui_redesign.widgets.metric_card import MetricCard
from src.ui_redesign.widgets.repetition_card import RepetitionCard
from src.ui_redesign.widgets.text_fit import fit_text_height
from src.ui_redesign.widgets.video_widget import VideoWidget


class TrainingView(QWidget):
    source_mode_changed = Signal(str)
    exercise_changed = Signal(str)
    video_file_requested = Signal()
    camera_refresh_requested = Signal()
    start_requested = Signal()
    pause_requested = Signal()
    stop_requested = Signal()
    skip_check_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TrainingView")

        self.source_combo = ComboBox()
        self.source_combo.addItem("Камера", "camera")
        self.source_combo.addItem("Видеофайл", "video")
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)

        self.exercise_combo = ComboBox()
        self.exercise_combo.addItem("Приседания", "squat")
        self.exercise_combo.addItem("Отжимания", "push_up")
        self.exercise_combo.addItem("Планка на предплечьях", "plank")
        self.exercise_combo.addItem("Выпады", "lunge")
        self.exercise_combo.addItem("Ягодичный мостик", "glute_bridge")
        self.exercise_combo.currentIndexChanged.connect(self._on_exercise_changed)

        self.camera_combo = ComboBox()
        self.camera_combo.setMinimumWidth(190)
        self.refresh_cameras_button = QPushButton("Обновить")
        self.refresh_cameras_button.clicked.connect(self.camera_refresh_requested.emit)
        self.video_file_button = QPushButton("Выбрать видео")
        self.video_file_button.clicked.connect(self.video_file_requested.emit)

        self.video_file_label = QLabel("Файл не выбран")
        self.video_file_label.setObjectName("Muted")
        self.video_file_label.setWordWrap(True)

        self.video_widget = VideoWidget()
        self.video_widget.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )

        self.repetitions_card = RepetitionCard(
            title="ПОВТОРЕНИЯ",
            value="0",
            description="Засчитано за подход",
        )
        self.phase_card = MetricCard(
            title="ТЕКУЩАЯ ФАЗА",
            value="Ожидание",
            description="Фаза движения",
        )
        self.phase_card.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Maximum,
        )
        self.phase_card.layout().setContentsMargins(16, 10, 16, 10)
        self.phase_card.layout().setSpacing(2)
        self.phase_card.value_label.setStyleSheet(
            "color: #F4F3FF; font-size: 15pt; font-weight: 800;"
        )

        self.error_banner = QLabel()
        self.error_banner.setWordWrap(True)
        self.error_banner.setMinimumHeight(64)
        self.set_errors([])
        self.video_widget.add_footer(self.error_banner)

        self.skip_check_button = QPushButton("Всё равно начать")
        self.skip_check_button.setVisible(False)
        self.skip_check_button.clicked.connect(self.skip_check_requested.emit)
        self.video_widget.add_footer(self.skip_check_button)

        self.status_label = QLabel("Готово к тренировке")
        self.status_label.setObjectName("StatusPill")
        self.status_label.setWordWrap(True)
        self.status_label.setFixedWidth(420)
        self.status_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        self.notice_label = QLabel()
        self.notice_label.setWordWrap(True)
        self.notice_label.setStyleSheet("color: #FFD166;")
        self.notice_label.setVisible(False)

        self.start_button = QPushButton("Начать")
        self.start_button.setObjectName("PrimaryButton")
        self.start_button.clicked.connect(self.start_requested.emit)
        self.pause_button = QPushButton("Пауза")
        self.pause_button.setObjectName("SessionButton")
        self.pause_button.setEnabled(False)
        self.pause_button.clicked.connect(self.pause_requested.emit)
        self.stop_button = QPushButton("Завершить")
        self.stop_button.setObjectName("DangerButton")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_requested.emit)

        for widget in (
            self.source_combo,
            self.exercise_combo,
            self.camera_combo,
            self.refresh_cameras_button,
            self.video_file_button,
            self.skip_check_button,
            self.start_button,
            self.pause_button,
            self.stop_button,
        ):
            widget.setFocusPolicy(Qt.FocusPolicy.TabFocus)

        self.start_button.setFixedWidth(170)
        self.pause_button.setFixedWidth(128)
        self.stop_button.setFixedWidth(128)
        self.exercise_combo.setObjectName("ExerciseCombo")
        self._build_layout()
        self._on_source_changed(self.source_combo.currentIndex())

    def _build_layout(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(24, 18, 24, 18)
        root_layout.setSpacing(12)

        header_layout = QHBoxLayout()
        title_label = QLabel("Тренировка")
        title_label.setObjectName("PageTitle")
        subtitle_label = QLabel("Контроль техники выполнения упражнений")
        subtitle_label.setObjectName("Muted")
        title_layout = QVBoxLayout()
        title_layout.setSpacing(0)
        title_layout.addWidget(title_label)
        title_layout.addWidget(subtitle_label)
        header_layout.addLayout(title_layout)
        header_layout.addStretch()
        header_layout.addWidget(self.status_label)
        root_layout.addLayout(header_layout)

        toolbar_layout = QHBoxLayout()
        toolbar_layout.setSpacing(8)
        toolbar_layout.addWidget(self.source_combo)
        toolbar_layout.addWidget(self.camera_combo)
        toolbar_layout.addWidget(self.refresh_cameras_button)
        toolbar_layout.addWidget(self.video_file_button)
        toolbar_layout.addWidget(self.video_file_label, 1)
        toolbar_layout.addStretch()
        toolbar_layout.addWidget(self.exercise_combo)
        root_layout.addLayout(toolbar_layout)
        root_layout.addWidget(self.notice_label)

        content_layout = QHBoxLayout()
        content_layout.setSpacing(16)
        content_layout.addWidget(self.video_widget, 1)

        right_panel = QWidget()
        right_panel.setFixedWidth(270)
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(12)
        right_layout.addWidget(self.repetitions_card)
        right_layout.addWidget(self.phase_card)
        right_layout.addStretch()
        right_layout.addWidget(
            self.start_button, 0, Qt.AlignmentFlag.AlignHCenter
        )
        session_buttons_layout = QHBoxLayout()
        session_buttons_layout.setSpacing(10)
        session_buttons_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        session_buttons_layout.addWidget(self.pause_button)
        session_buttons_layout.addWidget(self.stop_button)
        right_layout.addLayout(session_buttons_layout)

        content_layout.addWidget(right_panel)
        root_layout.addLayout(content_layout, 1)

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

    def set_repetition_score(self, score, label):
        self.repetitions_card.set_description(
            f"Оценка повторения: {score} ({label})"
        )

    def set_conditions(self, issues, blocking):
        self.skip_check_button.setVisible(blocking)

        if not issues:
            self.set_errors([])
            return

        self.error_banner.setText("\n".join(f"⚠ {item}" for item in issues))
        self.error_banner.setStyleSheet(
            "color: #FFD166; background-color: #1B1C3A; "
            "border: 1px solid #FFD166; border-radius: 16px; "
            "padding: 8px 16px; font-size: 11pt; font-weight: 700;"
        )

    def set_summary(self, text, color=None):
        if text is None:
            self.set_errors([])
            return
        self.error_banner.setText(text)
        self.error_banner.setStyleSheet(
            f"color: #F4F3FF; background-color: #1B1C3A; "
            f"border: 2px solid {color or '#34356A'}; border-radius: 16px; "
            f"padding: 8px 16px; font-size: 11pt; font-weight: 700;"
        )

    def set_hold_time(self, total_time, correct_time):
        self.repetitions_card.set_value(total_time)
        self.repetitions_card.set_description(
            f"С правильной техникой: {correct_time}"
        )

    def set_phase(self, phase_name):
        self.phase_card.set_value(phase_name)

    def set_errors(self, messages):
        if messages:
            text = "\n".join(f"⚠ {message}" for message in messages)
            colors = ("#FF8298", "#3A1430", "#FF4F6D")
            size = "13pt"
        else:
            text = "Техника: замечаний нет"
            colors = ("#A5A3CF", "#1B1C3A", "#34356A")
            size = "11pt"

        self.error_banner.setText(text)
        self.error_banner.setStyleSheet(
            f"color: {colors[0]}; background-color: {colors[1]}; "
            f"border: 1px solid {colors[2]}; border-radius: 16px; "
            f"padding: 8px 16px; font-size: {size}; font-weight: 700;"
        )

    def set_status(self, message):
        self.status_label.setText(message)
        self.status_label.ensurePolished()
        fit_text_height(self.status_label, self.status_label.width())

    def show_notice(self, message):
        self.notice_label.setText(message)
        self.notice_label.setVisible(bool(message))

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

    def set_frame(self, frame):
        self.video_widget.set_frame(frame)

    def clear_video(self, message="Видео не запущено"):
        self.video_widget.clear(message)
