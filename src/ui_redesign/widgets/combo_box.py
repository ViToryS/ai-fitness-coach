from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QSizePolicy,
    QStyledItemDelegate,
)


class ComboBox(QComboBox):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.setSizePolicy(
            QSizePolicy.Policy.Maximum,
            QSizePolicy.Policy.Fixed,
        )
        self.setItemDelegate(QStyledItemDelegate(self))
        popup = self.view().window()
        popup.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        popup.setStyleSheet("background: transparent; border: none;")
        self.view().setStyleSheet(
            "QAbstractItemView {"
            " background-color: #1B1C3A; color: #F4F3FF;"
            " border: 1px solid #4A4B80; border-radius: 12px;"
            " padding: 6px; outline: none; }"
            "QAbstractItemView::item {"
            " min-height: 30px; padding: 0 10px; border-radius: 8px; }"
            "QAbstractItemView::item:selected {"
            " background-color: #3A2F85; color: #FFFFFF; }"
        )
