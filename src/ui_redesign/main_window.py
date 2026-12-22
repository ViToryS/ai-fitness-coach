
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget
)

from src.ui_redesign.controllers.training_controller import (
    TrainingController,
)
from src.ui_redesign.styles.theme import get_app_style
from src.ui_redesign.views.placeholder_view import PlaceholderView
from src.ui_redesign.views.training_view import TrainingView


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("AI-тренер")
        self.setMinimumSize(1100, 700)
        self.resize(1440, 900)

        self.setStyleSheet(get_app_style())

        self.navigation_buttons = {}
        self.current_section = "training"

        self._build_ui()

        self.training_controller = TrainingController(self)

        self.show_section("training")

    def _build_ui(self):
        central_widget = QWidget()
        central_widget.setObjectName("MainContainer")
        self.setCentralWidget(central_widget)

        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.sidebar = self._create_sidebar()
        root_layout.addWidget(self.sidebar)

        self.pages = QStackedWidget()
        self.pages.setObjectName("Pages")

        self.training_view = TrainingView()
        self.statistics_view = PlaceholderView(
            "Статистика",
            "Здесь будут отображаться результаты тренировок и динамика прогресса."
        )
        self.settings_view = PlaceholderView(
            "Настройки",
            "Здесь будут доступны параметры приложения и настройки упражнений."
        )

        self.pages.addWidget(self.training_view)
        self.pages.addWidget(self.statistics_view)
        self.pages.addWidget(self.settings_view)

        root_layout.addWidget(self.pages, 1)

    def _create_sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 24, 16, 20)
        layout.setSpacing(10)

        logo_label = QLabel("AI-ТРЕНЕР")
        logo_label.setStyleSheet("""
            color: #C5F36A;
            font-size: 15pt;
            font-weight: 800;
            letter-spacing: 1px;
            padding: 4px 8px;
        """)

        subtitle_label = QLabel("КОНТРОЛЬ ТЕХНИКИ")
        subtitle_label.setStyleSheet("""
            color: #737B80;
            font-size: 7pt;
            font-weight: 700;
            letter-spacing: 1px;
            padding: 0 8px;
        """)

        layout.addWidget(logo_label)
        layout.addWidget(subtitle_label)
        layout.addSpacing(36)

        navigation_label = QLabel("МЕНЮ")
        navigation_label.setStyleSheet("""
            color: #737B80;
            font-size: 8pt;
            font-weight: 700;
            letter-spacing: 1px;
            padding: 0 8px;
        """)

        layout.addWidget(navigation_label)

        navigation_items = [
            ("training", "Тренировка"),
            ("statistics", "Статистика"),
            ("settings", "Настройки")
        ]

        for section_id, title in navigation_items:
            button = QPushButton(title)
            button.setObjectName("NavigationButton")
            button.setCheckable(True)
            button.setMinimumHeight(44)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda checked=False, section=section_id:
                self.show_section(section)
            )

            layout.addWidget(button)
            self.navigation_buttons[section_id] = button

        layout.addStretch()

        version_label = QLabel("MVP · Версия 0.1")
        version_label.setStyleSheet("""
            color: #596168;
            font-size: 8pt;
            padding: 4px 8px;
        """)

        layout.addWidget(version_label)

        return sidebar

    def show_section(self, section_id):
        sections = {
            "training": self.training_view,
            "statistics": self.statistics_view,
            "settings": self.settings_view
        }

        if section_id not in sections:
            return

        self.current_section = section_id
        self.pages.setCurrentWidget(sections[section_id])

        for button_id, button in self.navigation_buttons.items():
            is_active = button_id == section_id
            button.setChecked(is_active)

            if is_active:
                button.setStyleSheet("""
                    QPushButton {
                        background-color: #343D32;
                        color: #C5F36A;
                        border: 1px solid #48563A;
                        border-radius: 8px;
                        text-align: left;
                        padding: 9px 14px;
                        font-weight: 700;
                    }
                """)
            else:
                button.setStyleSheet("""
                    QPushButton {
                        background-color: transparent;
                        color: #9AA3A9;
                        border: 1px solid transparent;
                        border-radius: 8px;
                        text-align: left;
                        padding: 9px 14px;
                        font-weight: 600;
                    }
                    QPushButton:hover {
                        background-color: #252A2E;
                        color: #F1F3F4;
                    }
                """)

    def closeEvent(self, event):
        self.training_controller.stop()
        super().closeEvent(event)
