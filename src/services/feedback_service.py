import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal

from src.infra.app_logging import get_logger

try:
    from PySide6.QtMultimedia import QMediaDevices, QSoundEffect
except ImportError:
    QMediaDevices = None
    QSoundEffect = None


SOUNDS = Path(__file__).resolve().parents[2] / "assets" / "sounds"


logger = get_logger("feedback")


class FeedbackService(QObject):
    notice = Signal(str)

    VOICE_DELAY_MS = 450

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._effects = {}
        self._notices = set()
        self._active = {}
        self._last_signal = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self._tick)
        self._voice_timer = QTimer(self)
        self._voice_timer.setSingleShot(True)
        self._voice_timer.timeout.connect(self._play_number)
        self._number = None

        for name in ("error.wav", "rep_ok.wav", "rep_warning.wav"):
            self._effect(SOUNDS / name)

    def start(self):
        self._active.clear()
        self._last_signal = 0.0
        self._timer.start()

    def pause(self):
        self._timer.stop()
        self._voice_timer.stop()

    def resume(self):
        self._timer.start()

    def stop(self):
        self.pause()
        self._active.clear()

    def error_detected(self, code):
        self._active[code] = None
        self._signal_error(code)

    def error_cleared(self, code):
        self._active.pop(code, None)

    def repetition(self, result):
        if self.settings["sound_enabled"]:
            name = (
                "rep_warning.wav" if result["has_errors"] else "rep_ok.wav"
            )
            self._play(SOUNDS / name)

        if result["counted"] and self._should_voice(result["total"]):
            self._number = result["total"]
            self._voice_timer.start(self.VOICE_DELAY_MS)

    def test(self):
        self._play(SOUNDS / "rep_ok.wav")

        if self.settings["count_voice_mode"] != "off":
            self._number = 5
            self._voice_timer.start(self.VOICE_DELAY_MS)

    def _should_voice(self, number):
        mode = self.settings["count_voice_mode"]

        if number > 99 or mode == "off":
            return False

        if mode == "every":
            return True

        return number % self.settings["count_voice_step"] == 0

    def _play_number(self):
        self._play(SOUNDS / "numbers" / f"{self._number}.wav")

    def _signal_error(self, code):
        now = time.monotonic()

        if not self.settings["sound_enabled"]:
            return

        if now - self._last_signal < self.settings["signal_interval_sec"]:
            return

        self._last_signal = now
        self._active[code] = now
        self._play(SOUNDS / "error.wav")

    def _tick(self):
        reminder = self.settings["reminder_interval_sec"]
        now = time.monotonic()

        for code, signaled_at in list(self._active.items()):
            if signaled_at is None or (
                reminder > 0 and now - signaled_at >= reminder
            ):
                self._signal_error(code)

    def _effect(self, path):
        if QSoundEffect is None or not path.exists():
            return None

        if path not in self._effects:
            effect = QSoundEffect(self)
            effect.setSource(QUrl.fromLocalFile(str(path)))
            self._effects[path] = effect

        return self._effects[path]

    def _play(self, path):
        if QSoundEffect is None or QMediaDevices.defaultAudioOutput().isNull():
            self._notify_once("Аудиоустройство недоступно.")
            return

        effect = self._effect(path)

        if effect is None:
            if path.parent.name == "numbers":
                self._notify_once(
                    "Нет файлов озвучки счёта. Выполните: "
                    "python tools/generate_voice.py"
                )
            else:
                self._notify_once(f"Не найден звуковой файл: {path}")
            return

        effect.setVolume(self.settings["volume"] / 100)
        effect.play()

    def _notify_once(self, message):
        if message not in self._notices:
            self._notices.add(message)
            logger.warning("%s", message)
            self.notice.emit(message)
