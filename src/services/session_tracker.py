import time
from datetime import datetime

from src.services.quality import average_score, hold_score, repetition_score


def parse_duration(text):
    seconds = 0

    for part in text.split(":"):
        seconds = seconds * 60 + int(part)

    return seconds


class SessionTracker:

    def __init__(
        self,
        exercise_code,
        exercise_name,
        rules,
        settings,
        clock=None,
    ):
        self._clock = clock or time.monotonic
        self.exercise_code = exercise_code
        self.exercise_name = exercise_name
        self.settings = dict(settings)
        self.count_with_errors = settings["count_reps_with_errors"]
        self.continuous = {
            rule["code"]
            for rule in rules
            if rule.get("evaluation_mode") == "continuous"
        }
        self.after_rep = {
            rule["code"] for rule in rules if rule.get("after_rep")
        }
        self.point_rules = {
            rule["code"]: rule["measurement_phase"]
            for rule in rules
            if rule.get("evaluation_mode", "single") == "single"
        }
        self._samples = []
        self._moving = False
        self.auto_finished = False
        self.settle_sec = 0.8 if self.after_rep else 0.0
        self.started_at = self._now()
        self._started = self._clock()
        self.counted = 0
        self.repetitions = []
        self.deviations = []
        self.hold_sec = 0
        self.correct_hold_sec = 0
        self._active = {}
        self._current = []
        self._pending = None

    @staticmethod
    def _now():
        return datetime.now().isoformat(timespec="seconds")

    def error_detected(self, code, name, value, unit):
        item = {
            "code": code,
            "name": name,
            "value": float(value),
            "unit": unit,
            "occurred_at": self._now(),
            "duration_sec": None,
            "rep_no": None,
            "started": self._clock(),
        }
        self.deviations.append(item)
        self._active[code] = item

        if self._pending is not None and code in self.after_rep:
            self._pending["errors"].append(item)
        else:
            self._current.append(item)

    def error_cleared(self, code):
        item = self._active.pop(code, None)

        if item is not None:
            item["duration_sec"] = round(self._clock() - item["started"], 2)

    def movement_started(self):
        self._current = []
        self._samples = []
        self._moving = True

    def sample(self, violating, phase):
        if self._moving:
            self._samples.append((self._clock(), phase, tuple(violating)))

    def repetition_performed(self) -> list:
        results = self.poll(force=True)
        errors = list(self._current)

        for code, item in self._active.items():
            if code in self.continuous and item not in errors:
                errors.append(item)

        self._current = []
        self._pending = {
            "errors": errors,
            "time": self._clock(),
            "ended_at": self._now(),
            "samples": self._samples,
        }
        self._samples = []
        self._moving = False
        return results + self.poll()

    def poll(self, force=False) -> list:
        pending = self._pending

        if pending is None:
            return []

        if not force and self._clock() - pending["time"] < self.settle_sec:
            return []

        self._pending = None
        has_errors = bool(pending["errors"])
        counted = self.count_with_errors or not has_errors

        if counted:
            self.counted += 1

        number = len(self.repetitions) + 1

        for item in pending["errors"]:
            item["rep_no"] = number

        result = {
            "number": number,
            "counted": counted,
            "has_errors": has_errors,
            "total": self.counted,
            "ended_at": pending["ended_at"],
            "score": repetition_score(
                pending["samples"],
                pending["errors"],
                self.point_rules,
                pending["time"],
            ),
        }
        self.repetitions.append(result)
        return [result]

    def hold_time(self, total_text, correct_text):
        self.hold_sec = parse_duration(total_text)
        self.correct_hold_sec = parse_duration(correct_text)

    @property
    def is_empty(self):
        return not (self.repetitions or self.hold_sec or self.deviations)

    def average_score(self):
        if self.exercise_code == "plank":
            return hold_score(self.hold_sec, self.correct_hold_sec)

        return average_score(rep["score"] for rep in self.repetitions)

    def finish(self) -> dict:
        self.poll(force=True)

        for code in list(self._active):
            self.error_cleared(code)

        return {
            "exercise_code": self.exercise_code,
            "exercise_name": self.exercise_name,
            "settings": self.settings,
            "started_at": self.started_at,
            "ended_at": self._now(),
            "duration_sec": round(self._clock() - self._started, 1),
            "rep_count": self.counted,
            "reps_with_errors": sum(
                rep["has_errors"] for rep in self.repetitions
            ),
            "hold_sec": self.hold_sec,
            "correct_hold_sec": self.correct_hold_sec,
            "repetitions": self.repetitions,
            "deviations": self.deviations,
            "avg_score": self.average_score(),
            "auto_finished": self.auto_finished,
        }
