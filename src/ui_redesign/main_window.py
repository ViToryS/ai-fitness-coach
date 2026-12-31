
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
)

from src.infra.config_manager import load_camera_index, save_camera_index
from src.ui_redesign.controllers.training_controller import (
    TrainingController,
)
from src.ui_redesign.dialogs.first_run_wizard import FirstRunWizard
from src.ui_redesign.dialogs.help_dialog import HelpDialog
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
        self._fit_to_screen()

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
        self.sidebar.help_requested.connect(self.show_help)
        self._add_shortcuts()
        self.show_section("training")

    def _fit_to_screen(self):
        available = QGuiApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(
            min(1024, available.width()),
            min(600, available.height() - 40),
        )
        self.resize(
            min(1440, available.width()),
            min(900, available.height() - 40),
        )

    def _add_shortcuts(self):
        self.help_shortcut = QShortcut(
            QKeySequence(Qt.Key.Key_F1), self
        )
        self.help_shortcut.activated.connect(self.show_help)
        self.session_shortcut = QShortcut(
            QKeySequence(Qt.Key.Key_Space), self
        )
        self.session_shortcut.setAutoRepeat(False)
        self.session_shortcut.activated.connect(
            self.training_controller.toggle_session
        )

    def show_help(self):
        dialog = HelpDialog(self)
        dialog.wizard_requested.connect(self.show_first_run)
        dialog.exec()

    def show_first_run_if_needed(self):
        if not self.training_controller.settings["first_run_completed"]:
            self.show_first_run()

    def show_first_run(self):
        video = self.training_controller.video

        if video is not None and video.isRunning():
            return

        wizard = FirstRunWizard(load_camera_index(), self)

        if wizard.exec() != QDialog.DialogCode.Accepted:
            return

        camera = wizard.selected_camera()

        if camera is not None:
            save_camera_index(int(camera))
            self.training_controller.refresh_cameras()

        try:
            self.training_controller.settings.set("first_run_completed", True)
        except Exception as exc:
            self.training_view.show_notice(
                f"Не удалось сохранить настройку: {exc}"
            )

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
        if hasattr(self, "session_shortcut"):
            self.session_shortcut.setEnabled(section_id == "training")
        self.sidebar.set_active(section_id)

    def _save_sidebar_state(self, collapsed):
        try:
            self.training_controller.settings.set(
                "sidebar_collapsed",
                collapsed,
            )
        except Exception as exc:
            self.training_view.show_notice(
                f"Не удалось сохранить настройку: {exc}"
            )

    def closeEvent(self, event):
        self.training_controller.stop()
        super().closeEvent(event)
