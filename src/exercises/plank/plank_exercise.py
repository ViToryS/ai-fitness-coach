from src.exercises.base.exercise import Exercise
from src.exercises.base.exercise_analyzer import ExerciseAnalyzer
from src.exercises.plank.plank_session_analyzer import PlankSessionAnalyzer
from src.models.viewpoint import Viewpoint


class PlankExercise(Exercise):
    @property
    def id(self) -> str:
        return "plank"

    @property
    def name(self) -> str:
        return "Планка на предплечьях"

    @property
    def description(self) -> str:
        return "Контроль удержания планки и положения рук и таза."

    @property
    def supported_viewpoints(self) -> list[Viewpoint]:
        return [
            Viewpoint.SIDE,
            Viewpoint.DIAGONAL,
            Viewpoint.FRONT,
        ]

    def create_analyzer(self) -> ExerciseAnalyzer:
        return ExerciseAnalyzer(
            analyzers=[PlankSessionAnalyzer()]
        )
