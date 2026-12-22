from src.exercises.base.exercise import Exercise
from src.exercises.base.exercise_analyzer import ExerciseAnalyzer
from src.exercises.push_up.push_up_session_analyzer import PushUpSessionAnalyzer
from src.models.viewpoint import Viewpoint


class PushUpExercise(Exercise):
    @property
    def id(self) -> str:
        return "push_up"

    @property
    def name(self) -> str:
        return "Отжимания"

    @property
    def description(self) -> str:
        return "Анализ фаз и техники выполнения отжиманий."

    @property
    def supported_viewpoints(self) -> list[Viewpoint]:
        return [Viewpoint.FRONT, Viewpoint.SIDE, Viewpoint.DIAGONAL]

    def create_analyzer(self) -> ExerciseAnalyzer:
        return ExerciseAnalyzer(
            analyzers=[PushUpSessionAnalyzer()]
        )
