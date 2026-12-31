from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.ui_redesign.widgets.text_fit import fit_text_height


class CounterRing(QWidget):
    SIZE = 118

    def __init__(self, parent=None):
        super().__init__(parent)
        self.value = "0"
        self.setFixedSize(self.SIZE, self.SIZE)

    def set_value(self, value):
        self.value = str(value)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        circle = QRectF(5, 5, self.SIZE - 10, self.SIZE - 10)
        painter.setPen(QPen(QColor(255, 255, 255, 110), 8))
        painter.drawEllipse(circle)

        font = QFont(self.font())
        font.setBold(True)
        font.setPixelSize(52 if len(self.value) <= 2 else 30)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(
            self.rect(),
            Qt.AlignmentFlag.AlignCenter,
            self.value,
        )


class RepetitionCard(QFrame):

    def __init__(self, title, value="0", description="", parent=None):
        super().__init__(parent)

        self.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Maximum,
        )
        self.title_label = QLabel(title)
        self.title_label.setStyleSheet("color: #FFFFFF; font-weight: 700;")
        self.ring = CounterRing()
        self.ring.set_value(value)
        self.description_label = QLabel(description)
        self.description_label.setWordWrap(True)
        self.description_label.setStyleSheet("color: #FFFFFF;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        layout.addWidget(
            self.title_label, 0, Qt.AlignmentFlag.AlignHCenter
        )
        layout.addWidget(self.ring, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.description_label)
        self.description_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.description_label.setMinimumHeight(36)

    def set_value(self, value):
        self.ring.set_value(value)

    def set_description(self, description):
        self.description_label.setText(description)
        self.fit()

    def fit(self):
        margins = self.layout().contentsMargins()
        width = self.width() - margins.left() - margins.right()
        fit_text_height(self.description_label, width)
        self.description_label.setMinimumHeight(
            max(self.description_label.minimumHeight(), 36)
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def set_title(self, title):
        self.title_label.setText(title)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor("#6D4BF5"))
        gradient.setColorAt(1, QColor("#1F7FB8"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(self.rect(), 22, 22)
