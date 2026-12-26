"""Design system: one palette, one set of roles, identical on macOS and Windows.

Sizes are in points, not pixels. Qt treats a CSS pixel as one logical pixel, and
a logical pixel is 1/72 inch on macOS but 1/96 inch on Windows, so the same
``13px`` renders about 25% smaller on Windows. Points are physical, so the two
platforms match.
"""

from __future__ import annotations

import sys

FONT_STACK = {
    "win32": '"Segoe UI Variable Text", "Segoe UI", Inter, Arial, sans-serif',
    "darwin": '"SF Pro Text", "Helvetica Neue", Inter, Arial, sans-serif',
}
DEFAULT_FONT_STACK = 'Inter, "Helvetica Neue", Arial, sans-serif'

# Windows draws a light title bar over a dark window unless it is told not to.
DARK_TITLE_BAR = sys.platform == "win32"


def font_stack() -> str:
    return FONT_STACK.get(sys.platform, DEFAULT_FONT_STACK)


STYLESHEET = """
QWidget {
    color: #e8eaee;
    font-family: %(font)s;
    font-size: 13pt;
}
QMainWindow, QDialog {
    background: #0f1115;
}
QLabel {
    background: transparent;
}

QLabel#Title {
    font-size: 21pt;
    font-weight: 700;
    color: #ffffff;
    letter-spacing: -0.2px;
}
QLabel#Subtitle {
    color: #8a93a3;
    font-size: 12pt;
}
QLabel#SectionTitle {
    font-size: 11pt;
    font-weight: 700;
    color: #7c8595;
    letter-spacing: 1.2px;
}
QLabel#FieldLabel {
    color: #9aa3b2;
    font-size: 12pt;
    font-weight: 600;
}
QLabel#Hint {
    color: #7c8595;
    font-size: 12pt;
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
QTabWidget::tab-bar {
    left: 0px;
}
QTabBar {
    background: transparent;
    qproperty-drawBase: 0;
}
QTabBar::tab {
    background: transparent;
    color: #8a93a3;
    padding: 7px 16px;
    margin-right: 6px;
    border-radius: 8px;
    font-weight: 600;
    font-size: 13pt;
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
QPushButton:focus {
    border: 1px solid #4f7cff;
    outline: none;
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

QSlider::groove:horizontal {
    height: 6px;
    background: #232833;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: #4f7cff;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    width: 16px;
    margin: -6px 0;
    border-radius: 8px;
    background: #ffffff;
    border: 1px solid #2f3542;
}

QMenu {
    background: #171a20;
    border: 1px solid #2f3542;
    border-radius: 8px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 18px;
    border-radius: 6px;
}
QMenu::item:selected {
    background: #232833;
}

QToolTip {
    background: #171a20;
    color: #e8eaee;
    border: 1px solid #2f3542;
    border-radius: 6px;
    padding: 5px 8px;
}

QStatusBar {
    background: #0f1115;
    color: #7c8595;
    border-top: 1px solid #1c212b;
    font-size: 12pt;
}
QStatusBar::item {
    border: none;
}

QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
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
""" % {"font": font_stack()}
