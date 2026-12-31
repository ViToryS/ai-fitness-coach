from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.infra.app_settings import LIMITS
from src.infra.profile_repository import ProfileRepository
from src.ui_redesign.widgets.combo_box import ComboBox
from src.ui_redesign.widgets.range_editor import RangeEditor

OPERATORS = {
    "greater_than": "больше",
    "less_than": "меньше",
    "greater_than_or_equal": "не меньше",
    "less_than_or_equal": "не больше",
    "equal": "равно",
}

VIEWPOINTS = {
    "side": "боковой",
    "front": "передний",
    "diagonal": "диагональный",
}

PHASES = {
    "READY": "исходное",
    "DESCENT": "опускание",
    "BOTTOM": "нижняя точка",
    "ASCENT": "подъём",
    "HOLD": "удержание",
    "LIFT": "подъём таза",
    "TOP": "верхняя точка",
    "LOWER": "опускание таза",
}

UNITS = {"degree": "°", "градус": "°", "%": " %"}


class SettingsView(QWidget):
    test_sound_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.settings = None
        self.setStyleSheet("""
            QGroupBox {
                color: #9FE8FF;
                border: 1px solid #34356A;
                border-radius: 18px;
                margin-top: 14px;
                padding: 16px 12px 12px 12px;
                font-weight: 700;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 4px;
            }
            QLabel, QCheckBox { color: #F4F3FF; font-weight: 400; }
            QSpinBox, QDoubleSpinBox {
                background-color: #26274A;
                color: #F4F3FF;
                border: 1px solid #34356A;
                border-radius: 6px;
                padding: 4px 8px;
            }
            QTableWidget {
                background-color: #1B1C3A;
                color: #F4F3FF;
                gridline-color: #34356A;
                border: 1px solid #34356A;
                font-weight: 400;
            }
            QHeaderView::section {
                background-color: #26274A;
                color: #A5A3CF;
                border: none;
                padding: 6px;
            }
        """)

        content = QWidget()
        self.layout_ = QVBoxLayout(content)
        self.layout_.setContentsMargins(28, 24, 28, 20)
        self.layout_.setSpacing(14)

        title = QLabel("Настройки")
        title.setStyleSheet("font-size: 22pt; font-weight: 700;")
        self.layout_.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self.editors = []
        self._build_sound()
        self._build_counting()
        self._build_ranges()
        self._build_exercises()
        self.layout_.addStretch()

        self.message = QLabel()
        self.layout_.addWidget(self.message)

        version_label = QLabel("Версия 0.1")
        version_label.setObjectName("Muted")
        self.layout_.addWidget(version_label)

    def _group(self, title):
        group = QGroupBox(title)
        form = QFormLayout(group)
        form.setSpacing(10)
        form.setHorizontalSpacing(24)
        form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint
        )
        form.setFormAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        self.layout_.addWidget(group)
        return group, form

    def _build_sound(self):
        group, form = self._group("Звук")

        self.sound_check = QCheckBox("Звуковые сигналы включены")
        form.addRow(self.sound_check)

        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(*LIMITS["volume"])
        self.volume_slider.setFixedWidth(220)
        self.volume_label = QLabel()
        self.volume_label.setMinimumWidth(48)
        volume_row = QHBoxLayout()
        volume_row.addWidget(self.volume_slider)
        volume_row.addWidget(self.volume_label)
        form.addRow("Громкость", volume_row)

        self.interval_spin = self._seconds("signal_interval_sec", 0.5)
        form.addRow("Пауза между сигналами ошибок", self.interval_spin)

        self.reminder_spin = self._seconds("reminder_interval_sec", 1.0)
        self.reminder_spin.setSpecialValueText("не повторять")
        self.reminder_spin.setFixedWidth(130)
        form.addRow(
            "Повторять сигнал, пока ошибка не исправлена, каждые",
            self.reminder_spin,
        )

        self.voice_combo = ComboBox()
        self.voice_combo.addItem("Не озвучивать", "off")
        self.voice_combo.addItem("Каждое повторение", "every")
        self.voice_combo.addItem("Каждое N-е повторение", "every_n")
        form.addRow("Озвучивание счёта", self.voice_combo)

        self.step_spin = QSpinBox()
        self.step_spin.setRange(*LIMITS["count_voice_step"])
        self.step_spin.setFixedWidth(100)
        self.step_spin.setButtonSymbols(
            QAbstractSpinBox.ButtonSymbols.NoButtons
        )
        form.addRow("N (например, 5: пять, десять…)", self.step_spin)

        button = QPushButton("Проверить звук")
        button.clicked.connect(self.test_sound_requested.emit)
        button_row = QHBoxLayout()
        button_row.addWidget(button)
        button_row.addStretch()
        form.addRow(button_row)
        self.editors.append(group)

    def _build_counting(self):
        group, form = self._group("Подсчёт и анализ")

        self.count_errors_check = QCheckBox(
            "Засчитывать повторение, если в нём была ошибка"
        )
        form.addRow(self.count_errors_check)

        self.confirmation_spin = self._seconds("confirmation_sec", 0.1)
        form.addRow(
            "Ошибка фиксируется, если длится дольше",
            self.confirmation_spin,
        )

        self.auto_finish_spin = QSpinBox()
        self.auto_finish_spin.setRange(*LIMITS["auto_finish_sec"])
        self.auto_finish_spin.setSuffix(" с")
        self.auto_finish_spin.setFixedWidth(100)
        self.auto_finish_spin.setButtonSymbols(
            QAbstractSpinBox.ButtonSymbols.NoButtons
        )
        form.addRow(
            "Завершать подход, если нет движения",
            self.auto_finish_spin,
        )
        self.editors.append(group)

    def _build_ranges(self):
        group, form = self._group("Допустимые диапазоны углов")
        self.range_editor = RangeEditor()
        form.addRow(self.range_editor)
        self.editors.append(group)

    def _build_exercises(self):
        _, form = self._group("Как фиксируются ошибки (по текущим диапазонам)")

        self.exercise_combo = ComboBox()
        self.exercise_combo.currentIndexChanged.connect(self._fill_table)
        form.addRow("Упражнение", self.exercise_combo)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Ошибка", "Что измеряется", "Ошибка, если", "Ракурс", "Фазы"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection
        )
        self.table.setWordWrap(True)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.table.setMinimumHeight(320)
        form.addRow(self.table)

    def _seconds(self, key, step):
        spin = QDoubleSpinBox()
        spin.setRange(*LIMITS[key])
        spin.setSingleStep(step)
        spin.setDecimals(1)
        spin.setSuffix(" с")
        spin.setFixedWidth(100)
        spin.setButtonSymbols(
            QAbstractSpinBox.ButtonSymbols.NoButtons
        )
        return spin

    def bind(self, settings, exercises):
        self.settings = settings

        self.sound_check.setChecked(settings["sound_enabled"])
        self.volume_slider.setValue(int(settings["volume"]))
        self.volume_label.setText(f"{int(settings['volume'])} %")
        self.interval_spin.setValue(settings["signal_interval_sec"])
        self.reminder_spin.setValue(settings["reminder_interval_sec"])
        self.voice_combo.setCurrentIndex(
            self.voice_combo.findData(settings["count_voice_mode"])
        )
        self.step_spin.setValue(int(settings["count_voice_step"]))
        self.step_spin.setEnabled(settings["count_voice_mode"] == "every_n")
        self.count_errors_check.setChecked(settings["count_reps_with_errors"])
        self.confirmation_spin.setValue(settings["confirmation_sec"])

        self.sound_check.toggled.connect(
            lambda value: self._save("sound_enabled", value)
        )
        self.volume_slider.valueChanged.connect(self._on_volume)
        self.interval_spin.valueChanged.connect(
            lambda value: self._save("signal_interval_sec", round(value, 1))
        )
        self.reminder_spin.valueChanged.connect(
            lambda value: self._save("reminder_interval_sec", round(value, 1))
        )
        self.voice_combo.currentIndexChanged.connect(self._on_voice_mode)
        self.step_spin.valueChanged.connect(
            lambda value: self._save("count_voice_step", value)
        )
        self.count_errors_check.toggled.connect(
            lambda value: self._save("count_reps_with_errors", value)
        )
        self.confirmation_spin.valueChanged.connect(
            lambda value: self._save("confirmation_sec", round(value, 1))
        )

        self.auto_finish_spin.setValue(int(settings["auto_finish_sec"]))
        self.auto_finish_spin.valueChanged.connect(
            lambda value: self._save("auto_finish_sec", value)
        )

        for code, name in exercises.items():
            self.exercise_combo.addItem(name, code)

        self.range_editor.ranges_changed.connect(self._on_ranges_changed)
        self.range_editor.bind(exercises)
        self.range_editor.combo.currentIndexChanged.connect(
            self.exercise_combo.setCurrentIndex
        )

    def _on_ranges_changed(self, code):
        index = self.exercise_combo.findData(code)

        if index != self.exercise_combo.currentIndex():
            self.exercise_combo.setCurrentIndex(index)
        else:
            self._fill_table()

    def set_locked(self, locked):
        for widget in self.editors:
            widget.setEnabled(not locked)

        self.message.setText(
            "Во время тренировки настройки заблокированы." if locked else ""
        )

    def _on_volume(self, value):
        self.volume_label.setText(f"{value} %")
        self._save("volume", value)

    def _on_voice_mode(self):
        mode = self.voice_combo.currentData()
        self.step_spin.setEnabled(mode == "every_n")
        self._save("count_voice_mode", mode)

    def _save(self, key, value):
        try:
            self.settings.set(key, value)
        except Exception as exc:
            self.message.setText(f"Не удалось сохранить настройку: {exc}")

    def _fill_table(self):
        code = self.exercise_combo.currentData()

        if code is None:
            return

        try:
            rules = ProfileRepository().load_exercise_profile(code)[
                "technique_checks"
            ]
        except (OSError, ValueError, KeyError) as exc:
            self.table.setRowCount(0)
            self.message.setText(f"Профиль упражнения повреждён: {exc}")
            return

        rules = [rule for rule in rules if rule.get("enabled")]
        self.table.setRowCount(len(rules))

        for row, rule in enumerate(rules):
            unit = UNITS.get(rule["unit"], f" {rule['unit']}")
            condition = rule["violation"]
            criteria = rule.get("criteria_text") or (
                f"{OPERATORS[condition['operator']]} "
                f"{condition['value']:g}{unit}"
            )
            viewpoints = ", ".join(
                VIEWPOINTS.get(item, item)
                for item in rule.get("viewpoints", [])
            )
            phases = rule.get("evaluation_phases") or [
                rule.get("measurement_phase")
            ]
            values = [
                rule.get("name") or rule["message"],
                rule.get("parameter", rule["measurement"]),
                criteria,
                viewpoints or "любой",
                ", ".join(PHASES.get(item, item) for item in phases),
            ]

            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                self.table.setItem(row, column, item)

        self.table.resizeRowsToContents()
