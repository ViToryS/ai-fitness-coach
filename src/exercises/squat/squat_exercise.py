
from src.exercises.base.exercise import Exercise
from src.exercises.base.exercise_analyzer import ExerciseAnalyzer
from src.exercises.squat.squat_session_analyzer import (
    SquatSessionAnalyzer,
)
from src.models.viewpoint import Viewpoint


class SquatExercise(Exercise):

    @property
    def id(self) -> str:
        return "squat"

    @property
    def name(self) -> str:
        return "Приседания"

    @property
    def description(self) -> str:
        return "Анализ техники выполнения приседаний."

    @property
    def supported_viewpoints(self) -> list[Viewpoint]:
        return [
            Viewpoint.FRONT,
            Viewpoint.SIDE,
            Viewpoint.DIAGONAL,
        ]

    def create_analyzer(self) -> ExerciseAnalyzer:
        return ExerciseAnalyzer(
            analyzers=[
                SquatSessionAnalyzer(),
            ]
        )
