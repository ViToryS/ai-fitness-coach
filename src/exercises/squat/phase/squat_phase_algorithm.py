from __future__ import annotations

import time
from collections import deque

import numpy as np


class SquatPhaseAlgorithm:
    """Фазы приседания по одному сигналу — углу колена (градусы).

    Все пороги заданы в градусах и СЕКУНДАХ, а не «на кадр»: реальная
    частота анализа ~8 к/с, и пороги вида «0.8° на кадр» срабатывали на шуме.

    Логика:
      READY   – стойка. «Стойка» (baseline) = верхний перцентиль угла за
                последние секунды, поэтому медленное опускание её не «догоняет».
      DESCENT – угол ушёл вниз от стойки на START_DROP_DEG.
      BOTTOM  – настоящий локальный минимум: амплитуда от стойки не меньше
                MIN_AMPLITUDE_DEG и угол пошёл вверх (или человек удерживает
                низ). Раньше «Нижняя точка» включалась, когда угол просто
                «стабилен», в том числе когда человек стоит.
      ASCENT  – угол вырос от минимума на ASCENT_RISE_DEG.
      READY   – вернулись к стойке. Повторение завершено (rep_finished),
                если были амплитуда и длительность; иначе rep_aborted.
    """

    READY = "Исходное положение"
    DESCENT = "Опускание"
    BOTTOM = "Нижняя точка"
    ASCENT = "Подъём"
    NO_POSE = "Поза не обнаружена"

    # --- сглаживание ---------------------------------------------------
    MEDIAN_WINDOW = 3            # кадров: убирает одиночные выбросы
    EMA_TAU_SEC = 0.12           # постоянная времени сглаживания, сек

    # --- исходная стойка -----------------------------------------------
    BASELINE_WINDOW_SEC = 3.0    # окно, по которому оценивается стойка
    BASELINE_PERCENTILE = 80     # верхний перцентиль окна

    # --- пороги движения (градусы) -------------------------------------
    START_DROP_DEG = 14.0        # от стойки вниз -> начало опускания
    START_CONFIRM_SEC = 0.12     # ... и держится столько секунд
    CANCEL_DROP_DEG = 5.0        # вернулся к стойке без амплитуды -> ложный старт
    MIN_AMPLITUDE_DEG = 35.0     # стойка - минимум; меньше - не приседание
    TURN_RISE_DEG = 6.0          # подъём от минимума -> разворот (нижняя точка)
    HOLD_AT_BOTTOM_SEC = 0.5     # или: удерживает низ столько секунд
    ASCENT_RISE_DEG = 12.0       # подъём от минимума -> фаза «Подъём»
    ASCENT_FORCE_RISE_DEG = 20.0 # быстрый подъём не ждёт BOTTOM_MIN_SHOW_SEC
    BOTTOM_MIN_SHOW_SEC = 0.25   # «Нижняя точка» видна не меньше (если не быстрый)
    DEEPER_DEG = 5.0             # ушёл ещё ниже входа в BOTTOM -> снова опускание
    BOUNCE_DEG = 10.0            # просадка в подъёме -> снова опускание

    RETURN_TOLERANCE_DEG = 10.0  # «вернулся в стойку»: ближе этого к стойке
    RETURN_CONFIRM_SEC = 0.12

    MIN_REP_SEC = 0.6            # быстрее - это не приседание, а дёрганье
    MAX_REP_SEC = 15.0           # дольше - сбрасываем (человек отвлёкся)

    LOST_TIMEOUT = 1.0           # нет угла дольше -> «Поза не обнаружена»
    def __init__(self, clock=None, config=None):
        self._clock = clock or time.monotonic
        self._apply_config(config or {})
        self.reset()

    def _apply_config(self, config: dict):
        """Переопределяет пороги значениями из профиля.

        Ключ — имя константы в нижнем регистре, например
        "start_drop_deg" -> START_DROP_DEG. Неизвестный ключ — ошибка,
        чтобы опечатка в JSON не молчала.
        """
        for key, value in config.items():
            name = key.upper()

            if not hasattr(type(self), name) or name.startswith("_"):
                raise ValueError(
                    f"Неизвестный параметр фаз приседания: {key}"
                )

            setattr(self, name, value)
    # ------------------------------------------------------------------
    def reset(self):
        self._phase = self.READY
        self._raw = deque(maxlen=self.MEDIAN_WINDOW)
        self._smooth = None
        self._last_time = None
        self._last_valid_time = self._clock()
        self._stand = deque()                  # (t, угол) только в READY

        self._rep_baseline = None
        self._rep_start = None
        self._minimum = None
        self._minimum_time = None
        self._bottom_entry_min = None
        self._bottom_since = None
        self._maximum = None
        self._drop_since = None
        self._return_since = None

        # Итоги текущего / последнего повторения (читают счётчик и глубина)
        self.rep_min_angle = None   # минимум сглаженного угла
        self.rep_min_raw = None     # минимум угла после медианы (ближе к «сырому»)
        self.rep_amplitude = None   # стойка - минимум
        self.rep_duration = None
        self.bottom_reached = False
        self.rep_finished = False   # True ровно на одном кадре
        self.rep_aborted = False    # True ровно на одном кадре

    # ------------------------------------------------------------------
    @property
    def phase(self):
        return self._phase

    @property
    def smoothed_angle(self):
        return self._smooth

    @property
    def baseline(self):
        if self._rep_baseline is not None:
            return self._rep_baseline
        return self._stand_baseline()

    def debug_state(self) -> dict:
        return {
            "phase": self._phase,
            "smoothed_angle": self._smooth,
            "baseline": self.baseline,
            "minimum": self._minimum,
            "rep_min_raw": self.rep_min_raw,
            "rep_amplitude": self.rep_amplitude,
            "bottom_reached": self.bottom_reached,
            "last_valid_time": self._last_valid_time,
        }

    # ------------------------------------------------------------------
    def update(self, angle):
        """angle — угол колена, градусы, либо None, если угла нет."""
        now = self._clock()
        self.rep_finished = False
        self.rep_aborted = False

        if angle is None:
            if now - self._last_valid_time > self.LOST_TIMEOUT:
                if self._phase != self.NO_POSE:
                    self._phase = self.NO_POSE
                    self._clear_motion()
            return self._phase

        self._last_valid_time = now

        if self._phase == self.NO_POSE:
            self.reset()

        value, median_value = self._smooth_value(angle, now)

        if self._phase == self.READY:
            self._update_ready(value, now)
        else:
            self._track_minimum(value, median_value, now)

            if now - self._rep_start > self.MAX_REP_SEC:
                self._abort(value, now)
            elif self._phase == self.DESCENT:
                self._update_descent(value, now)
            elif self._phase == self.BOTTOM:
                self._update_bottom(value, now)
            elif self._phase == self.ASCENT:
                self._update_ascent(value, now)

        return self._phase

    # ------------------------------------------------------------------
    def _smooth_value(self, angle, now):
        self._raw.append(float(angle))
        median_value = float(np.median(self._raw))

        if self._smooth is None or self._last_time is None:
            self._smooth = median_value
        else:
            dt = max(now - self._last_time, 1e-3)
            alpha = 1.0 - np.exp(-dt / self.EMA_TAU_SEC)
            self._smooth += alpha * (median_value - self._smooth)

        self._last_time = now
        return self._smooth, median_value

    def _stand_baseline(self):
        if not self._stand:
            return None
        values = [v for _, v in self._stand]
        return float(np.percentile(values, self.BASELINE_PERCENTILE))

    def _push_stand(self, value, now):
        self._stand.append((now, value))
        while self._stand and now - self._stand[0][0] > self.BASELINE_WINDOW_SEC:
            self._stand.popleft()

    # ---- READY --------------------------------------------------------
    def _update_ready(self, value, now):
        baseline = self._stand_baseline()

        if baseline is None or baseline - value < self.START_DROP_DEG:
            self._push_stand(value, now)
            self._drop_since = None
            return

        if self._drop_since is None:
            self._drop_since = now
            return

        if now - self._drop_since < self.START_CONFIRM_SEC:
            return

        self._phase = self.DESCENT
        self._rep_baseline = baseline
        self._rep_start = now
        self._minimum = value
        self._minimum_time = now
        self._bottom_entry_min = None
        self._bottom_since = None
        self._maximum = None
        self._drop_since = None
        self._return_since = None

        self.rep_min_angle = value
        self.rep_min_raw = value
        self.rep_amplitude = baseline - value
        self.rep_duration = 0.0
        self.bottom_reached = False

    # ---- общее для движения ------------------------------------------
    def _track_minimum(self, value, median_value, now):
        if self._minimum is None or value < self._minimum:
            self._minimum = value
            self._minimum_time = now

        if self.rep_min_raw is None or median_value < self.rep_min_raw:
            self.rep_min_raw = median_value

        self.rep_min_angle = self._minimum
        self.rep_amplitude = self._rep_baseline - self._minimum
        self.rep_duration = now - self._rep_start

    # ---- DESCENT ------------------------------------------------------
    def _update_descent(self, value, now):
        if (
            self._rep_baseline - value < self.CANCEL_DROP_DEG
            and self.rep_amplitude < self.MIN_AMPLITUDE_DEG
        ):
            self._abort(value, now)
            return

        if self.rep_amplitude < self.MIN_AMPLITUDE_DEG:
            return

        rise = value - self._minimum
        holding = now - self._minimum_time >= self.HOLD_AT_BOTTOM_SEC

        if rise >= self.TURN_RISE_DEG or holding:
            self._phase = self.BOTTOM
            self._bottom_since = now
            self._bottom_entry_min = self._minimum
            self.bottom_reached = True

    # ---- BOTTOM -------------------------------------------------------
    def _update_bottom(self, value, now):
        if value < self._bottom_entry_min - self.DEEPER_DEG:
            self._phase = self.DESCENT
            self._bottom_since = None
            self._bottom_entry_min = None
            return

        rise = value - self._minimum
        shown = now - self._bottom_since

        if rise >= self.ASCENT_RISE_DEG and (
            shown >= self.BOTTOM_MIN_SHOW_SEC
            or rise >= self.ASCENT_FORCE_RISE_DEG
        ):
            self._phase = self.ASCENT
            self._maximum = value
            self._return_since = None

    # ---- ASCENT -------------------------------------------------------
    def _update_ascent(self, value, now):
        self._maximum = max(self._maximum, value)

        if self._maximum - value >= self.BOUNCE_DEG:
            self._phase = self.DESCENT
            self._maximum = None
            self._return_since = None
            self._minimum = value
            self._minimum_time = now
            self._bottom_since = None
            self._bottom_entry_min = None
            return

        if value >= self._rep_baseline - self.RETURN_TOLERANCE_DEG:
            if self._return_since is None:
                self._return_since = now
            elif now - self._return_since >= self.RETURN_CONFIRM_SEC:
                self._finish(value, now)
        else:
            self._return_since = None

    # ---- завершение ---------------------------------------------------
    def _to_ready(self, value, now):
        self._phase = self.READY
        self._rep_baseline = None
        self._rep_start = None
        self._minimum = None
        self._minimum_time = None
        self._bottom_entry_min = None
        self._bottom_since = None
        self._maximum = None
        self._drop_since = None
        self._return_since = None
        self._stand.clear()
        self._push_stand(value, now)

    def _finish(self, value, now):
        duration = now - self._rep_start
        self.rep_duration = duration

        if (
            self.bottom_reached
            and self.rep_amplitude >= self.MIN_AMPLITUDE_DEG
            and duration >= self.MIN_REP_SEC
        ):
            self.rep_finished = True
        else:
            self.rep_aborted = True

        self._to_ready(value, now)

    def _abort(self, value, now):
        self.rep_aborted = True
        self._to_ready(value, now)

    def _clear_motion(self):
        self._raw.clear()
        self._smooth = None
        self._last_time = None
        self._stand.clear()
        self._rep_baseline = None
        self._rep_start = None
        self._minimum = None
        self._minimum_time = None
        self._bottom_entry_min = None
        self._bottom_since = None
        self._maximum = None
        self._drop_since = None
        self._return_since = None