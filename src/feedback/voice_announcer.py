import threading

try:
    import pyttsx3
except ImportError:
    pyttsx3 = None


class VoiceAnnouncer:
    """Потокобезопасное озвучивание с возможностью отключения."""

    def __init__(self, enabled: bool = True, rate: int = 180, volume: float = 1.0):
        self.enabled = enabled
        self._lock = threading.Lock()
        self._engine = None

        if pyttsx3 is not None:
            self._engine = pyttsx3.init()
            self._engine.setProperty("rate", rate)
            self._engine.setProperty("volume", volume)

    def set_enabled(self, enabled: bool):
        self.enabled = enabled

    def set_rate(self, rate: int):
        if self._engine is not None:
            self._engine.setProperty("rate", rate)

    def set_volume(self, volume: float):
        if self._engine is not None:
            self._engine.setProperty("volume", volume)

    def say(self, text: str):
        if not self.enabled or self._engine is None or not text:
            return
        threading.Thread(target=self._speak, args=(text,), daemon=True).start()

    def _speak(self, text: str):
        with self._lock:
            self._engine.say(text)
            self._engine.runAndWait()
