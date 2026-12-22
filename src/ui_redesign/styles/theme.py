
APP_STYLE = """
QMainWindow, QWidget {
    background-color: #111315;
    color: #F1F3F4;
    font-family: "Segoe UI";
    font-size: 10pt;
}

QWidget#Sidebar {
    background-color: #181B1E;
    border-right: 1px solid #292D31;
}

QLabel {
    background: transparent;
}

QPushButton {
    background-color: #252A2E;
    color: #F1F3F4;
    border: 1px solid #343A40;
    border-radius: 8px;
    padding: 9px 16px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #30373C;
    border-color: #485158;
}

QPushButton:pressed {
    background-color: #202428;
}

QPushButton:disabled {
    color: #737B80;
    background-color: #1B1F22;
    border-color: #292D31;
}

QPushButton#PrimaryButton {
    background-color: #C5F36A;
    color: #171B12;
    border: none;
}

QPushButton#PrimaryButton:hover {
    background-color: #D3FF7D;
}

QPushButton#PrimaryButton:pressed {
    background-color: #A9D94F;
}

QPushButton#DangerButton {
    background-color: #382326;
    color: #FF8585;
    border: 1px solid #603438;
}

QComboBox {
    background-color: #202428;
    color: #F1F3F4;
    border: 1px solid #343A40;
    border-radius: 8px;
    padding: 8px 12px;
    min-height: 20px;
}

QComboBox:hover {
    border-color: #59636A;
}

QComboBox::drop-down {
    border: none;
    width: 28px;
}

QComboBox QAbstractItemView {
    background-color: #202428;
    color: #F1F3F4;
    border: 1px solid #343A40;
    selection-background-color: #343D32;
    selection-color: #C5F36A;
    padding: 4px;
}

QScrollArea {
    border: none;
    background: transparent;
}

QScrollBar:vertical {
    background: #181B1E;
    width: 8px;
    margin: 0;
}

QScrollBar::handle:vertical {
    background: #454D52;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #626D73;
}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {
    height: 0;
}

QToolTip {
    background-color: #252A2E;
    color: #F1F3F4;
    border: 1px solid #454D52;
    padding: 6px;
}
"""

COLORS = {
    "background": "#111315",
    "surface": "#181B1E",
    "surface_secondary": "#202428",
    "surface_hover": "#30373C",
    "border": "#343A40",
    "text": "#F1F3F4",
    "text_secondary": "#9AA3A9",
    "text_muted": "#737B80",
    "accent": "#C5F36A",
    "accent_hover": "#D3FF7D",
    "danger": "#FF8585",
    "warning": "#F2C66D",
    "success": "#A8DF75",
}


def get_app_style():
    return APP_STYLE
