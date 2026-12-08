from src.feedback.voice_announcer import VoiceAnnouncer


class AudioFeedback:
    def __init__(self, announcer: VoiceAnnouncer):
        self.announcer = announcer
        self._last_error = None

    def rep(self, count: int, target: int):
        self.announcer.say(f"Повтор {count} из {target}")

    def set_done(self, set_num: int, total_sets: int):
        self.announcer.say(f"Подход {set_num} из {total_sets} завершён")

    def error(self, message: str):
        if message != self._last_error:
            self.announcer.say(message)
            self._last_error = message

    def clear_error(self):
        self._last_error = None