from src.exercises.base.analysis_event import AnalysisEvent
from src.exercises.base.frame_analyzer import FrameAnalyzer


class ExerciseAnalyzer:

    def __init__(self, analyzers: list[FrameAnalyzer]):
        if not analyzers:
            raise ValueError(
                "Для упражнения необходим хотя бы один анализатор."
            )

        self._analyzers = tuple(analyzers)

    def set_world_landmarks(self, landmarks) -> None:
        for analyzer in self._analyzers:
            setter = getattr(
                analyzer,
                "set_world_landmarks",
                None,
            )

            if callable(setter):
                setter(landmarks)

    def set_confirmation_sec(self, value: float) -> None:
        for analyzer in self._analyzers:
            technique = getattr(analyzer, "technique_analyzer", None)

            if technique is not None:
                technique.set_confirmation_sec(value)

    def violating_codes(self) -> list:
        codes = set()

        for analyzer in self._analyzers:
            technique = getattr(analyzer, "technique_analyzer", None)

            if technique is not None:
                codes.update(technique.violating)

        return sorted(codes)

    def highlight_aliases(self) -> dict:
        aliases = {}

        for analyzer in self._analyzers:
            getter = getattr(analyzer, "highlight_aliases", None)

            if callable(getter):
                aliases.update(getter())

        return aliases

    def update(self, landmarks, frame_shape) -> list[AnalysisEvent]:
        events = []

        for analyzer in self._analyzers:
            events.extend(
                analyzer.update(landmarks, frame_shape)
            )

        return events

    def reset(self) -> None:
        for analyzer in self._analyzers:
            analyzer.reset()