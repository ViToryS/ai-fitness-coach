
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout


class MetricCard(QFrame):
    def __init__(
        self,
        title,
        value="—",
        description="",
        accent=False,
        parent=None
    ):
        super().__init__(parent)

        self.setObjectName("MetricCard")
        self.accent = accent

        self.setStyleSheet("""
            QFrame#MetricCard {
                background-color: #181B1E;
                border: 1px solid #292D31;
                border-radius: 12px;
            }
        """)

        self.title_label = QLabel(title)
        self.title_label.setStyleSheet("""
            color: #9AA3A9;
            font-size: 9pt;
            font-weight: 600;
        """)

        self.value_label = QLabel(str(value))
        self.value_label.setWordWrap(True)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        if accent:
            value_color = "#C5F36A"
        else:
            value_color = "#F1F3F4"

        self.value_label.setStyleSheet(f"""
            color: {value_color};
            font-size: 30pt;
            font-weight: 700;
        """)

        self.description_label = QLabel(description)
        self.description_label.setWordWrap(True)
        self.description_label.setStyleSheet("""
            color: #737B80;
            font-size: 9pt;
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.description_label)
        layout.addStretch()

    def set_value(self, value):
        self.value_label.setText(str(value))

    def set_description(self, description):
        self.description_label.setText(description)

    def set_title(self, title):
        self.title_label.setText(title)
