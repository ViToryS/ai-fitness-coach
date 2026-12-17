
from PySide6.QtWidgets import QFrame, QLabel, QPlainTextEdit, QVBoxLayout


class DiagnosticsPanel(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.setObjectName("DiagnosticsPanel")
        self.setStyleSheet("""
            QFrame#DiagnosticsPanel {
                background-color: #181B1E;
                border: 1px solid #292D31;
                border-radius: 10px;
            }
        """)

        self.title_label = QLabel("ДИАГНОСТИКА")
        self.title_label.setStyleSheet("""
            color: #737B80;
            font-size: 8pt;
            font-weight: 700;
            letter-spacing: 1px;
        """)

        self.log_output = QPlainTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumBlockCount(300)
        self.log_output.setPlaceholderText("Сообщения появятся во время тренировки")
        self.log_output.setStyleSheet("""
            QPlainTextEdit {
                background-color: transparent;
                color: #9AA3A9;
                border: none;
                font-family: Consolas;
                font-size: 9pt;
                selection-background-color: #343D32;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        layout.addWidget(self.title_label)
        layout.addWidget(self.log_output)

    def add_message(self, message):
        self.log_output.appendPlainText(str(message))

    def clear(self):
        self.log_output.clear()
