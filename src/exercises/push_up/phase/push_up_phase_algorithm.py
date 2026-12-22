from __future__ import annotations

import time
from collections import deque

import numpy as np


class PushUpPhaseAlgorithm:
    """Автомат фаз отжимания по динамике 3D-угла локтя."""

    READY = "READY"
    DESCENT = "DESCENT"
    BOTTOM = "BOTTOM"
    ASCENT = "ASCENT"
    NO_POSE = "NO_POSE"

    def __init__(self, clock=None, config=None):
        self._clock = clock or time.monotonic
        self._apply_config(config or {})
        self.reset()

    def _apply_config(self, config):
        allowed = {
            "median_window", "ema_tau_sec", "baseline_window_sec",
            "baseline_percentile", "start_drop_deg", "start_confirm_sec",
            "min_amplitude_deg", "turn_rise_deg", "hold_at_bottom_sec",
            "ascent_rise_deg", "bottom_min_show_sec", "deeper_deg",
            "bounce_deg", "return_tolerance_deg", "return_confirm_sec",
            "min_rep_sec", "max_rep_sec", "lost_timeout",
            "ready_min_angle_deg",
        }
        unknown = set(config) - allowed
        if unknown:
            raise ValueError(
                "Неизвестные параметры фаз отжимания: "
                + ", ".join(sorted(unknown))
            )

        defaults = {
            "median_window": 3,
            "ema_tau_sec": 0.12,
            "baseline_window_sec": 2.0,
            "baseline_percentile": 80,
            "start_drop_deg": 12.0,
            "start_confirm_sec": 0.15,
            "min_amplitude_deg": 25.0,
            "turn_rise_deg": 6.0,
            "hold_at_bottom_sec": 0.45,
            "ascent_rise_deg": 10.0,
            "bottom_min_show_sec": 0.18,
            "deeper_deg": 5.0,
            "bounce_deg": 10.0,
            "return_tolerance_deg": 25.0,
            "return_confirm_sec": 0.25,
            "min_rep_sec": 0.6,
            "max_rep_sec": 15.0,
            "lost_timeout": 1.0,
            "ready_min_angle_deg": 145.0,
        }
        defaults.update(config)
        for key, value in defaults.items():
            setattr(self, key.upper(), value)

        if self.MEDIAN_WINDOW < 1:
            raise ValueError("median_window должен быть положительным")
        if self.EMA_TAU_SEC <= 0 or self.BASELINE_WINDOW_SEC <= 0:
            raise ValueError("Временные параметры должны быть положительными")
        if not 0 <= self.BASELINE_PERCENTILE <= 100:
            raise ValueError("baseline_percentile должен быть в диапазоне 0..100")

    def reset(self):
        self._phase = self.READY
        self._raw = deque(maxlen=int(self.MEDIAN_WINDOW))
        self._stand = deque()
        self._smooth = None
        self._last_time = None
        self._last_valid_time = self._clock()
        self._drop_since = None
        self._return_since = None
        self._rep_start = None
        self._rep_baseline = None
        self._minimum = None
        self._minimum_time = None
        self._bottom_entry_min = None
        self._bottom_since = None
        self._maximum = None

        self.rep_min_angle = None
        self.last_rep_min_angle = None
        self.rep_amplitude = None
        self.rep_duration = None
        self.rep_finished = False
        self.rep_aborted = False
        self.bottom_reached = False

    @property
    def phase(self):
        return self._phase

    @property
    def smoothed_angle(self):
        return self._smooth

    @property
    def baseline(self):
        return self._rep_baseline or self._stand_baseline()

    def debug_state(self):
        return {
            "phase": self._phase,
            "angle": self._smooth,
            "baseline": self.baseline,
            "minimum": self._minimum,
            "rep_min_angle": self.rep_min_angle,
            "last_rep_min_angle": self.last_rep_min_angle,
            "rep_amplitude": self.rep_amplitude,
            "bottom_reached": self.bottom_reached,
        }

    def update(self, angle):
        now = self._clock()
        self.rep_finished = False
        self.rep_aborted = False

        if angle is None or not np.isfinite(float(angle)):
            if now - self._last_valid_time > self.LOST_TIMEOUT:
                self._phase = self.NO_POSE
                self._clear_motion()
            return self._phase

        self._last_valid_time = now
        if self._phase == self.NO_POSE:
            self.reset()
            self._last_valid_time = now

        value = self._smooth_value(float(angle), now)

        if self._phase == self.READY:
            self._update_ready(value, now)
        else:
            self._track_minimum(value, now)
            if self._rep_start is not None and now - self._rep_start > self.MAX_REP_SEC:
                self._abort(value, now)
            elif self._phase == self.DESCENT:
                self._update_descent(value, now)
            elif self._phase == self.BOTTOM:
                self._update_bottom(value, now)
            elif self._phase == self.ASCENT:
                self._update_ascent(value, now)

        return self._phase

    def _smooth_value(self, angle, now):
        self._raw.append(angle)
        median = float(np.median(self._raw))
        if self._smooth is None or self._last_time is None:
            self._smooth = median
        else:
            dt = max(now - self._last_time, 1e-3)
            alpha = 1.0 - np.exp(-dt / self.EMA_TAU_SEC)
            self._smooth += alpha * (median - self._smooth)
        self._last_time = now
        return self._smooth

    def _stand_baseline(self):
        if not self._stand:
            return None
        return float(np.percentile(
            [value for _, value in self._stand],
            self.BASELINE_PERCENTILE,
        ))

    def _push_stand(self, value, now):
        self._stand.append((now, value))
        while self._stand and now - self._stand[0][0] > self.BASELINE_WINDOW_SEC:
            self._stand.popleft()

    def _update_ready(self, value, now):
        if self._drop_since is None and value < self.READY_MIN_ANGLE_DEG:
            return

        baseline = self._stand_baseline()
        if baseline is None or baseline - value < self.START_DROP_DEG:
            if self._drop_since is None:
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
        self.rep_amplitude = max(0.0, baseline - value)
        self.rep_duration = 0.0
        self.bottom_reached = False

    def _track_minimum(self, value, now):
        if self._minimum is None or value < self._minimum:
            self._minimum = value
            self._minimum_time = now
        self.rep_min_angle = self._minimum
        if self._rep_baseline is not None:
            self.rep_amplitude = max(0.0, self._rep_baseline - self._minimum)
        if self._rep_start is not None:
            self.rep_duration = now - self._rep_start

    def _update_descent(self, value, now):
        if self.rep_amplitude < self.MIN_AMPLITUDE_DEG:
            return
        rise = value - self._minimum
        holding = now - self._minimum_time >= self.HOLD_AT_BOTTOM_SEC
        if rise >= self.TURN_RISE_DEG or holding:
            self._phase = self.BOTTOM
            self._bottom_since = now
            self._bottom_entry_min = self._minimum
            self.bottom_reached = True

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
            or rise >= self.ASCENT_RISE_DEG * 1.8
        ):
            self._phase = self.ASCENT
            self._maximum = value
            self._return_since = None

    def _update_ascent(self, value, now):
        self._maximum = value if self._maximum is None else max(self._maximum, value)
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

    def _finish(self, value, now):
        duration = now - self._rep_start
        self.rep_duration = duration
        completed = (
            self.bottom_reached
            and self.rep_amplitude >= self.MIN_AMPLITUDE_DEG
            and duration >= self.MIN_REP_SEC
        )
        self.rep_finished = completed
        self.rep_aborted = not completed
        if completed:
            self.last_rep_min_angle = float(self.rep_min_angle)
        self._to_ready(value, now)

    def _abort(self, value, now):
        self.rep_aborted = True
        self._to_ready(value, now)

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

    def _clear_motion(self):
        self._raw.clear()
        self._stand.clear()
        self._smooth = None
        self._last_time = None
        self._drop_since = None
        self._return_since = None
        self._rep_start = None
        self._rep_baseline = None
        self._minimum = None
        self._minimum_time = None
        self._bottom_entry_min = None
        self._bottom_since = None
        self._maximum = None
        self.rep_min_angle = None
        self.rep_amplitude = None
        self.rep_duration = None
        self.bottom_reached = False
