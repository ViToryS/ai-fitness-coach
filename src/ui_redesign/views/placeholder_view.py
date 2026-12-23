
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class PlaceholderView(QWidget):
    def __init__(self, title, description, parent=None):
        super().__init__(parent)

        self.setObjectName("PlaceholderView")

        content_frame = QFrame()
        content_frame.setStyleSheet("""
            QFrame {
                background-color: #1B1C3A;
                border: 1px solid #34356A;
                border-radius: 22px;
            }
        """)

        title_label = QLabel(title)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setStyleSheet("""
            color: #F4F3FF;
            font-size: 24pt;
            font-weight: 700;
            border: none;
        """)

        description_label = QLabel(description)
        description_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        description_label.setWordWrap(True)
        description_label.setMaximumWidth(460)
        description_label.setStyleSheet("""
            color: #A5A3CF;
            font-size: 11pt;
            border: none;
        """)

        status_label = QLabel("Раздел находится в разработке")
        status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        status_label.setStyleSheet("""
            color: #9FE8FF;
            font-size: 9pt;
            font-weight: 600;
            border: none;
        """)

        content_layout = QVBoxLayout(content_frame)
        content_layout.setContentsMargins(40, 50, 40, 50)
        content_layout.setSpacing(18)
        content_layout.addStretch()
        content_layout.addWidget(title_label)
        content_layout.addWidget(description_label, alignment=Qt.AlignmentFlag.AlignCenter)
        content_layout.addWidget(status_label)
        content_layout.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.addWidget(content_frame)
