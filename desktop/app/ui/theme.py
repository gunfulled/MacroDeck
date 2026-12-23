"""Design system: one palette, one set of roles, identical on macOS and Windows."""

STYLESHEET = """
QWidget {
    color: #e8eaee;
    font-size: 13px;
}
QMainWindow, QDialog {
    background: #0f1115;
}
QLabel {
    background: transparent;
}

QLabel#Title {
    font-size: 21px;
    font-weight: 700;
    color: #ffffff;
    letter-spacing: -0.2px;
}
QLabel#Subtitle {
    color: #8a93a3;
    font-size: 12px;
}
QLabel#SectionTitle {
    font-size: 11px;
    font-weight: 700;
    color: #7c8595;
    letter-spacing: 1.2px;
}
QLabel#FieldLabel {
    color: #9aa3b2;
    font-size: 12px;
    font-weight: 600;
}
QLabel#Hint {
    color: #7c8595;
    font-size: 12px;
}

QFrame#Card {
    background: #171a20;
    border: 1px solid #272c36;
    border-radius: 12px;
}
QFrame#Divider {
    background: #272c36;
    max-height: 1px;
    border: none;
}

QTabWidget::pane {
    border: none;
    background: transparent;
    top: 0px;
}
QTabBar::tab {
    background: transparent;
    color: #8a93a3;
    padding: 7px 16px;
    margin-right: 6px;
    border-radius: 8px;
    font-weight: 600;
    font-size: 13px;
}
QTabBar::tab:hover {
    color: #c9cfd9;
    background: #171a20;
}
QTabBar::tab:selected {
    background: #232833;
    color: #ffffff;
}

QPushButton {
    background: #232833;
    border: 1px solid #2f3542;
    border-radius: 8px;
    padding: 7px 14px;
    color: #e8eaee;
    font-weight: 500;
}
QPushButton:hover {
    background: #2b3140;
    border: 1px solid #3a4152;
}
QPushButton:pressed {
    background: #1c212b;
}
QPushButton:disabled {
    background: #171a20;
    color: #4d5563;
    border: 1px solid #232833;
}
QPushButton#Primary {
    background: #4f7cff;
    border: 1px solid #4f7cff;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#Primary:hover {
    background: #6289ff;
    border: 1px solid #6289ff;
}
QPushButton#Primary:pressed {
    background: #3f68e0;
}
QPushButton#Danger {
    background: #2a1618;
    border: 1px solid #5c2529;
    color: #f87171;
}
QPushButton#Danger:hover {
    background: #351b1e;
    border: 1px solid #7a3036;
}
QPushButton#Ghost {
    background: transparent;
    border: 1px solid #2f3542;
    color: #c9cfd9;
}
QPushButton#Ghost:hover {
    background: #1c212b;
}

QLineEdit, QComboBox, QSpinBox {
    background: #0f1115;
    border: 1px solid #2f3542;
    border-radius: 8px;
    padding: 7px 10px;
    color: #e8eaee;
    selection-background-color: #4f7cff;
}
QSpinBox {
    padding-right: 22px;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 18px;
    border: none;
    background: transparent;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #4f7cff;
}
QLineEdit:disabled, QComboBox:disabled {
    color: #4d5563;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background: #171a20;
    border: 1px solid #2f3542;
    border-radius: 8px;
    selection-background-color: #232833;
    outline: none;
    padding: 4px;
}

QCheckBox {
    spacing: 9px;
    color: #c9cfd9;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid #3a4152;
    background: #0f1115;
}
QCheckBox::indicator:checked {
    background: #4f7cff;
    border: 1px solid #4f7cff;
}

QStatusBar {
    background: #0f1115;
    color: #7c8595;
    border-top: 1px solid #1c212b;
    font-size: 12px;
}
QStatusBar::item {
    border: none;
}

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #2f3542;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
"""
