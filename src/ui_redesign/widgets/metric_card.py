
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from src.ui_redesign.widgets.text_fit import fit_text_height


class MetricCard(QFrame):
    def __init__(
        self,
        title,
        value="–",
        description="",
        accent=False,
        parent=None
    ):
        super().__init__(parent)

        self.setObjectName("MetricCard")
        self.accent = accent

        self.setStyleSheet("""
            QFrame#MetricCard {
                background-color: #1B1C3A;
                border: 1px solid #34356A;
                border-radius: 20px;
            }
        """)

        self.title_label = QLabel(title)
        self.title_label.setStyleSheet("""
            color: #A5A3CF;
            font-size: 9pt;
            font-weight: 600;
        """)

        self.value_label = QLabel(str(value))
        self.value_label.setWordWrap(True)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        if accent:
            value_color = "#9FE8FF"
        else:
            value_color = "#F4F3FF"

        self.value_label.setStyleSheet(f"""
            color: {value_color};
            font-size: 30pt;
            font-weight: 700;
        """)

        self.description_label = QLabel(description)
        self.description_label.setWordWrap(True)
        self.description_label.setStyleSheet("""
            color: #A5A3CF;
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
        self.fit()

    def set_description(self, description):
        self.description_label.setText(description)
        self.fit()

    def fit(self):
        margins = self.layout().contentsMargins()
        width = self.width() - margins.left() - margins.right() - 2

        for label in (self.value_label, self.description_label):
            label.ensurePolished()
            fit_text_height(label, width)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def set_title(self, title):
        self.title_label.setText(title)
