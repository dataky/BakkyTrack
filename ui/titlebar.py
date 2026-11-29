"""ui/titlebar.py — Custom title bar and dial holder.

Two independent elements of business logic:
  * WheelGuard: prevents the wheel from changing a cursor or list
    scroll over; the gesture goes to scrolling the page.
  * TitleBar: Home title bar (window without frame) with identity,
    pseudo, theme switch, language choice, system settings and buttons.
"""
from PyQt6.QtCore import Qt, QObject, QEvent, QPoint, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QPushButton, QApplication,
    QSlider, QComboBox, QAbstractSpinBox, QScrollArea, QMenu,
)
from PyQt6.QtGui import QCursor
from i18n import LANGUAGES, bind_text, message, tr

from style import C_BG, C_BG2, C_BG3, C_TEXT, C_MUTE, C_BLUE, C_RED

TITLEBAR_HEIGHT = 44


class WheelGuard(QObject):
    """Makes the wheel harmless on the value controls.

    Without this filter, scrolling the page over a volume
    cursor changed the value instead of scrolling. The
    gesture is rerouted to the parent scrolling area."""

    _TARGETS = (QSlider, QComboBox, QAbstractSpinBox)

    def eventFilter(self, obj, event):
        if event.type() != QEvent.Type.Wheel or not isinstance(obj, self._TARGETS):
            return False
        area = self._scroll_area(obj)
        if area is None:
            return False   # outside scrolling zone: normal Qt behavior
        # In a scrolling page, the wheel always scrolls — even if the control
        # has the focus. Qt gives the focus to the first focusable widget, so
        # that relying on the focus allowed the very first cursor to pass.
        # The mouse setting remains possible by
        # clicking-slip, and on the keyboard with the arrows.
        QApplication.sendEvent(area.viewport(), event)
        return True   # never passed on to the control itself

    @staticmethod
    def _scroll_area(widget):
        p = widget.parent()
        while p is not None:
            if isinstance(p, QScrollArea):
                return p
            p = p.parent()
        return None


class _SysButton(QPushButton):
    """System button (reduce / enlarge / close)."""

    def __init__(self, glyph, danger=False, parent=None):
        super().__init__(glyph, parent)
        self.setFixedSize(44, TITLEBAR_HEIGHT)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        hover = C_RED if danger else C_BG3
        fg_hover = "#FFFFFF" if danger else C_TEXT
        self.setStyleSheet(f"""
            QPushButton {{ background:transparent; color:{C_MUTE};
                           border:none; font-size:13px; }}
            QPushButton:hover {{ background:{hover}; color:{fg_hover}; }}
        """)


class _IconButton(QPushButton):
    """Small action button on the title bar."""

    def __init__(self, glyph, tooltip="", checkable=False, parent=None):
        super().__init__(glyph, parent)
        self.setFixedSize(30, 26)
        self.setCheckable(checkable)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        if tooltip:
            bind_text(self, tooltip, "setToolTip")
        self.setStyleSheet(f"""
            QPushButton {{ background:transparent; color:{C_MUTE};
                           border:none; border-radius:4px; font-size:13px; }}
            QPushButton:hover {{ background:{C_BG3}; color:{C_TEXT}; }}
            QPushButton:checked {{ background:{C_BG3}; color:{C_BLUE}; }}
        """)


class TitleBar(QWidget):
    """Title bar: identity on the left, pseudo in the center, actions on the right."""

    theme_toggled = pyqtSignal(str)     # "dark" | "light"
    language_changed = pyqtSignal(str)
    settings_clicked = pyqtSignal()

    def __init__(self, window, app_name="BakkyTrack", version="",
                 handle="", theme="dark", lang="system", parent=None, *,
                 effective_language="en", using_fallback=False):
        super().__init__(parent)
        self._win = window
        self._theme = theme
        self._lang = lang if lang in LANGUAGES else "en"
        self._effective_language = effective_language
        self._using_fallback = using_fallback
        self.setFixedHeight(TITLEBAR_HEIGHT)
        self.setObjectName("TitleBar")
        self.setStyleSheet(f"#TitleBar {{ background:{C_BG2}; border-bottom:1px solid {C_BG3}; }}")
        self._drag_offset = None

        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 0, 0)
        h.setSpacing(8)

        # ── Identity ─────────────────────────────────────────────────────
        mark = QLabel("B")
        mark.setFixedSize(25, 25)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setStyleSheet(f"background:{C_BLUE};color:#FFFFFF;font-size:12px;"
                           f"font-weight:900;border-radius:8px;")
        name = QLabel(app_name)
        name.setStyleSheet(f"color:{C_TEXT};font-size:12px;font-weight:800;"
                           f"background:transparent;")
        self._version = QLabel(f"v{version}" if version else "")
        self._version.setStyleSheet(
            f"background:{C_BG3};color:{C_MUTE};font-size:9px;font-weight:700;"
            f"padding:3px 8px;border-radius:8px;")
        h.addWidget(mark)
        h.addWidget(name)
        h.addWidget(self._version)
        h.addStretch()

        # ── Nickname, centered ───────────────────────────────────────────────
        self._handle = QLabel(handle)
        self._handle.setStyleSheet(f"color:{C_MUTE};font-size:11px;font-weight:600;"
                                   f"background:transparent;")
        h.addWidget(self._handle)
        h.addStretch()

        # ── Theme ────────────────────────────────────────────────────────
        self._light_btn = _IconButton("☀", message('Light theme'), checkable=True)
        self._dark_btn = _IconButton("☾", message('Dark theme'), checkable=True)
        self._light_btn.clicked.connect(lambda: self._set_theme("light"))
        self._dark_btn.clicked.connect(lambda: self._set_theme("dark"))
        h.addWidget(self._light_btn)
        h.addWidget(self._dark_btn)
        h.addSpacing(4)

        # ── Langue ───────────────────────────────────────────────────────
        self._lang_btn = QPushButton()
        self._lang_btn.setFixedHeight(26)
        self._lang_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._lang_btn.setStyleSheet(f"""
            QPushButton {{ background:transparent; color:{C_TEXT};
                           border:none; border-radius:8px;
                           padding:0 8px; font-size:11px; font-weight:700; }}
            QPushButton:hover {{ background:{C_BG3}; }}
        """)
        self._lang_btn.clicked.connect(self._toggle_language)
        h.addWidget(self._lang_btn)

        gear = _IconButton("⚙", message('Settings'))
        gear.clicked.connect(self.settings_clicked.emit)
        h.addWidget(gear)
        h.addSpacing(6)

        # ── System buttons ──────────────────────────────────────────────
        mini = _SysButton("—")
        mini.clicked.connect(self._win.showMinimized)
        self._maxi = _SysButton("□")
        self._maxi.clicked.connect(self._toggle_max)
        close = _SysButton("✕", danger=True)
        close.clicked.connect(self._win.close)
        h.addWidget(mini)
        h.addWidget(self._maxi)
        h.addWidget(close)

        self._sync_theme_buttons()
        self._sync_language_button()

    # ── State ─────────────────────────────────────────────────────────────
    def set_handle(self, text: str):
        self._handle.setText(text or "")

    def _set_theme(self, theme: str):
        self._theme = theme
        self._sync_theme_buttons()
        self.theme_toggled.emit(theme)

    def _sync_theme_buttons(self):
        self._light_btn.setChecked(self._theme == "light")
        self._dark_btn.setChecked(self._theme == "dark")

    def set_language(self, language, effective_language, using_fallback):
        self._lang = language
        self._effective_language = effective_language
        self._using_fallback = using_fallback
        self._sync_language_button()

    def _toggle_language(self):
        menu = QMenu(self._lang_btn)
        menu.setObjectName("language_menu")
        for code, label in zip(LANGUAGES, (tr("System default"), "English", "Deutsch", "Français")):
            action = menu.addAction(label)
            action.setData(code)
            action.setCheckable(True)
            action.setChecked(code == self._lang)
        selected = menu.exec(self._lang_btn.mapToGlobal(self._lang_btn.rect().bottomLeft()))
        if selected is not None:
            self.language_changed.emit(selected.data())
        menu.deleteLater()

    def _sync_language_button(self):
        code = self._effective_language.upper()
        bind_text(self._lang_btn, code)
        if self._using_fallback:
            tooltip = message("Language unavailable. Using English. Your preference is still selected in the menu.")
        elif self._lang == "system":
            tooltip = message("System default")
        else:
            tooltip = message("Language")
        bind_text(self._lang_btn, tooltip, "setToolTip")

    def _toggle_max(self):
        if self._win.isMaximized() or self._win.isFullScreen():
            self._win.showNormal()
            self._maxi.setText("□")
        else:
            self._win.showMaximized()
            self._maxi.setText("❐")

    # ── Moving the window ────────────────────────────────────────
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = e.globalPosition().toPoint() - self._win.frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e):
        if self._drag_offset is not None and e.buttons() & Qt.MouseButton.LeftButton:
            if self._win.isMaximized() or self._win.isFullScreen():   # "take off" an enlarged window
                self._win.showNormal()
                self._maxi.setText("□")
                self._drag_offset = QPoint(self._win.width() // 2, TITLEBAR_HEIGHT // 2)
            self._win.move(e.globalPosition().toPoint() - self._drag_offset)
            e.accept()

    def mouseReleaseEvent(self, e):
        self._drag_offset = None

    def mouseDoubleClickEvent(self, e):
        self._toggle_max()
