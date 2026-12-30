from __future__ import annotations

import time
from collections import deque

import numpy as np


class PlankPhaseAlgorithm:
    """Отделяет распознавание планки от проверки качества её выполнения."""

    READY = "READY"
    HOLD = "HOLD"
    NO_POSE = "NO_POSE"

    def __init__(self, clock=None, config=None):
        self._clock = clock or time.monotonic
        self._apply_config(config or {})
        self.reset()

    def _apply_config(self, config):
        defaults = {
            "body_axis_enter_max_angle_deg": 32.0,
            "body_axis_exit_max_angle_deg": 42.0,
            "initial_confirm_sec": 0.2,
            "enter_hold_sec": 0.45,
            "exit_hold_sec": 0.55,
            "lost_timeout": 1.0,
            "smoothing_window": 5,
        }
        unknown = set(config) - set(defaults)
        if unknown:
            raise ValueError(
                "Неизвестные параметры планки: "
                + ", ".join(sorted(unknown))
            )
        defaults.update(config)
        for key, value in defaults.items():
            setattr(self, key.upper(), value)

        if self.BODY_AXIS_ENTER_MAX_ANGLE_DEG >= self.BODY_AXIS_EXIT_MAX_ANGLE_DEG:
            raise ValueError("Порог выхода должен быть выше порога входа")
        if int(self.SMOOTHING_WINDOW) < 1:
            raise ValueError("smoothing_window должен быть положительным")

    def reset(self):
        self._phase = self.NO_POSE
        self._last_valid_time = None
        self._candidate_phase = None
        self._candidate_since = None
        self._history = deque(maxlen=int(self.SMOOTHING_WINDOW))

    @property
    def phase(self):
        return self._phase

    def update(self, metrics):
        now = self._clock()

        if not isinstance(metrics, dict):
            return self._handle_missing_pose(now)

        axis_angle = metrics.get("body_axis_angle_deg")
        if not self._valid_number(axis_angle):
            return self._handle_missing_pose(now)

        self._last_valid_time = now
        self._history.append(float(axis_angle))
        smoothed_angle = float(np.median(tuple(self._history)))
        target_phase = self._target_phase(smoothed_angle)

        if target_phase is None:
            self._clear_candidate()
            return self._phase

        return self._update_phase(target_phase, now)

    def _target_phase(self, axis_angle):
        enter_position = (
            axis_angle <= self.BODY_AXIS_ENTER_MAX_ANGLE_DEG
        )
        exit_position = (
            axis_angle > self.BODY_AXIS_EXIT_MAX_ANGLE_DEG
        )

        if self._phase == self.HOLD:
            return self.READY if exit_position else self.HOLD

        if self._phase == self.READY:
            return self.HOLD if enter_position else self.READY

        return self.HOLD if enter_position else self.READY

    def _update_phase(self, target_phase, now):
        if target_phase == self._phase:
            self._clear_candidate()
            return self._phase

        if target_phase != self._candidate_phase:
            self._candidate_phase = target_phase
            self._candidate_since = now
            return self._phase

        required_time = self.INITIAL_CONFIRM_SEC
        if self._phase == self.HOLD:
            required_time = self.EXIT_HOLD_SEC
        elif target_phase == self.HOLD:
            required_time = self.ENTER_HOLD_SEC

        if self._candidate_since is None:
            self._candidate_since = now
            return self._phase

        if now - self._candidate_since < required_time:
            return self._phase

        self._phase = target_phase
        self._clear_candidate()
        return self._phase

    def _handle_missing_pose(self, now):
        self._clear_candidate()
        if self._last_valid_time is None:
            return self._phase

        if now - self._last_valid_time >= self.LOST_TIMEOUT:
            self._phase = self.NO_POSE
            self._last_valid_time = None
            self._history.clear()

        return self._phase

    @staticmethod
    def _valid_number(value):
        if value is None or isinstance(value, bool):
            return False
        try:
            return bool(np.isfinite(float(value)))
        except (TypeError, ValueError):
            return False

    def _clear_candidate(self):
        self._candidate_phase = None
        self._candidate_since = None

    def close(self):
        self.reset()
