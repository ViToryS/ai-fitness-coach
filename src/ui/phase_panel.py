
import time

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QTextEdit,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QColor,
    QPalette,
    QTextCharFormat,
    QTextCursor,
)


class PhasePanel(QWidget):
    """Показывает текущую фазу, повторения и историю анализа."""

    def __init__(self):
        super().__init__()

        self.current_phase = None
        self.phase_start_time = None
        self.active_error_code = None
        self.repetition_count = 0

        self.setMinimumWidth(240)
        self.setMaximumWidth(300)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        title = QLabel("Текущая фаза")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(
            "font-size: 14px; font-weight: bold;"
        )

        self.phase_label = QLabel("Ожидание упражнения")
        self.phase_label.setAlignment(Qt.AlignCenter)
        self.phase_label.setWordWrap(True)
        self.phase_label.setMinimumHeight(90)
        self.phase_label.setStyleSheet("""
            QLabel {
                font-size: 18px;
                font-weight: bold;
                padding: 12px;
                border: 1px solid #777;
                border-radius: 8px;
            }
        """)

        self.repetition_label = QLabel("Повторения: 0")
        self.repetition_label.setAlignment(Qt.AlignCenter)
        self.repetition_label.setStyleSheet("""
            QLabel {
                font-size: 18px;
                font-weight: bold;
                padding: 10px;
                border: 1px solid #777;
                border-radius: 8px;
            }
        """)

        history_title = QLabel("История фаз")
        history_title.setStyleSheet(
            "font-size: 14px; font-weight: bold;"
        )

        self.history = QTextEdit()
        self.history.setReadOnly(True)
        self.history.setPlaceholderText(
            "Здесь будут отображаться пройденные фазы и ошибки"
        )
        self.history.setStyleSheet("""
            QTextEdit {
                font-size: 13px;
                padding: 5px;
                border: 1px solid #777;
                border-radius: 6px;
            }
        """)

        layout.addWidget(title)
        layout.addWidget(self.phase_label)
        layout.addWidget(self.repetition_label)
        layout.addWidget(history_title)
        layout.addWidget(self.history, stretch=1)

    def _append_history_line(self, text: str, color=None):
        cursor = self.history.textCursor()
        cursor.movePosition(QTextCursor.End)

        text_format = QTextCharFormat()
        text_color = (
            QColor(color)
            if color is not None
            else self.history.palette().color(QPalette.Text)
        )
        text_format.setForeground(text_color)

        cursor.insertText(text, text_format)
        cursor.insertBlock()

        self.history.setTextCursor(cursor)
        self.history.ensureCursorVisible()

    def _set_neutral_style(self):
        self.phase_label.setStyleSheet("""
            QLabel {
                font-size: 18px;
                font-weight: bold;
                padding: 12px;
                border: 1px solid #777;
                border-radius: 8px;
            }
        """)

    def _set_error_style(self):
        self.phase_label.setStyleSheet("""
            QLabel {
                font-size: 18px;
                font-weight: bold;
                padding: 12px;
                border: 2px solid #D93025;
                border-radius: 8px;
                background-color: #FCE8E6;
                color: #B3261E;
            }
        """)

    def set_phase(self, phase: str):
        now = time.monotonic()

        if phase == self.current_phase:
            return

        if (
            self.current_phase is not None
            and self.phase_start_time is not None
        ):
            duration = now - self.phase_start_time
            self._append_history_line(
                f"{self.current_phase} – {duration:.2f} сек."
            )

        self.current_phase = phase
        self.phase_start_time = now

        if self.active_error_code is None:
            self.phase_label.setText(phase)
            self._set_neutral_style()

    def set_session_status(
        self,
        message: str,
        state: str,
        countdown: int,
    ):
        if state == "repetition":
            self.repetition_count = countdown
            self.repetition_label.setText(
                f"Повторения: {self.repetition_count}"
            )
            self._append_history_line(
                f"Засчитано повторение №{self.repetition_count}",
                "#188038",
            )
            return

        if self.active_error_code is not None:
            return

        self.phase_label.setText(message)

        if state == "ready":
            self.phase_label.setStyleSheet("""
                QLabel {
                    font-size: 18px;
                    font-weight: bold;
                    padding: 12px;
                    border: 1px solid #188038;
                    border-radius: 8px;
                    background-color: #E6F4EA;
                    color: #137333;
                }
            """)
        else:
            self.phase_label.setStyleSheet("""
                QLabel {
                    font-size: 18px;
                    font-weight: bold;
                    padding: 12px;
                    border: 1px solid #D93025;
                    border-radius: 8px;
                    background-color: #FCE8E6;
                    color: #B3261E;
                }
            """)

    def set_technique_error(
        self,
        code: str,
        message: str,
        value: float,
        unit: str,
        viewpoint: str,
    ):
        if self.active_error_code == code:
            return

        self.active_error_code = code
        self.phase_label.setText(message)
        self._set_error_style()

        self._append_history_line(
            f"ОШИБКА: {message} "
            f"({value:.1f} {unit}; ракурс: {viewpoint})",
            "#D93025",
        )

    def clear_technique_error(self, code: str):
        if self.active_error_code != code:
            return

        self.active_error_code = None

        self._append_history_line(
            "Ошибка устранена",
            "#188038",
        )

        if self.current_phase is not None:
            self.phase_label.setText(self.current_phase)

        self._set_neutral_style()

    def add_viewpoint(self, viewpoint: str, count: int):
        self._append_history_line(
            f"Ракурс: {viewpoint} ({count})",
            "#3989D6",
        )

    def reset(self):
        self.current_phase = None
        self.phase_start_time = None
        self.active_error_code = None
        self.repetition_count = 0

        self.phase_label.setText("Ожидание упражнения")
        self.repetition_label.setText("Повторения: 0")
        self._set_neutral_style()

    def begin_session(
        self,
        source_name: str,
        exercise_name: str,
    ):
        if self.history.toPlainText():
            self._append_history_line("")
            self._append_history_line(
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
            )
            self._append_history_line("")

        self._append_history_line(f"Источник: {source_name}")
        self._append_history_line(f"Упражнение: {exercise_name}")
        self._append_history_line("")

        self.reset()

    def begin_video(self, video_name: str):
        self.begin_session(video_name, "Приседания")
