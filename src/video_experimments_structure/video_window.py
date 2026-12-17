from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.camera_utils import get_available_cameras
from src.exercises.squat.squat_exercise import SquatExercise
from src.infra.config_manager import (
    load_camera_index,
    save_camera_index,
)
from src.ui.phase_panel import PhasePanel
from src.video_experimments_structure.video_manager import VideoManager


class VideoWindow(QMainWindow):
    """Единое окно анализа видеофайла и веб-камеры."""

    EXERCISES = {
        "squat": SquatExercise,
    }

    def __init__(self):
        super().__init__()

        self.setWindowTitle("AI-Тренер")
        self.resize(1000, 700)

        self.video_path = None
        self.video = None
        self.source_mode = "video"
        self.is_paused = False
        self.available_camera_indices = set()

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        layout = QVBoxLayout(central_widget)
        source_layout = QHBoxLayout()
        controls_layout = QHBoxLayout()

        self.source_combo = QComboBox()
        self.source_combo.addItem("Видео из файла", "video")
        self.source_combo.addItem("Веб-камера", "camera")

        self.exercise_combo = QComboBox()
        for code, exercise_factory in self.EXERCISES.items():
            exercise = exercise_factory()
            self.exercise_combo.addItem(exercise.name, code)

        source_layout.addWidget(QLabel("Источник:"))
        source_layout.addWidget(self.source_combo)
        source_layout.addWidget(QLabel("Упражнение:"))
        source_layout.addWidget(self.exercise_combo, stretch=1)

        self.btn_select = QPushButton("Выбрать видео")
        self.camera_combo = QComboBox()
        self.btn_refresh_cameras = QPushButton("Обновить камеры")

        self.btn_play = QPushButton("Воспроизвести")
        self.btn_pause = QPushButton("Пауза")
        self.btn_stop = QPushButton("Остановить")

        self.btn_pause.setEnabled(False)
        self.btn_stop.setEnabled(False)

        controls_layout.addWidget(self.btn_select)
        controls_layout.addWidget(self.camera_combo)
        controls_layout.addWidget(self.btn_refresh_cameras)
        controls_layout.addWidget(self.btn_play)
        controls_layout.addWidget(self.btn_pause)
        controls_layout.addWidget(self.btn_stop)

        layout.addLayout(source_layout)
        layout.addLayout(controls_layout)

        self.video_label = QLabel("Выберите видео для анализа")
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setMinimumSize(500, 350)
        self.video_label.setStyleSheet(
            "background-color: black; color: white;"
        )

        self.phase_panel = PhasePanel()

        video_layout = QHBoxLayout()
        video_layout.addWidget(self.video_label, stretch=1)
        video_layout.addWidget(self.phase_panel)

        layout.addLayout(video_layout, stretch=1)

        self.source_combo.currentIndexChanged.connect(
            self.on_source_mode_changed
        )
        self.btn_select.clicked.connect(self.select_video)
        self.btn_refresh_cameras.clicked.connect(
            self.populate_cameras
        )
        self.btn_play.clicked.connect(self.play_source)
        self.btn_pause.clicked.connect(self.pause_source)
        self.btn_stop.clicked.connect(self.stop_source)

        self.populate_cameras()
        self._update_controls()

    def on_source_mode_changed(self, _index: int):
        if self.video is not None and self.video.isRunning():
            self.stop_source()

        self.source_mode = self.source_combo.currentData()

        if self.source_mode == "camera":
            self.populate_cameras()
            self.video_label.setText(
                "Выберите веб-камеру и запустите анализ"
            )
        elif self.video_path is None:
            self.video_label.setText(
                "Выберите видео для анализа"
            )
        else:
            self.video_label.setText(
                f"Выбрано видео:\n{self.video_path}"
            )

        self.phase_panel.reset()
        self._update_controls()

    def select_video(self):
        if self.video is not None and self.video.isRunning():
            self.stop_source()

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите видео",
            "",
            "Видео (*.mp4 *.avi *.mov *.mkv *.wmv);;Все файлы (*)",
        )

        if not path:
            return

        self.video_path = path
        self.video_label.setText(f"Выбрано видео:\n{path}")
        self._update_controls()

    def populate_cameras(self):
        self.camera_combo.clear()
        self.available_camera_indices.clear()

        cameras = get_available_cameras()

        if not cameras:
            self.camera_combo.addItem(
                "Камеры не найдены",
                -1,
            )
            self._update_controls()
            return

        for camera in cameras:
            index = camera["index"]
            status = camera["status"]

            if status == "available":
                self.camera_combo.addItem(
                    f"Камера {index} (доступна)",
                    index,
                )
                self.available_camera_indices.add(index)
            else:
                self.camera_combo.addItem(
                    f"Камера {index} (занята или недоступна)",
                    index,
                )

        saved_index = load_camera_index()
        selected_index = self.camera_combo.findData(saved_index)

        if (
            selected_index >= 0
            and saved_index in self.available_camera_indices
        ):
            self.camera_combo.setCurrentIndex(selected_index)
        else:
            for index in range(self.camera_combo.count()):
                camera_index = self.camera_combo.itemData(index)
                if camera_index in self.available_camera_indices:
                    self.camera_combo.setCurrentIndex(index)
                    break

        self._update_controls()

    def play_source(self):
        if self.video is not None and self.video.isRunning():
            if self.is_paused:
                self.video.resume()
                self.is_paused = False
                self.btn_pause.setText("Пауза")
            self._update_controls()
            return

        camera_index = 0

        if self.source_mode == "video":
            if self.video_path is None:
                return
            source_name = Path(self.video_path).name
        else:
            selected_camera = self.camera_combo.currentData()

            if selected_camera not in self.available_camera_indices:
                self.video_label.setText(
                    "Выберите доступную камеру. "
                    "При необходимости нажмите «Обновить камеры»."
                )
                return

            camera_index = int(selected_camera)
            save_camera_index(camera_index)
            source_name = f"Камера {camera_index}"

        exercise_code = self.exercise_combo.currentData()
        exercise_factory = self.EXERCISES.get(exercise_code)

        if exercise_factory is None:
            self.video_label.setText(
                "Выбранное упражнение пока не поддерживается."
            )
            return

        exercise = exercise_factory()

        self.video = VideoManager(
            video_path=self.video_path,
            source_mode=self.source_mode,
            camera_index=camera_index,
            exercise=exercise,
        )

        self.phase_panel.begin_session(
            source_name,
            exercise.name,
        )

        self.video.frame_ready.connect(self.update_frame)
        self.video.error_occurred.connect(self.show_error)
        self.video.phase_ready.connect(self.phase_panel.set_phase)
        self.video.session_status_ready.connect(
            self.phase_panel.set_session_status
        )
        self.video.viewpoint_ready.connect(
            self.phase_panel.add_viewpoint
        )
        self.video.technique_error_ready.connect(
            self.phase_panel.set_technique_error
        )

        self.video.technique_error_cleared.connect(
            self.phase_panel.clear_technique_error
        )

        worker = self.video
        self.video.finished.connect(
            lambda worker=worker: self.on_source_finished(worker)
        )

        self.is_paused = False
        self.video.start()
        self._update_controls()

    def pause_source(self):
        if self.video is None or not self.video.isRunning():
            return

        if self.is_paused:
            self.video.resume()
            self.btn_pause.setText("Пауза")
        else:
            self.video.pause()
            self.btn_pause.setText("Продолжить")

        self.is_paused = not self.is_paused
        self._update_controls()

    def stop_source(self):
        worker = self.video
        self.video = None
        self.is_paused = False

        if worker is not None and worker.isRunning():
            worker.stop()

        self.video_label.clear()
        if self.source_mode == "camera":
            self.video_label.setText("Камера остановлена")
        else:
            self.video_label.setText("Воспроизведение остановлено")

        self.phase_panel.reset()
        self._update_controls()

    def on_source_finished(self, worker):
        if worker is not self.video:
            return

        self.is_paused = False

        if self.source_mode == "video":
            self.btn_play.setText("Повторить")
        else:
            self.btn_play.setText("Запустить камеру")

        self._update_controls()

    def update_frame(self, frame: np.ndarray):
        rgb_image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        height, width, channels = rgb_image.shape
        bytes_per_line = channels * width

        image = QImage(
            rgb_image.data,
            width,
            height,
            bytes_per_line,
            QImage.Format_RGB888,
        ).copy()

        pixmap = QPixmap.fromImage(image)

        self.video_label.setPixmap(
            pixmap.scaled(
                self.video_label.size(),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
        )

    def show_error(self, message: str):
        self.video_label.setText(f"ОШИБКА:\n{message}")

    def _update_controls(self):
        running = (
            self.video is not None
            and self.video.isRunning()
        )

        video_mode = self.source_mode == "video"
        camera_mode = self.source_mode == "camera"

        selected_camera = self.camera_combo.currentData()
        camera_available = (
            selected_camera in self.available_camera_indices
        )

        self.source_combo.setEnabled(not running)
        self.exercise_combo.setEnabled(not running)

        self.btn_select.setEnabled(
            not running and video_mode
        )
        self.camera_combo.setVisible(camera_mode)
        self.camera_combo.setEnabled(
            not running
            and camera_mode
            and bool(self.available_camera_indices)
        )
        self.btn_refresh_cameras.setVisible(camera_mode)
        self.btn_refresh_cameras.setEnabled(
            not running and camera_mode
        )

        can_start = (
            self.video_path is not None
            if video_mode
            else camera_available
        )

        self.btn_play.setEnabled(
            not running and can_start
        )
        if running and self.is_paused:
            self.btn_play.setText("Продолжить")
        elif video_mode:
            self.btn_play.setText("Воспроизвести")
        else:
            self.btn_play.setText("Запустить камеру")

        self.btn_pause.setEnabled(running)
        self.btn_pause.setText(
            "Продолжить" if self.is_paused else "Пауза"
        )
        self.btn_stop.setEnabled(running)

    def closeEvent(self, event):
        worker = self.video
        self.video = None

        if worker is not None and worker.isRunning():
            worker.stop()

        event.accept()
