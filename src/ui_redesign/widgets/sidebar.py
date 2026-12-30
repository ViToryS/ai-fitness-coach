from PySide6.QtCore import QByteArray, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

ICONS = {
    "training": '<circle cx="12" cy="12" r="9"/>'
                '<path d="M10 8.5l6 3.5-6 3.5z"/>',
    "statistics": '<path d="M5 20V11M12 20V4M19 20v-6"/>',
    "settings": '<path d="M4 7h9M18 7h2M4 17h3M12 17h8"/>'
                '<circle cx="15.5" cy="7" r="2.5"/>'
                '<circle cx="9.5" cy="17" r="2.5"/>',
    "help": '<circle cx="12" cy="12" r="9"/>'
            '<path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7"/>'
            '<path d="M12 17h.01"/>',
    "collapse": '<path d="M15 6l-6 6 6 6"/>',
    "expand": '<path d="M9 6l6 6-6 6"/>',
}


def make_icon(name, color="#F4F3FF", size=40):
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round">'
        f"{ICONS[name]}</svg>"
    )
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(painter)
    painter.end()
    return QIcon(pixmap)


class Sidebar(QFrame):
    section_selected = Signal(str)
    help_requested = Signal()
    collapsed_changed = Signal(bool)

    EXPANDED_WIDTH = 248
    COLLAPSED_WIDTH = 72

    def __init__(self, items, diagnostics_panel=None, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.collapsed = False
        self.titles = dict(items)
        self.buttons = {}
        self.diagnostics_panel = diagnostics_panel

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 20, 14, 16)
        layout.setSpacing(8)

        header = QHBoxLayout()
        self.logo_label = QLabel("✦ AI-тренер")
        self.logo_label.setStyleSheet("font-size: 14pt; font-weight: 800;")
        self.toggle_button = QPushButton()
        self.toggle_button.setObjectName("SidebarToggle")
        self.toggle_button.setFixedSize(40, 40)
        self.toggle_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_button.clicked.connect(self._toggle)
        header.addWidget(self.logo_label, 1)
        header.addWidget(self.toggle_button)
        layout.addLayout(header)
        layout.addSpacing(18)

        for section_id, title in items:
            button = QPushButton(title)
            button.setObjectName("NavigationButton")
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setIcon(make_icon(section_id))
            button.setIconSize(QSize(20, 20))
            button.setMinimumHeight(44)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda checked=False, section=section_id:
                self.section_selected.emit(section)
            )
            layout.addWidget(button)
            self.buttons[section_id] = button

        self.help_button = QPushButton()
        self.help_button.setObjectName("NavigationButton")
        self.help_button.setIcon(make_icon("help"))
        self.help_button.setIconSize(QSize(20, 20))
        self.help_button.setMinimumHeight(44)
        self.help_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.help_button.clicked.connect(
            lambda checked=False: self.help_requested.emit()
        )
        layout.addWidget(self.help_button)

        for button in (*self.buttons.values(), self.help_button, self.toggle_button):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)

        self.bottom_spacer_index = layout.count()
        layout.addStretch(1)

        if diagnostics_panel is not None:
            layout.addWidget(diagnostics_panel, 2)

        self.set_collapsed(False)

    def set_active(self, section_id):
        self.buttons[section_id].setChecked(True)

    def set_collapsed(self, collapsed):
        self.collapsed = bool(collapsed)
        self.setFixedWidth(
            self.COLLAPSED_WIDTH if self.collapsed else self.EXPANDED_WIDTH
        )
        self.logo_label.setVisible(not self.collapsed)

        if self.diagnostics_panel is not None:
            self.diagnostics_panel.setVisible(not self.collapsed)

        for section_id, button in self.buttons.items():
            title = self.titles[section_id]
            button.setText("" if self.collapsed else f"  {title}")
            button.setToolTip(title if self.collapsed else "")

        self.help_button.setText("" if self.collapsed else "  Справка (F1)")
        self.help_button.setToolTip(
            "Справка (F1)" if self.collapsed else ""
        )

        self.toggle_button.setIcon(
            make_icon("expand" if self.collapsed else "collapse")
        )
        self.toggle_button.setToolTip(
            "Развернуть меню" if self.collapsed else "Свернуть меню"
        )

    def _toggle(self):
        self.set_collapsed(not self.collapsed)
        self.collapsed_changed.emit(self.collapsed)
