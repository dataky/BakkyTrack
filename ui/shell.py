"""ui/shell.py — Application shell: side bar + upper headband.

Replaces navigation by tabs. The sidebar carries navigation, the
banner permanently displays the status of the connection and the
player detected visible from any page, including Settings.
"""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QButtonGroup, QSizePolicy,
)
from PyQt6.QtGui import QCursor
from i18n import bind_text, message, refresh_on_language_change

from style import C_BG, C_BG2, C_BG3, C_TEXT, C_MUTE, C_BLUE, C_GREEN, C_RED, R_CTRL

SIDEBAR_WIDTH = 224
TOPBAR_HEIGHT = 76


class NavButton(QPushButton):
    """Soft selection navigation entry."""

    def __init__(self, icon: str, text: str, parent=None):
        # QPushButton interprets '&' as a keyboard shortcut; double
        # it to actually display "Overlay & Auto" in navigation.
        super().__init__(parent)
        def update_text():
            self.setText(f"  {icon}   {str(text).replace('&', '&&')}")
        refresh_on_language_change(self, "navigation", update_text)
        update_text()
        self.setCheckable(True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFixedHeight(48)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(f"""
            QPushButton {{
                background:transparent; color:{C_MUTE};
                border:none; border-radius:11px;
                text-align:left; padding-left:14px;
                font-size:12px; font-weight:600;
            }}
            QPushButton:hover {{ background:{C_BG3}; color:{C_TEXT}; }}
            QPushButton:checked {{
                background:{C_BG3}; color:{C_BLUE}; font-weight:750;
            }}
        """)


class Sidebar(QWidget):
    """Sidebar: logo, navigation, footer."""

    navigated = pyqtSignal(int)

    def __init__(self, items, version="", parent=None):
        super().__init__(parent)
        self.setFixedWidth(SIDEBAR_WIDTH)
        # Identifier: a rule without a selector placed on a
        # parent widget cascades to its children and makes the bar
        # transparent (we would see the bottom of the window through).
        self.setObjectName("Sidebar")
        self.setStyleSheet(f"#Sidebar {{ background:{C_BG2}; }}")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Logo ─────────────────────────────────────────────────────────
        head = QWidget()
        head.setFixedHeight(TOPBAR_HEIGHT + 32)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(20, 0, 14, 0)
        hl.setSpacing(12)
        mark = QLabel("B")
        mark.setFixedSize(40, 40)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setStyleSheet(
            f"background:{C_BLUE};color:#FFFFFF;font-size:19px;font-weight:900;"
            f"border-radius:13px;")
        # Color worn by HTML: In enriched text, the stylesheet
        # color does not apply to fragments without a tag.
        name = QLabel(f"<span style='color:{C_TEXT}'>BAKKY</span>"
                      f"<span style='color:{C_BLUE}'>TRACK</span>")
        name.setTextFormat(Qt.TextFormat.RichText)
        name.setStyleSheet(f"color:{C_TEXT};font-size:14px;font-weight:800;"
                           f"letter-spacing:1px;background:transparent;")
        hl.addWidget(mark)
        hl.addWidget(name)
        hl.addStretch()
        root.addWidget(head)

        # ── Navigation ───────────────────────────────────────────────────
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        nav = QVBoxLayout()
        nav.setContentsMargins(12, 8, 12, 0)
        nav.setSpacing(5)
        for idx, (icon, label) in enumerate(items):
            b = NavButton(icon, label)
            self._group.addButton(b, idx)
            b.clicked.connect(lambda _, i=idx: self.navigated.emit(i))
            nav.addWidget(b)
        root.addLayout(nav)
        root.addStretch()

        # ── Pied de page ─────────────────────────────────────────────────
        foot = QWidget()
        foot.setFixedHeight(52)
        fl = QVBoxLayout(foot)
        fl.setContentsMargins(20, 0, 20, 16)
        fl.setSpacing(0)
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background:{C_BG3};border:none;")
        ver = QLabel(f"v{version}" if version else "")
        ver.setStyleSheet(f"color:{C_MUTE};font-size:10px;font-weight:600;"
                          f"letter-spacing:1px;background:transparent;")
        fl.addWidget(sep)
        fl.addSpacing(12)
        fl.addWidget(ver)
        root.addWidget(foot)

    def select(self, index: int):
        b = self._group.button(index)
        if b:
            b.setChecked(True)


class TopBar(QWidget):
    """Top banner: page title, StatsAPI status, player detected."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(TOPBAR_HEIGHT)
        self.setObjectName("TopBar")
        self.setStyleSheet(f"#TopBar {{ background:{C_BG}; }}")

        h = QHBoxLayout(self)
        h.setContentsMargins(26, 0, 24, 0)
        h.setSpacing(14)

        self._title = QLabel("")
        self._title.setStyleSheet(f"color:{C_TEXT};font-size:20px;font-weight:800;"
                                  f"background:transparent;")
        h.addWidget(self._title)
        h.addStretch()

        self._dot = QLabel("●")
        self._dot.setStyleSheet(f"color:{C_MUTE};font-size:11px;background:transparent;")
        self._status = bind_text(QLabel(), message('Disconnected'))
        self._status.setStyleSheet(f"color:{C_MUTE};font-size:10px;font-weight:600;"
                                   f"background:transparent;")
        h.addWidget(self._dot)
        h.addWidget(self._status)

        pipe = QFrame()
        pipe.setFixedSize(1, 22)
        pipe.setStyleSheet(f"background:{C_BG3};border:none;")
        h.addSpacing(6)
        h.addWidget(pipe)
        h.addSpacing(6)

        self._player = QLabel("—")
        self._player.setStyleSheet(f"color:{C_TEXT};font-size:12px;font-weight:700;"
                                   f"background:transparent;")
        h.addWidget(self._player)

        self._avatar = QLabel("?")
        self._avatar.setFixedSize(32, 32)
        self._avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._avatar.setStyleSheet(
            f"background:{C_BG3};color:{C_MUTE};font-size:13px;font-weight:800;"
            f"border-radius:16px;")
        h.addWidget(self._avatar)

    def set_title(self, text: str):
        bind_text(self._title, text)

    def set_status(self, state: str, msg):
        color = {"connected": C_GREEN, "error": C_RED}.get(state, C_MUTE)
        self._dot.setStyleSheet(f"color:{color};font-size:11px;background:transparent;")
        bind_text(self._status, msg)
        self._status.setStyleSheet(f"color:{color};font-size:10px;font-weight:600;"
                                   f"background:transparent;")

    def set_player(self, name: str):
        name = (name or "").strip()
        self._player.setText(name if name else "—")
        initial = name[0].upper() if name else "?"
        on = bool(name)
        self._avatar.setText(initial)
        self._avatar.setStyleSheet(
            f"background:{C_BLUE if on else C_BG3};color:{'#FFFFFF' if on else C_MUTE};"
            f"font-size:13px;font-weight:800;border-radius:16px;")
