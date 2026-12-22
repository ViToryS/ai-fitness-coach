from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QFileDialog, QMessageBox

from src.core.camera_utils import get_available_cameras
from src.exercises.squat.squat_exercise import SquatExercise
from src.infra.config_manager import (
    load_camera_index,
    save_camera_index,
)
from src.video_experimments_structure.video_manager import VideoManager


class TrainingController(QObject):
    EXERCISES = {
        "squat": SquatExercise,
    }

    def __init__(self, window):
        super().__init__(window)

        self.window = window
        self.view = window.training_view

        self.video = None
        self.video_path = None
        self.source_mode = self.view.source_combo.currentData()

        self.available_camera_indices = set()
        self.is_paused = False
        self.active_errors = {}
        self.current_phase = None
        self.has_error = False

        self._connect_signals()
        self._on_source_mode_changed(self.source_mode)

    def _connect_signals(self):
        self.view.source_mode_changed.connect(
            self._on_source_mode_changed
        )
        self.view.exercise_changed.connect(
            self._on_exercise_changed
        )
        self.view.video_file_requested.connect(
            self._select_video
        )
        self.view.camera_refresh_requested.connect(
            self._populate_cameras
        )
        self.view.start_requested.connect(
            self._start
        )
        self.view.pause_requested.connect(
            self._toggle_pause
        )
        self.view.stop_requested.connect(
            self._stop
        )
        self.view.camera_combo.currentIndexChanged.connect(
            self._update_start_availability
        )

    def _on_source_mode_changed(self, source_mode):
        if self.video is not None and self.video.isRunning():
            return

        self.source_mode = source_mode
        self.is_paused = False

        if source_mode == "camera":
            self.view.clear_video(
                "Выберите камеру и запустите анализ"
            )
            self._populate_cameras()
        else:
            if self.video_path is None:
                self.view.clear_video(
                    "Выберите видео для анализа"
                )
            else:
                self.view.clear_video(
                    "Видео готово к анализу"
                )

        self._update_start_availability()

    def _on_exercise_changed(self, exercise_code):
        exercise_factory = self.EXERCISES.get(exercise_code)

        if exercise_factory is None:
            self.view.set_status(
                "Выбранное упражнение пока не поддерживается"
            )
            return

        exercise = exercise_factory()
        self.view.set_status(
            f"Выбрано упражнение: {exercise.name}"
        )

    def _populate_cameras(self):
        try:
            cameras = get_available_cameras()
        except Exception as exc:
            self.available_camera_indices.clear()
            self.view.set_camera_options([])
            self.view.add_diagnostic_message(
                f"Не удалось получить список камер: {exc}"
            )
            self._update_start_availability()
            return

        self.available_camera_indices = {
            camera["index"]
            for camera in cameras
            if camera["status"] == "available"
        }

        saved_index = load_camera_index()

        if saved_index in self.available_camera_indices:
            selected_index = saved_index
        elif self.available_camera_indices:
            selected_index = min(self.available_camera_indices)
        else:
            selected_index = -1

        self.view.set_camera_options(
            cameras,
            selected_index
        )

        if cameras:
            self.view.add_diagnostic_message(
                f"Обнаружено камер: {len(cameras)}. "
                f"Доступно: {len(self.available_camera_indices)}."
            )
        else:
            self.view.add_diagnostic_message(
                "Камеры не обнаружены."
            )

        self._update_start_availability()

    def _select_video(self):
        path, _ = QFileDialog.getOpenFileName(
            self.window,
            "Выберите видео",
            "",
            "Видео (*.mp4 *.avi *.mov *.mkv *.wmv);;Все файлы (*)"
        )

        if not path:
            return

        self.video_path = path

        self.view.set_video_file(path)
        self.view.clear_video(
            "Видео готово к анализу"
        )
        self.view.set_status(
            "Видеофайл выбран"
        )

        self._update_start_availability()

    def _update_start_availability(self, *_):
        if self.video is not None and self.video.isRunning():
            self.view.set_start_enabled(False)
            return

        if self.source_mode == "video":
            can_start = self.video_path is not None
        else:
            selected_camera = self.view.camera_combo.currentData()
            can_start = (
                selected_camera in self.available_camera_indices
            )

        self.view.set_start_enabled(can_start)

    def _start(self):
        if self.video is not None and self.video.isRunning():
            if self.is_paused:
                self.video.resume()
                self.is_paused = False
                self.view.set_paused(False)
                self.view.set_status("Анализ продолжается")
            return

        if self.source_mode == "video":
            if self.video_path is None:
                self.view.set_status(
                    "Сначала выберите видеофайл"
                )
                return

            camera_index = 0
            source_name = Path(self.video_path).name
        else:
            selected_camera = self.view.camera_combo.currentData()

            if selected_camera not in self.available_camera_indices:
                self.view.set_status(
                    "Выберите доступную камеру"
                )
                return

            camera_index = int(selected_camera)
            save_camera_index(camera_index)
            source_name = f"Камера {camera_index}"

        exercise_code = self.view.exercise_combo.currentData()
        exercise_factory = self.EXERCISES.get(exercise_code)

        if exercise_factory is None:
            self.view.set_status(
                "Выбранное упражнение пока не поддерживается"
            )
            return

        exercise = exercise_factory()

        self.active_errors.clear()
        self.current_phase = None
        self.has_error = False
        self.is_paused = False

        self.view.set_repetitions(0)
        self.view.set_phase("Ожидание")
        self.view.set_status("Запуск анализа")
        self.view.clear_video("Ожидание видеопотока")

        self.view.add_diagnostic_message("")
        self.view.add_diagnostic_message(
            f"Начат подход: {exercise.name}"
        )
        self.view.add_diagnostic_message(
            f"Источник: {source_name}"
        )

        manager = VideoManager(
            video_path=self.video_path,
            source_mode=self.source_mode,
            camera_index=camera_index,
            exercise=exercise
        )

        self.video = manager

        manager.frame_ready.connect(
            self.view.set_frame
        )
        manager.phase_ready.connect(
            self._on_phase
        )
        manager.session_status_ready.connect(
            self._on_session_status
        )
        manager.viewpoint_ready.connect(
            self._on_viewpoint
        )
        manager.technique_error_ready.connect(
            self._on_technique_error
        )
        manager.technique_error_cleared.connect(
            self._on_technique_error_cleared
        )
        manager.error_occurred.connect(
            self._on_error
        )
        manager.finished.connect(
            lambda worker=manager: self._on_finished(worker)
        )

        self.view.set_running(True)
        self.view.set_paused(False)

        manager.start()

    def _toggle_pause(self):
        if self.video is None or not self.video.isRunning():
            return

        if self.is_paused:
            self.video.resume()
            self.is_paused = False
            self.view.set_status("Анализ продолжается")
        else:
            self.video.pause()
            self.is_paused = True
            self.view.set_status("Анализ приостановлен")

        self.view.set_paused(self.is_paused)

    def _stop(self):
        worker = self.video

        if worker is None:
            return

        self.video = None
        self.is_paused = False

        if worker.isRunning():
            worker.stop()

        self.view.set_running(False)
        self.view.set_paused(False)
        self.view.set_phase("Остановлено")
        self.view.clear_video("Анализ остановлен")
        self.view.set_status("Подход завершён")
        self.view.add_diagnostic_message(
            "Анализ остановлен пользователем."
        )

        self._update_start_availability()

    def _on_finished(self, worker):
        if worker is not self.video:
            return

        self.video = None
        self.is_paused = False

        self.view.set_running(False)
        self.view.set_paused(False)

        if self.has_error:
            self.view.set_status(
                "Анализ завершён с ошибкой"
            )
        elif self.source_mode == "video":
            self.view.set_status("Воспроизведение завершено")
            self.view.add_diagnostic_message(
                "Видеофайл завершён."
            )
        else:
            self.view.set_status("Поток камеры остановлен")
            self.view.add_diagnostic_message(
                "Поток камеры завершён."
            )

        self._update_start_availability()

    def _refresh_phase_display(self):
        if self.active_errors:
            messages = list(self.active_errors.values())
            self.view.set_phase("; ".join(messages))
        elif self.current_phase is not None:
            self.view.set_phase(self.current_phase)

    def _on_phase(self, phase):
        self.current_phase = phase
        self._refresh_phase_display()

        self.view.add_diagnostic_message(
            f"Фаза: {phase}"
        )

    def _on_session_status(self, message, state, countdown):
        if state == "repetition":
            self.view.set_repetitions(countdown)
            self.view.add_diagnostic_message(
                f"Засчитано повторение №{countdown}"
            )
            return

        if self.active_errors:
            self._refresh_phase_display()
        else:
            self.view.set_phase(message)

        self.view.set_status(message)
        self.view.add_diagnostic_message(message)

    def _on_viewpoint(self, viewpoint, count):
        self.view.add_diagnostic_message(
            f"Ракурс: {viewpoint} (определение №{count})"
        )

    def _on_technique_error(
        self,
        code,
        message,
        value,
        unit,
        viewpoint
    ):
        self.active_errors[code] = message
        self._refresh_phase_display()

        self.view.add_diagnostic_message(
            f"Ошибка техники: {message}. "
            f"Значение: {value:.1f} {unit}. "
            f"Ракурс: {viewpoint}."
        )

    def _on_technique_error_cleared(self, code):
        if code not in self.active_errors:
            return

        self.active_errors.pop(code, None)
        self._refresh_phase_display()

        self.view.add_diagnostic_message(
            f"Отклонение устранено: {code}."
        )

    def _on_error(self, message):
        if self.has_error:
            return

        self.has_error = True

        self.view.set_status(
            "Ошибка анализа. Подробности находятся в журнале."
        )
        self.view.add_diagnostic_message(
            f"Ошибка обработки:\n{message}"
        )

        QMessageBox.warning(
            self.window,
            "Ошибка анализа",
            "Не удалось выполнить анализ видео.\n\n"
            "Технические подробности находятся "
            "в диагностическом журнале."
        )

    def stop(self):
        worker = self.video
        self.video = None
        self.is_paused = False

        if worker is not None and worker.isRunning():
            worker.stop()
