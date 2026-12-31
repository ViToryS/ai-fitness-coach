from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QRadialGradient
from PySide6.QtWidgets import QWidget
BASE_COLORS = ("#08152B", "#070C18", "#051A1E")

GLOWS = (
    (0.04, 0.05, 0.45, "#1E4A8C", 180),
    (0.02, 1.00, 0.40, "#123A6B", 150),
    (0.96, 0.00, 0.50, "#0B5C5A", 160),
    (0.68, 1.08, 0.45, "#0E4560", 110),
)


class AuroraBackground(QWidget):

    def paintEvent(self, event):
        painter = QPainter(self)
        base = QLinearGradient(0, 0, self.width(), self.height())

        for position, color in zip((0.0, 0.5, 1.0), BASE_COLORS):
            base.setColorAt(position, QColor(color))

        painter.fillRect(self.rect(), base)

        for x, y, radius, color, alpha in GLOWS:
            gradient = QRadialGradient(
                QPointF(self.width() * x, self.height() * y),
                max(self.width() * radius, 1),
            )
            start = QColor(color)
            start.setAlpha(alpha)
            end = QColor(color)
            end.setAlpha(0)
            gradient.setColorAt(0, start)
            gradient.setColorAt(1, end)
            painter.fillRect(self.rect(), gradient)
