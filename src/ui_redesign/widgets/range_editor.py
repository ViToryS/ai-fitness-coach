from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.infra.profile_repository import ProfileRepository
from src.ui_redesign.widgets.combo_box import ComboBox

VIEWPOINT_HINTS = {
    "side": "боковой",
    "front": "передний",
    "diagonal": "диагональный",
}


class AngleSpinBox(QSpinBox):

    def __init__(self, value, editable):
        super().__init__()
        self.setRange(0, 180)
        self.setValue(int(round(value)))
        self.setSuffix("°")
        self.setKeyboardTracking(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setEnabled(editable)
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setFixedWidth(96)

    def wheelEvent(self, event):
        event.ignore()


class RangeEditor(QWidget):
    ranges_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.repository = ProfileRepository()
        self.spins = {}

        self.combo = ComboBox()
        self.combo.currentIndexChanged.connect(self._fill)
        self.viewpoint_label = QLabel()
        self.viewpoint_label.setObjectName("Muted")
        header = QHBoxLayout()
        header.addWidget(QLabel("Упражнение"))
        header.addWidget(self.combo)
        header.addWidget(self.viewpoint_label)
        header.addStretch()

        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(8)
        self.grid.setColumnStretch(4, 1)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.reset_button = QPushButton("Сбросить к значениям по умолчанию")
        self.reset_button.clicked.connect(self._reset)
        footer = QHBoxLayout()
        footer.addWidget(self.reset_button)
        footer.addWidget(self.status, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addLayout(header)
        layout.addLayout(self.grid)
        layout.addLayout(footer)

    def bind(self, exercises):
        for code, name in exercises.items():
            self.combo.addItem(name, code)

    def _clear(self):
        while self.grid.count():
            widget = self.grid.takeAt(0).widget()

            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def _fill(self, *_):
        code = self.combo.currentData()

        if code is None:
            return

        self._clear()
        self.spins = {}

        try:
            profile = self.repository.load_exercise_profile(code)
            ranges = self.repository.angle_ranges(code)
        except (OSError, ValueError, KeyError, StopIteration) as exc:
            self._show(f"Профиль упражнения повреждён: {exc}", True)
            return

        viewpoint = profile.get("viewpoint_policy", {}).get(
            "recommended_viewpoint", "side"
        )
        self.viewpoint_label.setText(
            f"Рекомендуемый ракурс: "
            f"{VIEWPOINT_HINTS.get(viewpoint, viewpoint)}"
        )

        for column, title in enumerate(
            ("Фаза", "Что измеряется", "Минимум", "Максимум")
        ):
            label = QLabel(title)
            label.setObjectName("Muted")
            self.grid.addWidget(label, 0, column)

        for row, item in enumerate(ranges, start=1):
            low = AngleSpinBox(item.minimum, item.min_editable)
            high = AngleSpinBox(item.maximum, item.max_editable)
            self.spins[item.key] = (low, high)

            for spin in (low, high):
                spin.valueChanged.connect(
                    lambda _, key=item.key: self._save(key)
                )

            self.grid.addWidget(QLabel(item.phase), row, 0)
            self.grid.addWidget(QLabel(item.parameter), row, 1)
            self.grid.addWidget(low, row, 2)
            self.grid.addWidget(high, row, 3)

        self._show("")

    def _save(self, key):
        code = self.combo.currentData()
        low, high = self.spins[key]

        try:
            error = self.repository.save_angle_range(
                code, key, low.value(), high.value()
            )
        except Exception as exc:
            error = str(exc)

        if error:
            self._restore(key)
            self._show(f"Значение не принято: {error}.", True)
            return

        self._show("Сохранено. Применится со следующего подхода.")
        self.ranges_changed.emit(code)

    def _restore(self, key):
        item = next(
            item
            for item in self.repository.angle_ranges(self.combo.currentData())
            if item.key == key
        )

        for spin, value in zip(self.spins[key], (item.minimum, item.maximum)):
            spin.blockSignals(True)
            spin.setValue(int(round(value)))
            spin.blockSignals(False)

    def _reset(self):
        code = self.combo.currentData()

        try:
            self.repository.reset_angle_ranges(code)
        except Exception as exc:
            self._show(f"Не удалось сбросить: {exc}", True)
            return

        self._fill()
        self._show("Восстановлены значения по умолчанию.")
        self.ranges_changed.emit(code)

    def _show(self, text, error=False):
        self.status.setStyleSheet(
            f"color: {'#FF8298' if error else '#62E6C4'};"
        )
        self.status.setText(text)
