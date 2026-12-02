"""One UI 스타일 테마 / 공용 위젯."""
from __future__ import annotations

import sys

from PyQt5.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, pyqtProperty
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QPainter
from PyQt5.QtWidgets import (
    QAbstractSpinBox, QCheckBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QSpinBox,
    QVBoxLayout, QWidget,
)

LIGHT = {
    "bg": "#F4F4F6", "card": "#FFFFFF", "text": "#141414", "sub": "#7A7A80",
    "field": "#EFEFF2", "divider": "#E9E9EC", "accent": "#3E7BFA", "accent_soft": "#E3ECFF",
    "danger": "#F0453A", "danger_soft": "#FDE4E2", "warn": "#F59E0B", "warn_soft": "#FEF1D9",
    "switch_off": "#CFCFD4", "log_bg": "#F7F7F9",
}
DARK = {
    "bg": "#000000", "card": "#17171A", "text": "#F5F5F7", "sub": "#9A9AA0",
    "field": "#26262A", "divider": "#2A2A2E", "accent": "#5B8EFF", "accent_soft": "#1C2A4A",
    "danger": "#FF5A4F", "danger_soft": "#3E1C1A", "warn": "#FBBF24", "warn_soft": "#3A2E12",
    "switch_off": "#48484E", "log_bg": "#101012",
}

T: dict = dict(LIGHT)  # 현재 테마 (apply() 에서 설정)

FONT_CANDIDATES = ["Pretendard", "SamsungOne", "Malgun Gothic", "Segoe UI", "Noto Sans CJK KR"]


def windows_dark_mode() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return val == 0
    except OSError:
        return False


def qss() -> str:
    t = T
    return f"""
QWidget {{ color: {t['text']}; font-size: 14px; }}
QMainWindow, QWidget#root, QScrollArea, QWidget#scrollBody {{ background: {t['bg']}; }}
QScrollArea {{ border: none; }}
QFrame#card {{ background: {t['card']}; border-radius: 24px; }}
QFrame#divider {{ background: {t['divider']}; max-height: 1px; min-height: 1px; border: none; }}

QLabel#appTitle {{ font-size: 30px; font-weight: 700; }}
QLabel#bigTime {{ font-size: 46px; font-weight: 300; }}
QLabel#bigTimeSub {{ color: {t['sub']}; font-size: 13px; }}
QLabel#sectionTitle {{ color: {t['sub']}; font-size: 13px; font-weight: 600; padding: 0 0 0 20px; }}
QLabel#rowTitle {{ font-size: 15px; }}
QLabel#rowSub {{ color: {t['sub']}; font-size: 12px; }}
QLabel#unit {{ color: {t['sub']}; font-size: 13px; }}

QLineEdit, QAbstractSpinBox {{
    background: {t['field']}; border: none; border-radius: 12px;
    padding: 8px 10px; selection-background-color: {t['accent']};
}}
QLineEdit:focus, QAbstractSpinBox:focus {{ border: 1.5px solid {t['accent']}; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0; border: none; }}

QPushButton {{
    background: {t['field']}; color: {t['text']}; border: none; border-radius: 16px;
    padding: 8px 16px; font-weight: 600;
}}
QPushButton:hover {{ background: {t['divider']}; }}
QPushButton#primary {{
    background: {t['accent']}; color: white; border-radius: 22px; padding: 0 12px; min-height: 48px; max-height: 48px; font-size: 16px;
}}
QPushButton#primary:hover {{ background: {QColor(t['accent']).darker(110).name()}; }}
QPushButton#danger {{
    background: {t['danger']}; color: white; border-radius: 22px; padding: 0 12px; min-height: 48px; max-height: 48px; font-size: 16px;
}}
QPushButton#tonal {{
    background: {t['accent_soft']}; color: {t['accent']}; border-radius: 22px; padding: 0 12px; min-height: 48px; max-height: 48px; font-size: 16px;
}}
QPushButton#tonalRec {{
    background: {t['danger_soft']}; color: {t['danger']}; border-radius: 22px; padding: 0 12px; min-height: 48px; max-height: 48px; font-size: 16px;
}}
QPushButton#link {{ background: transparent; color: {t['accent']}; padding: 6px 8px; }}
QPushButton#link:hover {{ background: {t['accent_soft']}; }}

QFrame#seg {{ background: {t['field']}; border-radius: 18px; }}
QPushButton#segBtn {{
    background: transparent; color: {t['sub']}; border-radius: 15px; padding: 0 14px;
    min-height: 30px; max-height: 30px; font-weight: 600;
}}
QPushButton#segBtn:checked {{ background: {t['card']}; color: {t['text']}; }}
QLabel#thumb {{ background: {t['field']}; border-radius: 8px; }}

QRadioButton {{ spacing: 0; }}
QRadioButton::indicator {{
    width: 18px; height: 18px; border-radius: 11px; border: 2px solid {t['switch_off']}; background: transparent;
}}
QRadioButton::indicator:checked {{
    border: 2px solid {t['accent']};
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
        stop:0 {t['accent']}, stop:0.5 {t['accent']}, stop:0.56 transparent, stop:1 transparent);
}}

QPlainTextEdit#log {{
    background: {t['log_bg']}; border: none; border-radius: 16px; padding: 8px;
    font-family: Consolas, monospace; font-size: 12px; color: {t['sub']};
}}
QLabel#preview {{ background: {t['field']}; border-radius: 12px; }}

QScrollBar:vertical {{ background: transparent; width: 6px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {t['switch_off']}; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QToolTip {{ background: {t['card']}; color: {t['text']}; border: 1px solid {t['divider']}; padding: 4px; }}
"""


def apply(app, dark: bool | None = None) -> None:
    if dark is None:
        dark = windows_dark_mode()
    T.clear()
    T.update(DARK if dark else LIGHT)
    families = set(QFontDatabase().families())
    for name in FONT_CANDIDATES:
        if name in families:
            app.setFont(QFont(name, 10))
            break
    app.setStyleSheet(qss())


def chip_style(kind: str) -> str:
    fg, bg = {
        "idle": (T["sub"], T["field"]),
        "run": (T["accent"], T["accent_soft"]),
        "warn": (T["warn"], T["warn_soft"]),
        "rec": (T["danger"], T["danger_soft"]),
    }[kind]
    return (f"color: {fg}; background: {bg}; border-radius: 13px; "
            f"min-height: 26px; max-height: 26px; padding: 0 12px; font-size: 13px; font-weight: 600;")


# ---------------------------------------------------------------- 위젯
class Switch(QCheckBox):
    """One UI 토글 스위치 (QCheckBox 와 같은 API)."""

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(48, 28)
        self._pos = 1.0 if checked else 0.0
        self.setChecked(checked)
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def _get(self):
        return self._pos

    def _set(self, v):
        self._pos = v
        self.update()

    knob = pyqtProperty(float, _get, _set)

    def _animate(self, checked):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        off, on = QColor(T["switch_off"]), QColor(T["accent"])
        k = self._pos
        track = QColor(int(off.red() + (on.red() - off.red()) * k),
                       int(off.green() + (on.green() - off.green()) * k),
                       int(off.blue() + (on.blue() - off.blue()) * k))
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 2, w, h - 4), (h - 4) / 2, (h - 4) / 2)
        d = h - 8
        x = 4 + k * (w - d - 8)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(x, 4, d, d))


class Card(QFrame):
    """둥근 카드. add_row() 로 행을 추가하면 사이에 구분선이 들어간다."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(20, 6, 20, 6)
        self._lay.setSpacing(0)
        self._count = 0

    def add(self, widget: QWidget) -> QWidget:
        if self._count:
            line = QFrame()
            line.setObjectName("divider")
            self._lay.addWidget(line)
        self._lay.addWidget(widget)
        self._count += 1
        return widget

    def add_row(self, title: str, control: QWidget | None = None, sub: str = "",
                leading: QWidget | None = None) -> "Row":
        return self.add(Row(title, control, sub, leading))


class Row(QWidget):
    def __init__(self, title: str, control: QWidget | None = None, sub: str = "",
                 leading: QWidget | None = None):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 12, 0, 12)
        h.setSpacing(12)
        if leading:
            h.addWidget(leading)
        v = QVBoxLayout()
        v.setSpacing(2)
        self.title = QLabel(title)
        self.title.setObjectName("rowTitle")
        self.sub = QLabel(sub)
        self.sub.setObjectName("rowSub")
        self.sub.setWordWrap(True)
        self.sub.setVisible(bool(sub))
        v.addWidget(self.title)
        v.addWidget(self.sub)
        h.addLayout(v, 1)
        if control:
            h.addWidget(control, 0, Qt.AlignVCenter)

    def set_sub(self, text: str):
        self.sub.setText(text)
        self.sub.setVisible(bool(text))


def section(title: str) -> QLabel:
    lb = QLabel(title)
    lb.setObjectName("sectionTitle")
    return lb


def number(lo, hi, val, step=1, decimals=0, suffix="", width=72) -> QAbstractSpinBox:
    s = QDoubleSpinBox() if decimals else QSpinBox()
    if decimals:
        s.setDecimals(decimals)
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setValue(val)
    if suffix:
        s.setSuffix(suffix)
    s.setButtonSymbols(QAbstractSpinBox.NoButtons)
    s.setAlignment(Qt.AlignCenter)
    s.setFixedWidth(width)
    return s


def hbox(*items, spacing=6) -> QWidget:
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(spacing)
    for it in items:
        if isinstance(it, str):
            lb = QLabel(it)
            lb.setObjectName("unit")
            h.addWidget(lb)
        else:
            h.addWidget(it)
    return w


class Segmented(QFrame):
    """One UI 세그먼트 버튼 (여러 개 중 하나 선택)."""

    def __init__(self, options: list[tuple[str, str]], value: str, on_change=None):
        from PyQt5.QtWidgets import QButtonGroup, QPushButton
        super().__init__()
        self.setObjectName("seg")
        h = QHBoxLayout(self)
        h.setContentsMargins(3, 3, 3, 3)
        h.setSpacing(2)
        self._group = QButtonGroup(self)
        self._keys = []
        for i, (key, label) in enumerate(options):
            b = QPushButton(label)
            b.setObjectName("segBtn")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self._group.addButton(b, i)
            self._keys.append(key)
            h.addWidget(b)
        self.setValue(value)
        if on_change:
            self._group.buttonClicked.connect(lambda _: on_change(self.value()))

    def value(self) -> str:
        i = self._group.checkedId()
        return self._keys[i] if i >= 0 else self._keys[0]

    def setValue(self, key: str) -> None:
        i = self._keys.index(key) if key in self._keys else 0
        self._group.button(i).setChecked(True)
