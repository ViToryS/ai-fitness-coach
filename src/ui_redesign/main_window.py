
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
)

from src.ui_redesign.controllers.training_controller import (
    TrainingController,
)
from src.ui_redesign.styles.theme import get_app_style
from src.ui_redesign.views.statistics_view import StatisticsView
from src.ui_redesign.views.settings_view import SettingsView
from src.ui_redesign.views.training_view import TrainingView
from src.ui_redesign.widgets.aurora_background import AuroraBackground
from src.ui_redesign.widgets.sidebar import Sidebar


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("AI-тренер")
        self.setMinimumSize(1100, 700)
        self.resize(1440, 900)

        self.setStyleSheet(get_app_style())

        self.current_section = "training"

        self._build_ui()

        self.training_controller = TrainingController(self)
        self.statistics_view.bind(self.training_controller.database)
        self.training_controller.session_saved.connect(
            self.statistics_view.refresh
        )

        self.sidebar.set_collapsed(
            self.training_controller.settings["sidebar_collapsed"]
        )
        self.sidebar.collapsed_changed.connect(self._save_sidebar_state)
        self.show_section("training")

    def _build_ui(self):
        central_widget = AuroraBackground()
        central_widget.setObjectName("MainContainer")
        self.setCentralWidget(central_widget)

        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.training_view = TrainingView()
        self.statistics_view = StatisticsView()
        self.settings_view = SettingsView()

        self.sidebar = Sidebar(
            [
                ("training", "Тренировка"),
                ("statistics", "Статистика"),
                ("settings", "Настройки"),
            ],
            diagnostics_panel=self.training_view.diagnostics_panel,
        )
        self.sidebar.section_selected.connect(self.show_section)
        root_layout.addWidget(self.sidebar)

        self.pages = QStackedWidget()
        self.pages.setObjectName("Pages")
        self.pages.addWidget(self.training_view)
        self.pages.addWidget(self.statistics_view)
        self.pages.addWidget(self.settings_view)

        root_layout.addWidget(self.pages, 1)

    def show_section(self, section_id):
        sections = {
            "training": self.training_view,
            "statistics": self.statistics_view,
            "settings": self.settings_view
        }

        if section_id not in sections:
            return

        self.current_section = section_id
        if section_id == "statistics":
            self.statistics_view.refresh()
        self.pages.setCurrentWidget(sections[section_id])
        self.sidebar.set_active(section_id)

    def _save_sidebar_state(self, collapsed):
        try:
            self.training_controller.settings.set(
                "sidebar_collapsed",
                collapsed,
            )
        except Exception as exc:
            self.training_view.add_diagnostic_message(
                f"Не удалось сохранить настройку: {exc}"
            )

    def closeEvent(self, event):
        self.training_controller.stop()
        super().closeEvent(event)
