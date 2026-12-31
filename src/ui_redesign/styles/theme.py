COLORS = {
    "background": "#0E0F24",
    "glow_violet": "#3B2A7A",
    "glow_teal": "#0F5C73",
    "sidebar": "#15162F",
    "surface": "#1B1C3A",
    "surface_secondary": "#26215A",
    "surface_hover": "#2A2B50",
    "border": "#3A3B68",
    "text": "#F4F3FF",
    "text_secondary": "#BDBBE0",
    "text_muted": "#A5A3CF",
    "accent": "#7B5CFF",
    "accent_end": "#2F86D6",
    "teal": "#62E6C4",
    "cyan": "#9FE8FF",
    "danger": "#FF4F6D",
    "danger_text": "#FF8298",
    "danger_surface": "#3A1430",
}

APP_STYLE = """
QMainWindow, QDialog {
    background-color: #0E0F24;
}

QWidget {
    background: transparent;
    color: #F4F3FF;
    font-family: "Segoe UI";
    font-size: 10pt;
}

QFrame#Sidebar {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(255, 255, 255, 30), stop:0.45 rgba(255, 255, 255, 10),
        stop:1 rgba(255, 255, 255, 20));
    border: none;
    border-right: 1px solid rgba(255, 255, 255, 48);
}

QLabel#PageTitle {
    font-size: 21pt;
    font-weight: 800;
}

QLabel#Muted {
    color: #A5A3CF;
}

QLabel#StatusPill {
    background: transparent;
    border: none;
    color: #FFFFFF;
    font-size: 12pt;
    font-weight: 600;
}

QPushButton {
    background-color: #1B1C3A;
    color: #F4F3FF;
    border: 1px solid #3A3B68;
    border-radius: 12px;
    padding: 9px 16px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #2A2B50;
    border-color: #5A5C99;
}

QPushButton:pressed {
    background-color: #191A36;
}

QPushButton:disabled {
    color: #77769E;
    background-color: #191A36;
    border-color: #2B2C56;
}

QPushButton#PrimaryButton {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #7B5CFF, stop:1 #2F86D6);
    color: #FFFFFF;
    border: none;
    border-radius: 22px;
    min-height: 26px;
    font-weight: 700;
}

QPushButton#PrimaryButton:disabled {
    background-color: #2A2B50;
    color: #9C9AC4;
}

QPushButton#SessionButton {
    border-radius: 22px;
    min-height: 24px;
}

QPushButton#DangerButton {
    background-color: transparent;
    color: #FF8298;
    border: 1px solid #FF4F6D;
    border-radius: 22px;
    min-height: 24px;
}

QPushButton#DangerButton:hover {
    background-color: #3A1430;
}

QPushButton#DangerButton:disabled {
    color: #77769E;
    border-color: #3A3B68;
}

QPushButton#NavigationButton {
    background-color: transparent;
    color: #BDBBE0;
    border: none;
    border-radius: 12px;
    text-align: left;
    padding: 9px 12px;
}

QPushButton#NavigationButton:hover {
    background-color: rgba(255, 255, 255, 26);
    color: #F4F3FF;
}

QPushButton#NavigationButton:checked {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #7B5CFF, stop:1 #2F86D6);
    color: #FFFFFF;
    font-weight: 700;
}

QPushButton#SidebarToggle {
    background-color: transparent;
    border: none;
    padding: 6px;
}

QPushButton#SidebarToggle:hover {
    background-color: #222347;
}

QComboBox {
    background-color: #1B1C3A;
    color: #F4F3FF;
    border: 1px solid #3A3B68;
    border-radius: 12px;
    padding: 8px 12px;
    min-height: 20px;
}

QComboBox:hover {
    border-color: #7B5CFF;
}

QComboBox:disabled {
    color: #8B8AB5;
}

QComboBox#ExerciseCombo {
    background-color: #26215A;
    border-color: #7B5CFF;
    font-weight: 700;
}

QComboBox::drop-down {
    border: none;
    width: 28px;
}

QComboBox QAbstractItemView {
    background-color: #1B1C3A;
    color: #F4F3FF;
    border: 1px solid #3A3B68;
    selection-background-color: #3A2F85;
    selection-color: #FFFFFF;
    padding: 4px;
}

QSlider::groove:horizontal {
    height: 6px;
    border-radius: 3px;
    background: #2A2B50;
}

QSlider::sub-page:horizontal {
    border-radius: 3px;
    background: #7B5CFF;
}

QSlider::handle:horizontal {
    width: 16px;
    margin: -5px 0;
    border-radius: 8px;
    background: #F4F3FF;
}

QScrollArea {
    border: none;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 0;
}

QScrollBar::handle:vertical {
    background: #4A4B80;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {
    height: 0;
}

QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {
    background: transparent;
}

QToolTip {
    background-color: #1B1C3A;
    color: #F4F3FF;
    border: 1px solid #5A5C99;
    padding: 6px;
}
"""


def get_app_style():
    return APP_STYLE
