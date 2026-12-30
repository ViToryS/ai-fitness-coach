from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.services.quality import grade

HISTORY_LIMIT = 50

TABLE_STYLE = """
    QTableWidget {
        background-color: #1B1C3A;
        color: #F4F3FF;
        gridline-color: #34356A;
        border: 1px solid #34356A;
        border-radius: 12px;
        selection-background-color: #3A2F85;
    }
    QHeaderView::section {
        background-color: #26274A;
        color: #A5A3CF;
        border: none;
        padding: 6px;
    }
"""


class StatisticsView(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.database = None
        self.sessions = []

        title = QLabel("Статистика")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Оценка выполнения по подходам")
        subtitle.setObjectName("Muted")

        self.last_label = QLabel()
        self.last_label.setWordWrap(True)

        self.sets_table = self._table(
            ["Дата", "Упражнение", "Подход", "Результат", "С ошибками", "Оценка"]
        )
        self.sets_table.itemSelectionChanged.connect(self._show_details)

        self.details_title = QLabel()
        self.details_title.setWordWrap(True)
        self.reps_table = self._table(["Повторение", "Оценка", "Ошибки"])
        self.reps_table.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection
        )

        hint = QLabel(
            "Оценка 0–100 показывает долю времени повторения с правильной техникой: "
            "85–100 хорошо, 60–84 средне, меньше 60 плохо."
        )
        hint.setObjectName("Muted")
        hint.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self.last_label)
        layout.addWidget(self.sets_table, 3)
        layout.addWidget(self.details_title)
        layout.addWidget(self.reps_table, 2)
        layout.addWidget(hint)

    def _table(self, headers):
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        table.setStyleSheet(TABLE_STYLE)
        return table

    def bind(self, database):
        self.database = database
        self.refresh()

    def refresh(self):
        if self.database is None:
            self._show_empty("База данных недоступна.")
            return

        try:
            self.sessions = self.database.recent_sessions(HISTORY_LIMIT)
        except Exception as exc:
            self._show_empty(f"Не удалось прочитать результаты: {exc}")
            return

        if not self.sessions:
            self._show_empty(
                "Пока нет результатов. Выполните первую тренировку."
            )
            return

        last = self.sessions[0]
        score = self._score_text(last["avg_score"])
        self.last_label.setText(
            f"Последний подход: {last['exercise']}, "
            f"{self._result(last)}, оценка: {score}"
        )
        color = (
            "#34356A"
            if last["avg_score"] is None
            else grade(last["avg_score"])[1]
        )
        self.last_label.setStyleSheet(
            f"background-color: #1B1C3A; border: 2px solid {color}; "
            f"border-radius: 14px; padding: 10px 14px; "
            f"font-size: 13pt; font-weight: 700;"
        )

        self.sets_table.setRowCount(len(self.sessions))

        for row, item in enumerate(self.sessions):
            started = datetime.fromisoformat(item["started_at"])
            values = [
                started.strftime("%d.%m.%Y %H:%M"),
                item["exercise"],
                str(item["set_no"]),
                self._result(item),
                "–" if item["hold_sec"] else str(item["reps_with_errors"]),
                self._score_text(item["avg_score"]),
            ]
            self._fill_row(self.sets_table, row, values, 5, item["avg_score"])

        self.sets_table.selectRow(0)
        self._show_details()

    def _show_empty(self, text):
        self.sessions = []
        self.sets_table.setRowCount(0)
        self.reps_table.setRowCount(0)
        self.reps_table.setVisible(False)
        self.details_title.clear()
        self.last_label.setStyleSheet("")
        self.last_label.setText(text)

    def _show_details(self):
        row = self.sets_table.currentRow()

        if not 0 <= row < len(self.sessions):
            return

        item = self.sessions[row]
        ending = (
            "завершён автоматически"
            if item["auto_finished"]
            else "завершён пользователем или по окончании видео"
        )
        self.details_title.setText(
            f"Подход {ending}, длился {item['duration_sec']:.0f} с. "
            f"Ошибки: {item['errors'] or 'нет'}."
        )
        repetitions = self.database.set_repetitions(item["set_id"])
        self.reps_table.setVisible(bool(repetitions))
        self.reps_table.setRowCount(len(repetitions))

        for index, rep in enumerate(repetitions):
            number = str(rep["rep_no"])

            if not rep["is_counted"]:
                number += " (не засчитано)"

            values = [
                number,
                self._score_text(rep["quality_score"]),
                rep["errors"] or "нет",
            ]
            self._fill_row(
                self.reps_table, index, values, 1, rep["quality_score"]
            )

    @staticmethod
    def _fill_row(table, row, values, score_column, score):
        for column, value in enumerate(values):
            cell = QTableWidgetItem(value)
            cell.setToolTip(value)
            cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            if column == score_column and score is not None:
                cell.setForeground(QColor(grade(score)[1]))

            table.setItem(row, column, cell)

    @staticmethod
    def _score_text(score):
        if score is None:
            return "–"

        return f"{score:.0f} ({grade(score)[0]})"

    @staticmethod
    def _result(item):
        if item["hold_sec"]:
            return (
                f"{item['hold_sec']:.0f} с, "
                f"правильно {item['correct_hold_sec']:.0f} с"
            )

        return f"повторений: {item['rep_count']}"
