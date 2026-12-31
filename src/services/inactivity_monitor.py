import time


class InactivityMonitor:

    def __init__(self, timeout_sec, clock=None):
        self.timeout_sec = float(timeout_sec)
        self._clock = clock or time.monotonic
        self._last_activity = None
        self._paused_at = None

    @property
    def armed(self):
        return self._last_activity is not None

    def activity(self):
        self._last_activity = self._clock()

    def pause(self):
        if self._paused_at is None:
            self._paused_at = self._clock()

    def resume(self):
        if self._paused_at is None:
            return

        if self._last_activity is not None:
            self._last_activity += self._clock() - self._paused_at

        self._paused_at = None

    def remaining(self):
        if not self.armed or self._paused_at is not None:
            return None

        return self.timeout_sec - (self._clock() - self._last_activity)

    def expired(self):
        remaining = self.remaining()
        return remaining is not None and remaining <= 0
