import time
from collections import Counter
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QFileDialog, QMessageBox

from src.core.camera_utils import get_available_cameras
from src.exercises.glute_bridge.glute_bridge_exercise import GluteBridgeExercise
from src.exercises.lunge.lunge_exercise import LungeExercise
from src.exercises.plank.plank_exercise import PlankExercise
from src.exercises.push_up.push_up_exercise import PushUpExercise
from src.exercises.squat.squat_exercise import SquatExercise
from src.infra.app_logging import get_logger
from src.infra.app_settings import AppSettings
from src.infra.config_manager import load_camera_index, save_camera_index
from src.infra.database import Database
from src.infra.profile_repository import ProfileRepository
from src.services.feedback_service import FeedbackService
from src.services.inactivity_monitor import InactivityMonitor
from src.services.quality import grade
from src.services.session_tracker import SessionTracker
from src.video_experimments_structure.video_manager import VideoManager

logger = get_logger("training")


class TrainingController(QObject):
    MOVEMENT_PHASES = ("Опускание", "Подъём таза")
    READY_PHASE = "Исходное положение"
    ERROR_TEXT_MIN_SEC = 2.0
    AUTO_FINISH_WARNING_SEC = 5
    NO_POSE_PHASE = "Поза не обнаружена"

    session_saved = Signal()

    EXERCISES = {
        "squat": SquatExercise,
        "push_up": PushUpExercise,
        "plank": PlankExercise,
        "lunge": LungeExercise,
        "glute_bridge": GluteBridgeExercise,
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
        self.tracker = None
        self.inactivity = None
        self.warned = False
        self.checking = False
        self.condition_issues = []
        self.shown_errors = {}
        self.workout_id = None
        self.database, database_message = self._open_database()
        ProfileRepository.use_range_store(self.database)
        self.settings = AppSettings(self.database)
        self.feedback = FeedbackService(self.settings, self)
        self.feedback.notice.connect(self.view.add_diagnostic_message)
        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(200)
        self.poll_timer.timeout.connect(self._poll)
        window.settings_view.bind(
            self.settings,
            {code: factory().name for code, factory in self.EXERCISES.items()},
        )
        window.settings_view.test_sound_requested.connect(self.feedback.test)
        if database_message:
            self.view.add_diagnostic_message(database_message)
        self._connect_signals()
        self.view.set_exercise_mode(self.view.exercise_combo.currentData())
        self._on_source_mode_changed(self.source_mode)

    @staticmethod
    def _open_database():
        try:
            database = Database()
            return database, database.warning
        except Exception as exc:
            logger.exception("База данных недоступна")
            return None, (
                f"База данных недоступна, настройки и результаты "
                f"не сохранятся: {exc}"
            )

    def _connect_signals(self):
        self.view.source_mode_changed.connect(self._on_source_mode_changed)
        self.view.exercise_changed.connect(self._on_exercise_changed)
        self.view.video_file_requested.connect(self._select_video)
        self.view.camera_refresh_requested.connect(self._populate_cameras)
        self.view.start_requested.connect(self._start)
        self.view.pause_requested.connect(self._toggle_pause)
        self.view.stop_requested.connect(self._stop)
        self.view.skip_check_requested.connect(self._skip_check)
        self.view.camera_combo.currentIndexChanged.connect(
            self._update_start_availability
        )

    def _on_source_mode_changed(self, source_mode):
        if self.video is not None and self.video.isRunning():
            return
        self.source_mode = source_mode
        self.is_paused = False
        if source_mode == "camera":
            self.view.clear_video("Выберите камеру и запустите анализ")
            self._populate_cameras()
        else:
            self.view.clear_video(
                "Выберите видео для анализа"
                if self.video_path is None
                else "Видео готово к анализу"
            )
        self._update_start_availability()

    def _on_exercise_changed(self, exercise_code):
        exercise_factory = self.EXERCISES.get(exercise_code)
        if exercise_factory is None:
            self.view.set_status("Выбранное упражнение пока не поддерживается")
            return
        exercise = exercise_factory()
        self.view.set_exercise_mode(exercise_code)
        self.view.set_status(f"Выбрано упражнение: {exercise.name}")

    def refresh_cameras(self):
        if self.source_mode == "camera":
            self._populate_cameras()

    def _populate_cameras(self):
        try:
            cameras = get_available_cameras()
        except Exception as exc:
            logger.exception("Не удалось получить список камер")
            self.available_camera_indices.clear()
            self.view.set_camera_options([])
            self.view.add_diagnostic_message(
                f"Не удалось получить список камер: {exc}"
            )
            self._update_start_availability()
            return

        self.available_camera_indices = {
            camera["index"] for camera in cameras
            if camera["status"] == "available"
        }
        logger.info("Камеры: %s", cameras)
        saved_index = load_camera_index()
        if saved_index in self.available_camera_indices:
            selected_index = saved_index
        elif self.available_camera_indices:
            selected_index = min(self.available_camera_indices)
        else:
            selected_index = -1
        self.view.set_camera_options(cameras, selected_index)

        if cameras:
            self.view.add_diagnostic_message(
                f"Обнаружено камер: {len(cameras)}. "
                f"Доступно: {len(self.available_camera_indices)}."
            )
        else:
            self.view.add_diagnostic_message("Камеры не обнаружены.")
        self._update_start_availability()

    def _select_video(self):
        path, _ = QFileDialog.getOpenFileName(
            self.window,
            "Выберите видео",
            "",
            "Видео (*.mp4 *.avi *.mov *.mkv *.wmv);;Все файлы (*)",
        )
        if not path:
            return
        self.video_path = path
        self.view.set_video_file(path)
        self.view.clear_video("Видео готово к анализу")
        self.view.set_status("Видеофайл выбран")
        self._update_start_availability()

    def _update_start_availability(self, *_):
        if self.video is not None and self.video.isRunning():
            self.view.set_start_enabled(False)
            return
        if self.source_mode == "video":
            can_start = self.video_path is not None
        else:
            selected_camera = self.view.camera_combo.currentData()
            can_start = selected_camera in self.available_camera_indices
        self.view.set_start_enabled(can_start)

    def _start(self):
        if self.video is not None and self.video.isRunning():
            if self.is_paused:
                self.video.resume()
                self.is_paused = False
                self.feedback.resume()
                self.inactivity.resume()
                self.view.set_paused(False)
                self.view.set_status("Анализ продолжается")
            return

        if self.source_mode == "video":
            if self.video_path is None:
                self.view.set_status("Сначала выберите видеофайл")
                return
            camera_index = 0
            source_name = Path(self.video_path).name
        else:
            selected_camera = self.view.camera_combo.currentData()
            if selected_camera not in self.available_camera_indices:
                self.view.set_status("Выберите доступную камеру")
                return
            camera_index = int(selected_camera)
            save_camera_index(camera_index)
            source_name = f"Камера {camera_index}"

        exercise_code = self.view.exercise_combo.currentData()
        exercise_factory = self.EXERCISES.get(exercise_code)
        if exercise_factory is None:
            self.view.set_status("Выбранное упражнение пока не поддерживается")
            return
        exercise = exercise_factory()

        self.active_errors.clear()
        self.current_phase = None
        self.has_error = False
        self.is_paused = False
        self.view.set_exercise_mode(exercise_code)
        if exercise_code == "plank":
            self.view.set_hold_time("00:00", "00:00")
        else:
            self.view.set_repetitions(0)
        self.view.set_phase("Ожидание")
        self.view.set_status("Запуск анализа")
        self.view.clear_video("Ожидание видеопотока")
        self.view.add_diagnostic_message("")
        self.view.add_diagnostic_message(f"Начат подход: {exercise.name}")
        self.view.add_diagnostic_message(f"Источник: {source_name}")

        rules = ProfileRepository().load_exercise_profile(
            exercise_code
        )["technique_checks"]
        settings = self.settings.as_dict()
        settings["angle_ranges"] = {
            item.key: [item.minimum, item.maximum]
            for item in ProfileRepository().angle_ranges(exercise_code)
        }
        self.tracker = SessionTracker(
            exercise_code,
            exercise.name,
            rules,
            settings,
        )
        self.inactivity = InactivityMonitor(settings["auto_finish_sec"])
        self.warned = False
        self.view.set_summary(None)
        self.shown_errors.clear()
        self.view.set_errors([])

        manager = VideoManager(
            video_path=self.video_path,
            source_mode=self.source_mode,
            camera_index=camera_index,
            exercise=exercise,
            confirmation_sec=self.settings["confirmation_sec"],
        )
        self.video = manager
        manager.frame_ready.connect(self.view.set_frame)
        manager.phase_ready.connect(self._on_phase)
        manager.session_status_ready.connect(self._on_session_status)
        manager.viewpoint_ready.connect(self._on_viewpoint)
        manager.technique_error_ready.connect(self._on_technique_error)
        manager.technique_error_cleared.connect(self._on_technique_error_cleared)
        manager.error_occurred.connect(self._on_error)
        manager.quality_ready.connect(self._on_quality)
        manager.conditions_ready.connect(self._on_conditions)
        self.checking = True
        self.condition_issues = []
        logger.info(
            "Начат подход: %s, источник: %s",
            exercise_code,
            self.source_mode,
        )
        manager.finished.connect(
            lambda worker=manager: self._on_finished(worker)
        )
        self.view.set_running(True)
        self.view.set_paused(False)
        self.window.settings_view.set_locked(True)
        self.feedback.start()
        self.poll_timer.start()
        manager.start()

    def toggle_session(self):
        if self.video is not None and self.video.isRunning():
            self._toggle_pause()
        elif self.view.start_button.isEnabled():
            self._start()

    def _skip_check(self):
        if self.video is not None:
            self.video.skip_check()
            logger.info("Проверка кадра пропущена пользователем")

    def _on_conditions(self, issues, passed):
        if self.tracker is None or not self.checking:
            return
        blocking = self.source_mode == "camera"
        if passed:
            self.checking = False
            if self.condition_issues or blocking:
                self.condition_issues = []
                self.view.set_conditions([], False)
                self.shown_errors.clear()
                self._refresh_errors()
            if blocking:
                self.view.set_status("Примите исходное положение")
            self.view.add_diagnostic_message("Проверка кадра завершена.")
            return
        self.condition_issues = issues
        self.view.set_conditions(issues, blocking)
        if not issues:
            self.shown_errors.clear()
        if issues and blocking:
            self.view.set_status("Проверка кадра")

    def _toggle_pause(self):
        if self.video is None or not self.video.isRunning():
            return
        if self.is_paused:
            self.video.resume()
            self.is_paused = False
            self.feedback.resume()
            self.inactivity.resume()
            self.view.set_status("Анализ продолжается")
        else:
            self.video.pause()
            self.feedback.pause()
            self.inactivity.pause()
            self.is_paused = True
            self.view.set_status("Анализ приостановлен")
        self.view.set_paused(self.is_paused)

    def _stop(self, *_, auto=False):
        worker = self.video
        if worker is None:
            return
        self.video = None
        self.is_paused = False
        if worker.isRunning():
            worker.stop()
        if auto and self.tracker is not None:
            self.tracker.auto_finished = True
        self._finish_session()
        self.view.set_running(False)
        self.view.set_paused(False)
        self.view.set_phase("Остановлено")
        self.view.clear_video("Анализ остановлен")
        if auto:
            self.view.set_status("Подход завершён автоматически: нет движения")
            self.view.add_diagnostic_message(
                "Подход завершён автоматически: нет движения."
            )
        else:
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
        self._finish_session()
        self.view.set_running(False)
        self.view.set_paused(False)
        if self.has_error:
            self.view.set_status("Анализ завершён с ошибкой")
        elif self.source_mode == "video":
            self.view.set_status("Воспроизведение завершено")
            self.view.add_diagnostic_message("Видеофайл завершён.")
        else:
            self.view.set_status("Поток камеры остановлен")
            self.view.add_diagnostic_message("Поток камеры завершён.")
        self._update_start_availability()

    def _on_phase(self, phase):
        if (
            self.tracker is not None
            and self.current_phase == self.READY_PHASE
            and phase in self.MOVEMENT_PHASES
        ):
            self.tracker.movement_started()
        if self.inactivity is not None and (
            phase in self.MOVEMENT_PHASES
            or (self.inactivity.armed and phase != self.NO_POSE_PHASE)
        ):
            self._mark_activity()
        self.current_phase = phase
        self.view.set_phase(phase)
        self.view.add_diagnostic_message(f"Фаза: {phase}")

    def _on_session_status(self, message, state, countdown):
        if state == "repetition":
            self._mark_activity()
            if self.tracker is not None:
                self._show_repetitions(self.tracker.repetition_performed())
            return
        if state == "hold_time":
            self._mark_activity()
            total_time, correct_time = message.split("|", 1)
            if self.tracker is not None:
                self.tracker.hold_time(total_time, correct_time)
            self.view.set_hold_time(total_time, correct_time)
            self.view.set_status("Удержание планки")
            return
        if state != "guidance":
            self.view.set_phase(message)
        self.view.set_status(message)
        self.view.add_diagnostic_message(message)

    def _mark_activity(self):
        if self.inactivity is None:
            return
        self.inactivity.activity()
        if self.warned:
            self.warned = False
            self.view.set_status("Анализ продолжается")

    def _on_quality(self, violating):
        if self.tracker is not None and not self.is_paused:
            self.tracker.sample(violating, self.current_phase)

    def _show_repetitions(self, results):
        for result in results:
            self.view.set_repetitions(result["total"])
            label, _ = grade(result["score"])
            self.view.set_repetition_score(result["score"], label)
            self.feedback.repetition(result)
            if result["counted"]:
                note = " (с ошибками)" if result["has_errors"] else ""
                self.view.add_diagnostic_message(
                    f"Засчитано повторение №{result['total']}{note}"
                )
            else:
                self.view.set_status("Повторение не засчитано: есть ошибки")
                self.view.add_diagnostic_message(
                    "Повторение не засчитано: есть ошибки техники"
                )

    def _on_viewpoint(self, viewpoint, count):
        self.view.add_diagnostic_message(
            f"Ракурс: {viewpoint} (определение №{count})"
        )

    def _on_technique_error(self, code, message, value, unit, viewpoint):
        if self.tracker is None:
            return
        self.tracker.error_detected(code, message, value, unit)
        self.feedback.error_detected(code)
        self.active_errors[code] = message
        self.shown_errors[code] = (message, time.monotonic())
        self._refresh_errors()
        self.view.add_diagnostic_message(
            f"Ошибка техники: {message}. Значение: {value:.1f} {unit}. "
            f"Ракурс: {viewpoint}."
        )

    def _on_technique_error_cleared(self, code):
        if self.tracker is None or code not in self.active_errors:
            return
        self.tracker.error_cleared(code)
        self.feedback.error_cleared(code)
        self.active_errors.pop(code, None)
        self._refresh_errors()
        self.view.add_diagnostic_message(f"Отклонение устранено: {code}.")

    def _refresh_errors(self):
        if self.condition_issues:
            return
        now = time.monotonic()
        for code, (_, shown_at) in list(self.shown_errors.items()):
            if (
                code not in self.active_errors
                and now - shown_at >= self.ERROR_TEXT_MIN_SEC
            ):
                del self.shown_errors[code]
        self.view.set_errors(
            [message for message, _ in self.shown_errors.values()]
        )

    def _poll(self):
        if self.tracker is None or self.is_paused:
            return
        self._show_repetitions(self.tracker.poll())
        self._refresh_errors()
        self._check_inactivity()

    def _check_inactivity(self):
        remaining = self.inactivity.remaining()
        if remaining is None:
            return
        if remaining <= 0:
            self._stop(auto=True)
        elif remaining <= self.AUTO_FINISH_WARNING_SEC:
            self.warned = True
            self.view.set_status(
                f"Нет движения. Подход завершится через {int(remaining) + 1} с"
            )

    def _finish_session(self):
        tracker = self.tracker
        if tracker is None:
            return
        self.checking = False
        self.condition_issues = []
        self.view.set_conditions([], False)
        self._show_repetitions(tracker.poll(force=True))
        self.tracker = None
        self.inactivity = None
        self.poll_timer.stop()
        QTimer.singleShot(1000, self._stop_feedback_if_idle)
        self.active_errors.clear()
        self.shown_errors.clear()
        self.view.set_errors([])
        self.window.settings_view.set_locked(False)
        if tracker.is_empty:
            return
        session = tracker.finish()
        self._show_summary(session)
        if self.database is None:
            return
        try:
            self.workout_id = self.database.save_session(
                session,
                self.workout_id,
            )
            self.view.add_diagnostic_message("Результаты сохранены.")
            logger.info(
                "Подход сохранён: %s, повторений %s, оценка %s, авто %s",
                session["exercise_code"],
                len(session["repetitions"]),
                session["avg_score"],
                session["auto_finished"],
            )
            self.session_saved.emit()
        except Exception as exc:
            logger.exception("Не удалось сохранить результаты")
            self.view.add_diagnostic_message(
                f"Не удалось сохранить результаты: {exc}"
            )

    def _stop_feedback_if_idle(self):
        if self.tracker is None:
            self.feedback.stop()

    def _show_summary(self, session):
        counts = Counter(item["name"] for item in session["deviations"])
        errors = ", ".join(
            f"{name}: {count}" for name, count in counts.items()
        )
        if session["exercise_code"] == "plank":
            result = (
                f"удержание {session['hold_sec']} с, "
                f"правильно {session['correct_hold_sec']} с"
            )
        else:
            result = (
                f"засчитано {session['rep_count']}, "
                f"с ошибками {session['reps_with_errors']}"
            )
        score = session["avg_score"]
        color = None
        if score is not None:
            label, color = grade(score)
            result += f", средняя оценка {score} ({label})"
        summary = (
            f"Итог: {session['exercise_name']}, {result}. "
            f"Ошибки: {errors or 'нет'}."
        )
        self.view.set_summary(summary, color)
        self.view.add_diagnostic_message(summary)

    def _on_error(self, message):
        if self.has_error:
            return
        self.has_error = True
        if self.source_mode == "camera":
            logger.error("Ошибка анализа: %s", message)
        else:
            logger.error("Ошибка анализа видеофайла")
        self.view.set_status(
            "Ошибка анализа. Подробности находятся в журнале."
        )
        self.view.add_diagnostic_message(f"Ошибка обработки:\n{message}")
        QMessageBox.warning(
            self.window,
            "Ошибка анализа",
            "Не удалось выполнить анализ видео.\n\n"
            "Технические подробности находятся в диагностическом журнале.",
        )

    def stop(self):
        worker = self.video
        self.video = None
        self.is_paused = False
        if worker is not None and worker.isRunning():
            worker.stop()
        self._finish_session()
        self.feedback.stop()
