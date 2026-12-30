from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import QWidget

from src.ui_redesign.styles.theme import COLORS


class AuroraBackground(QWidget):

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(COLORS["background"]))

        for x, color in (
            (0.12, COLORS["glow_violet"]),
            (0.95, COLORS["glow_teal"]),
        ):
            gradient = QRadialGradient(
                QPointF(self.width() * x, 0),
                max(self.width() * 0.5, 1),
            )
            start = QColor(color)
            end = QColor(color)
            end.setAlpha(0)
            gradient.setColorAt(0, start)
            gradient.setColorAt(1, end)
            painter.fillRect(self.rect(), gradient)
