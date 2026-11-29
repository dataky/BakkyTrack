#!/usr/bin/env python3
"""BakkyTrack application entry point."""
import sys
import os
import asyncio
import logging
from datetime import datetime

if sys.platform == 'win32':
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    except Exception:
        pass

# ── Guarantees that the project root is in sys.path ──────────────────
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# ────────────────────────────────────────────────────────────────────────

# PyInstaller places Qt DLLs in ``_internal/PyQt6/Qt6/bin``. On some Windows
# installations the loader can choose a different Qt DLL from PATH and cause
# an ImportError. Add the bundled directory before importing PyQt6.
_QT_DLL_DIR_HANDLE = None
if getattr(sys, "frozen", False) and sys.platform == "win32":
    _frozen_root = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    _qt_dll_dir = os.path.join(_frozen_root, "PyQt6", "Qt6", "bin")
    if os.path.isdir(_qt_dll_dir):
        try:
            _QT_DLL_DIR_HANDLE = os.add_dll_directory(_qt_dll_dir)
        except (AttributeError, OSError):
            # Windows 7 / exotic environment: the PyInstaller hook
            # remains the back-up mechanism for DLL resolution.
            pass

# ── File logger : redirects all print() in %LOCALAPPDATA%/BakkyTrack/logs/ ──
_LOG_DIR = os.path.join(os.environ.get('LOCALAPPDATA', os.path.dirname(os.path.abspath(__file__))), "BakkyTrack", "logs")
os.makedirs(_LOG_DIR, exist_ok=True)

# Automatic cleaning of old logs (keep only the 5 most recent)
try:
    _log_files = []
    for _f in os.listdir(_LOG_DIR):
        if _f.startswith("bakkytrack_") and _f.endswith(".log"):
            _path = os.path.join(_LOG_DIR, _f)
            _log_files.append((_path, os.path.getmtime(_path)))
    # Sort by date of decreasing modification (from most recent to oldest)
    _log_files.sort(key=lambda x: x[1], reverse=True)
    # Delete all files beyond the 5 most recent ones
    for _path, _ in _log_files[5:]:
        try:
            os.remove(_path)
        except Exception:
            pass
except Exception:
    pass

_LOG_FILE = os.path.join(_LOG_DIR, f"bakkytrack_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

import atexit as _atexit
from services.async_log import AsyncTeeLogger

# Keep disk and console writes off the Qt thread. The logger uses a bounded queue.
sys.stdout = AsyncTeeLogger(_LOG_FILE, sys.stdout)
sys.stderr = sys.stdout
# Flush accepted messages on exit, with a timeout if the output stays blocked.
_atexit.register(sys.stdout.close)
print("= BakkyTrack started =")
print(f"Log file: {_LOG_FILE}")
# ──────────────────────────────────────────────────────────────────────────

from PyQt6.QtWidgets import QApplication, QSplashScreen
from PyQt6.QtGui import QPixmap, QIcon
from PyQt6.QtCore import Qt as _Qt
from config import BASE_DIR, DEFAULT_ICON_B64, Config
from i18n import LanguageManager, tr
from style import APP_STYLE, C_BG, C_MUTE
from ui.main_window import MainApp


def _create_splash():
    """Paint the startup splash screen."""
    from PyQt6.QtCore import Qt as _QtCore
    from PyQt6.QtGui import QPainter, QLinearGradient, QColor, QFont as _QFont, QPen
    
    size = (480, 160)
    splash_px = QPixmap(*size)
    splash_px.fill(_QtCore.GlobalColor.transparent)
    
    p = QPainter(splash_px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    
    # Degraded background
    g = QLinearGradient(0, 0, size[0], size[1])
    g.setColorAt(0.0, QColor("#0E111A"))
    g.setColorAt(0.5, QColor("#080A12"))
    g.setColorAt(1.0, QColor("#0E111A"))
    p.setBrush(g)
    p.setPen(_QtCore.PenStyle.NoPen)
    p.drawRoundedRect(0, 0, size[0], size[1], 12, 12)
    
    # Subtle border
    pen = QPen(QColor(26, 140, 255, 60))
    pen.setWidth(1)
    p.setPen(pen)
    p.setBrush(_QtCore.BrushStyle.NoBrush)
    p.drawRoundedRect(1, 1, size[0]-2, size[1]-2, 12, 12)
    
    # Text
    font_big = _QFont("Segoe UI", 18, _QFont.Weight.Black)
    p.setFont(font_big)
    p.setPen(QColor("#E8ECF4"))
    p.drawText(24, 40, 300, 50, _QtCore.AlignmentFlag.AlignLeft | _QtCore.AlignmentFlag.AlignVCenter, "BakkyTrack")
    
    font_sub = _QFont("Segoe UI", 9, _QFont.Weight.Medium)
    p.setFont(font_sub)
    p.setPen(QColor("#5A6A82"))
    p.drawText(24, 80, 300, 30, _QtCore.AlignmentFlag.AlignLeft | _QtCore.AlignmentFlag.AlignVCenter, tr('Rocket League Stats Tracker'))
    
    # Loading indicator
    font_small = _QFont("Segoe UI", 9, _QFont.Weight.Medium)
    p.setFont(font_small)
    p.setPen(QColor("#3AE08A"))
    p.drawText(24, 130, 300, 20, _QtCore.AlignmentFlag.AlignLeft | _QtCore.AlignmentFlag.AlignVCenter, tr('● Loading…'))
    
    # Blue line at bottom
    g2 = QLinearGradient(0, 0, size[0], 0)
    g2.setColorAt(0.0, QColor("#1A8CFF"))
    g2.setColorAt(0.5, QColor("#00CFFF"))
    g2.setColorAt(1.0, QColor("#1A8CFF"))
    p.setBrush(g2)
    p.setPen(_QtCore.PenStyle.NoPen)
    p.drawRoundedRect(24, size[1]-12, size[0]-48, 3, 2, 2)
    
    p.end()
    return QSplashScreen(splash_px, _Qt.WindowType.WindowStaysOnTopHint)


def main():
    if sys.platform == "win32":
        # A theme change can restart the application.
        # Wait until the old instance has released its mutex
        # and port before creating the new window.
        parent_pid = os.environ.pop("BAKKYTRACK_RESTART_PARENT", "")
        if parent_pid:
            try:
                import psutil
                psutil.Process(int(parent_pid)).wait(timeout=15)
            except (ValueError, ImportError):
                pass
            except Exception:
                pass
    app = QApplication(sys.argv)
    config = Config()
    language = LanguageManager(app, config.get("ui_language"))
    if sys.platform == "win32":
        import ctypes
        _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "BakkyTrack_SingleInstance")
        if ctypes.windll.kernel32.GetLastError() == 183:
            ctypes.windll.user32.MessageBoxW(0, tr("BakkyTrack is already running."), "BakkyTrack", 0x30)
            sys.exit(0)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLE)
    font = app.font(); font.setFamily("Segoe UI"); font.setPointSize(10)
    app.setFont(font)

    icon = None
    for name in ["logo.png", "logo.ico", "logo.jpg", "logo.jpeg", "logo.bmp", "logo.webp"]:
        candidate = os.path.join(BASE_DIR, name)
        if os.path.exists(candidate):
            px = QPixmap(candidate)
            if not px.isNull(): icon = QIcon(px); break
    if icon is None:
        import base64
        px = QPixmap(); px.loadFromData(base64.b64decode(DEFAULT_ICON_B64))
        if not px.isNull(): icon = QIcon(px)
    if icon: app.setWindowIcon(icon)

    splash = _create_splash()
    splash.show()
    app.processEvents()

    win = MainApp(config=config, language=language)
    if icon: win.setWindowIcon(icon)
    
    # Fade animation
    win.setWindowOpacity(0.0)
    splash.finish(win)
    win.show()
    win.raise_()
    win.activateWindow()
    
    from PyQt6.QtCore import QPropertyAnimation
    anim = QPropertyAnimation(win, b"windowOpacity")
    anim.setDuration(300)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.start()
    
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
