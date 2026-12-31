from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.ui_redesign.help_content import HELP_SECTIONS, WARNING_TEXT


class HelpDialog(QDialog):
    wizard_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Справка")
        self.setMinimumSize(620, 560)
        self.setStyleSheet("QDialog { background-color: #15162F; }")

        content = QWidget()
        body = QVBoxLayout(content)
        body.setSpacing(8)

        for title, lines in HELP_SECTIONS:
            heading = QLabel(title)
            heading.setStyleSheet(
                "color: #9FE8FF; font-size: 13pt; font-weight: 700;"
            )
            body.addWidget(heading)

            for line in lines:
                label = QLabel(f"•  {line}")
                label.setWordWrap(True)
                body.addWidget(label)

            body.addSpacing(10)

        warning = QLabel(WARNING_TEXT)
        warning.setWordWrap(True)
        warning.setObjectName("Muted")
        body.addWidget(warning)
        body.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(content)

        wizard_button = QPushButton("Показать мастер первого запуска")
        wizard_button.clicked.connect(self._request_wizard)
        close_button = QPushButton("Закрыть")
        close_button.setObjectName("PrimaryButton")
        close_button.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addWidget(wizard_button)
        buttons.addStretch()
        buttons.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.addWidget(scroll, 1)
        layout.addLayout(buttons)

    def _request_wizard(self):
        self.accept()
        self.wizard_requested.emit()
