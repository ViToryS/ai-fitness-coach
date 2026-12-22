
class SquatProfile:
    """Адаптер конфигурации приседания."""

    PHASE_PARAMETERS = {
        "median_window",
        "ema_tau_sec",
        "baseline_window_sec",
        "baseline_percentile",
        "start_drop_deg",
        "start_confirm_sec",
        "cancel_drop_deg",
        "min_amplitude_deg",
        "turn_rise_deg",
        "hold_at_bottom_sec",
        "ascent_rise_deg",
        "ascent_force_rise_deg",
        "bottom_min_show_sec",
        "deeper_deg",
        "bounce_deg",
        "return_tolerance_deg",
        "return_confirm_sec",
        "min_rep_sec",
        "max_rep_sec",
        "lost_timeout",
    }

    def __init__(self, data: dict):
        self.data = data
        self._validate()

    def _validate(self):
        required_sections = {
            "profile",
            "pose_requirements",
            "readiness",
            "viewpoint_policy",
            "phases",
            "technical_states",
            "phase_transitions",
            "phase_detection",
            "depth_check",
            "tracking",
        }

        missing = required_sections - self.data.keys()

        if missing:
            raise ValueError(
                "В профиле приседания отсутствуют разделы: "
                + ", ".join(sorted(missing))
            )

        phase_config = self.data["phase_detection"]

        missing_parameters = (
            self.PHASE_PARAMETERS - phase_config.keys()
        )

        unknown_parameters = (
            phase_config.keys() - self.PHASE_PARAMETERS
        )

        if missing_parameters:
            raise ValueError(
                "Не заданы параметры фаз: "
                + ", ".join(sorted(missing_parameters))
            )

        if unknown_parameters:
            raise ValueError(
                "Неизвестные параметры фаз: "
                + ", ".join(sorted(unknown_parameters))
            )

        for name, value in phase_config.items():
            if isinstance(value, bool) or not isinstance(
                value, (int, float)
            ):
                raise ValueError(
                    f"Некорректное значение параметра {name}"
                )

        if phase_config["median_window"] < 1:
            raise ValueError("median_window должен быть больше нуля")

        if not 0 <= phase_config["baseline_percentile"] <= 100:
            raise ValueError(
                "baseline_percentile должен быть в диапазоне 0..100"
            )

        if phase_config["ema_tau_sec"] <= 0:
            raise ValueError("ema_tau_sec должен быть больше нуля")

        if (
            phase_config["max_rep_sec"]
            <= phase_config["min_rep_sec"]
        ):
            raise ValueError(
                "max_rep_sec должен быть больше min_rep_sec"
            )

        depth = self.data["depth_check"]

        if depth["violation"]["operator"] != "greater_than":
            raise ValueError(
                "Для текущей проверки глубины поддерживается "
                "оператор greater_than"
            )

        if depth["violation"]["value"] <= 0:
            raise ValueError(
                "Порог глубины должен быть больше нуля"
            )

        if depth["display_hold_sec"] < 0:
            raise ValueError(
                "display_hold_sec не может быть отрицательным"
            )

        viewpoints = self.data["viewpoint_policy"]["viewpoints"]

        required_viewpoints = {
            "front",
            "side",
            "diagonal",
        }

        if set(viewpoints) != required_viewpoints:
            raise ValueError(
                "Профиль должен содержать front, side и diagonal"
            )

    @property
    def profile(self) -> dict:
        return self.data["profile"]

    @property
    def pose_requirements(self) -> dict:
        return self.data["pose_requirements"]

    @property
    def readiness(self) -> dict:
        return self.data["readiness"]

    @property
    def viewpoint_policy(self) -> dict:
        return self.data["viewpoint_policy"]

    @property
    def phases(self) -> list:
        return self.data["phases"]

    @property
    def technical_states(self) -> list:
        return self.data["technical_states"]

    @property
    def phase_transitions(self) -> list:
        return self.data["phase_transitions"]

    @property
    def phase_detection(self) -> dict:
        return self.data["phase_detection"]

    @property
    def depth_check(self) -> dict:
        return self.data["depth_check"]

    @property
    def tracking(self) -> dict:
        return self.data["tracking"]
