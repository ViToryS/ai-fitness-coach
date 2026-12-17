import time


class SquatRepetitionCounter:
    """Считает повторения по полному циклу фаз.

    Повторение засчитывается, когда алгоритм фаз сообщил о завершении
    (rep_completed=True: пройдены Опускание -> Нижняя точка -> Подъём ->
    Исходное положение, амплитуда и длительность достаточны), а счётчик сам
    видел эту последовательность. Для каждого повторения сохраняется запись
    в self.repetitions (минимальный угол, амплитуда, длительность).
    """

    POSE_LOSS_GRACE = 1.0

    WAITING = "waiting"
    DESCENT = "descent"
    BOTTOM = "bottom"
    ASCENT = "ascent"

    def __init__(self):
        self.reset()

    def reset(self):
        self.count = 0
        self.repetitions = []
        self.reset_current()

    def reset_current(self):
        self._stage = self.WAITING
        self._lost_since = None
        # поля оставлены для совместимости со скриптами диагностики
        self._return_since = None
        self._regression_since = None
        self._incomplete_return_since = None

    def update(
        self,
        phase_code: str | None,
        angle: float | None = None,
        timestamp: float | None = None,
        rep_completed: bool = False,
        rep_info: dict | None = None,
    ) -> int | None:
        now = time.monotonic() if timestamp is None else timestamp

        if phase_code is None:
            if self._lost_since is None:
                self._lost_since = now
            elif now - self._lost_since > self.POSE_LOSS_GRACE:
                self.reset_current()
            return None

        self._lost_since = None
        phase_code = phase_code.upper()

        if phase_code == "DESCENT":
            # новое опускание (в т.ч. после «подпрыгивания» в подъёме)
            self._stage = self.DESCENT

        elif phase_code == "BOTTOM":
            if self._stage == self.DESCENT:
                self._stage = self.BOTTOM

        elif phase_code == "ASCENT":
            if self._stage == self.BOTTOM:
                self._stage = self.ASCENT

        elif phase_code == "READY":
            completed = rep_completed and self._stage == self.ASCENT
            self.reset_current()

            if completed:
                self.count += 1
                record = {"number": self.count}
                record.update(rep_info or {})
                self.repetitions.append(record)
                return self.count

        return None