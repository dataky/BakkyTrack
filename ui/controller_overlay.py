"""Controller overlay rendered entirely in Qt with SVG assets and a minimal canvas.

Previously, QWebEngineView loaded gamepad/overlay.html using Chromium (~196 MB)
in a separate process. ControllerCanvas in ui/controller_render.py now draws
those same SVG assets directly."""
from i18n import tr
import sys, os, json, math
from PyQt6.QtCore import Qt, QUrl, QTimer, QPoint, QRectF, QPointF
from PyQt6.QtWidgets import QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QApplication, QStackedWidget
from PyQt6.QtGui import QColor, QFont, QPainter, QBrush, QPen
from ui.controller_render import ControllerCanvas
from config import Config, BASE_DIR
from style import C_BG, C_TEXT, C_MUTE
from gamepad_state import get_gamepad_state, pump
from utils import enforce_topmost

class _CtrlCanvas(QWidget):
    _LB = 0x0100; _RB = 0x0200
    _A  = 0x1000; _B  = 0x2000; _X  = 0x4000; _Y  = 0x8000

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._state = None
        self._hue = -1         # -1 = default
        self._brightness = 100 # 100 = normal
        
        # Cache fonts
        self._font_none = QFont("Segoe UI", 9)
        self._font_btn = QFont("Segoe UI", 8, QFont.Weight.Bold)
        self._font_abxy = QFont("Segoe UI", 8, QFont.Weight.Black)

    def set_state(self, s):
        self._state = s
        self.update()

    def set_color(self, hue: int, brightness: int = 100):
        self._hue = hue
        self._brightness = brightness
        self.update()

    def _tint_color(self, base_color: QColor) -> QColor:
        """Apply hue-rotate and brightness to a QColor."""
        if self._hue == -1 and self._brightness == 100:
            return base_color
        h, s, l, a = base_color.getHsl()
        if h == -1:  # achromatic (gray/white/black)
            # For grayscale, only apply brightness
            factor = self._brightness / 100.0
            v = base_color.red()
            v2 = max(0, min(255, int(v * factor)))
            return QColor(v2, v2, v2, a)
        # Apply hue rotation
        if self._hue >= 0:
            h = (h + self._hue) % 360
        # Apply brightness via lightness
        if self._brightness != 100:
            factor = self._brightness / 100.0
            l = max(0, min(255, int(l * factor)))
        c = QColor()
        c.setHsl(h, s, l, a)
        return c

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Scale painter to fit current widget size (reference width is 280)
        scale_factor = self.width() / 280.0
        p.scale(scale_factor, scale_factor)
        
        if self._state is None:
            p.setFont(self._font_none)
            p.setPen(QColor(120, 125, 140))
            p.drawText(QRectF(0, 0, 280, 176), Qt.AlignmentFlag.AlignCenter, tr('No controller detected'))
            p.end()
            return
            
        gp = self._state.Gamepad
        btns = gp.wButtons
        lt = gp.bLeftTrigger / 255.0
        rt = gp.bRightTrigger / 255.0
        lx = gp.sThumbLX / 32768.0
        ly = -gp.sThumbLY / 32768.0
        rx = gp.sThumbRX / 32768.0
        ry = -gp.sThumbRY / 32768.0
        
        rw, rh = 90, 22
        lx0 = 12
        rx0 = 280 - 12 - rw
        top = 4
        
        self._draw_btn_rect(p, lx0, top, "LT", lt, analog=True)
        self._draw_btn_rect(p, lx0, top + 28, "LB", bool(btns & self._LB), analog=False)
        self._draw_btn_rect(p, rx0, top, "RT", rt, analog=True)
        self._draw_btn_rect(p, rx0, top + 28, "RB", bool(btns & self._RB), analog=False)
        
        stick_cx = lx0 + rw // 2
        stick_cy = top + 28 + rh + 10 + 46
        self._draw_stick(p, stick_cx, stick_cy, lx, ly, R=46)
        
        abxy_cx = rx0 + rw // 2
        abxy_cy = stick_cy
        self._draw_abxy(p, abxy_cx, abxy_cy, btns)
        p.end()

    def _draw_btn_rect(self, p, x, y, label, value, analog):
        rw, rh = 90, 22
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(55, 58, 72)))
        p.drawRoundedRect(QRectF(x, y, rw, rh), 4, 4)
        
        fill = float(value) if analog else (1.0 if value else 0.0)
        if fill > 0.02:
            fill_w = max(6.0, rw * fill)
            col = self._tint_color(QColor("#4a9eff")) if analog else self._tint_color(QColor(200, 205, 220))
            p.setBrush(QBrush(col))
            p.drawRoundedRect(QRectF(x, y, fill_w, rh), 4, 4)
            
        p.setFont(self._font_btn)
        pressed = fill > 0.05
        p.setPen(QColor(255, 255, 255) if pressed else QColor(155, 160, 175))
        p.drawText(QRectF(x, y, rw, rh), Qt.AlignmentFlag.AlignCenter, label)

    def _draw_stick(self, p, cx, cy, dx, dy, R=46):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(18, 20, 28, 255)))
        p.drawEllipse(QPointF(cx, cy), R, R)
        
        p.setPen(QPen(QColor(65, 70, 88), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), R, R)
        
        p.setPen(QPen(QColor(50, 56, 74), 1))
        p.drawLine(QPointF(cx - R + 4, cy), QPointF(cx + R - 4, cy))
        p.drawLine(QPointF(cx, cy - R + 4), QPointF(cx, cy + R - 4))
        
        DEAD = 0.1
        travel = R - 14
        mag = math.hypot(dx, dy)
        if mag <= DEAD:
            ux, uy = 0.0, 0.0
        else:
            m = min(mag, 1.0)
            nm = (m - DEAD) / (1.0 - DEAD)
            s = nm / mag
            ux, uy = dx * s, dy * s
            
        moving = mag > DEAD
        px = cx + ux * travel
        py = cy + uy * travel
        
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(0, 0, 0, 70)))
        p.drawEllipse(QPointF(px + 1, py + 2), 16, 16)
        
        ball_col = self._tint_color(QColor("#5ab4ff")) if moving else QColor(110, 118, 145)
        p.setBrush(QBrush(ball_col))
        p.setPen(QPen(QColor(180, 185, 200, 80), 1))
        p.drawEllipse(QPointF(px, py), 16, 16)
        
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(255, 255, 255, 45)))
        p.drawEllipse(QPointF(px - 4, py - 4), 6, 6)

    def _draw_abxy(self, p, cx, cy, btns):
        D = 30
        R = 15
        layout = [("Y", self._Y, 0, -D, "#FFD700"), ("B", self._B, D, 0, "#FF3D57"),
                  ("A", self._A, 0, D, "#3AE08A"), ("X", self._X, -D, 0, "#1A8CFF")]
        p.setFont(self._font_abxy)
        for label, mask, ox, oy, color in layout:
            pressed = bool(btns & mask)
            bx = cx + ox
            by = cy + oy
            col = self._tint_color(QColor(color))
            p.setPen(Qt.PenStyle.NoPen)
            if pressed:
                h_col = self._tint_color(QColor(color))
                h_col.setAlpha(60)
                p.setBrush(QBrush(h_col))
                p.drawEllipse(QPointF(bx, by), R + 6, R + 6)
                p.setBrush(QBrush(col))
            else:
                tint = self._tint_color(QColor(color))
                tint.setAlpha(40)
                p.setBrush(QBrush(tint))
                
            p.setPen(QPen(col, 1.5))
            p.drawEllipse(QPointF(bx, by), R, R)
            
            p.setPen(QColor(255, 255, 255, 255 if pressed else 210) if pressed else col)
            p.drawText(QRectF(bx - R, by - R, R * 2, R * 2), Qt.AlignmentFlag.AlignCenter, label)


class ControllerOverlay(QMainWindow):
    def __init__(self, mode="transparent", config=None):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool | Qt.WindowType.BypassWindowManagerHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        # Force transparent mode (always without background/title bar)
        self._mode = "transparent"
        self._config = config
        self._drag_pos = None

        # Main layout container
        self.central_widget = QWidget()
        self.central_widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.layout = QVBoxLayout(self.central_widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        self.setCentralWidget(self.central_widget)

        # QStackedWidget setup to clean switch layouts
        self.stacked_widget = QStackedWidget(self.central_widget)
        self.layout.addWidget(self.stacked_widget)

        # SVG native (replaces QWebEngineView) — simple QWidget,
        # no external process: no need to create it lazyly.
        self.svg_canvas = ControllerCanvas()
        self.stacked_widget.addWidget(self.svg_canvas)

        # PyQt Canvas setup (Minimalist)
        self.canvas = _CtrlCanvas()
        self.stacked_widget.addWidget(self.canvas)

        # Set size and modes
        self.update_size_and_styles()

        # Apply saved color after a short delay (page needs to load first)
        self._pending_color_apply = True

        # Timers
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll)
        self._top_timer = QTimer(self)
        self._top_timer.timeout.connect(self._enforce_topmost)
        self._top_timer.setInterval(2000)

    # Dragging logic on the entire window
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton and self._drag_pos:
            self.move(e.globalPosition().toPoint() - self._drag_pos)
            e.accept()

    def mouseReleaseEvent(self, e):
        if self._drag_pos and self._config:
            p = self.pos()
            screen = QApplication.primaryScreen().geometry()
            sw, sh = screen.width(), screen.height()
            self._config["pos_ctrl_overlay"] = (p.x() / sw, p.y() / sh)
            self._config.save()
            self._drag_pos = None
            e.accept()

    # Resizing with Mouse Wheel Scroll
    def wheelEvent(self, e):
        delta = e.angleDelta().y()
        width = self._config.get("controller_overlay_width", 350) if self._config else 350
        if delta > 0:
            width = min(800, width + 15)
        else:
            width = max(150, width - 15)
            
        if self._config:
            self._config["controller_overlay_width"] = width
            self._config.save()
            
        self.update_size_and_styles()
        e.accept()

    def update_size_and_styles(self):
        width = self._config.get("controller_overlay_width", 350) if self._config else 350

        ctype = self._config.get("controller_overlay_type", "auto") if self._config else "auto"
        if ctype == "minimalist":
            height_ctrl = int(width * 0.628)
            self.stacked_widget.setCurrentWidget(self.canvas)
        else:
            if ctype == "xbox":
                height_ctrl = int(width * 0.84)
            elif ctype == "ps4":
                height_ctrl = int(width * 0.742)
            else:
                height_ctrl = int(width * 0.792)
            self.stacked_widget.setCurrentWidget(self.svg_canvas)

        self.setFixedSize(width, height_ctrl)

    def set_mode(self, mode):
        # Always transparent!
        self._mode = "transparent"
        self.update_size_and_styles()

    def showEvent(self, e):
        super().showEvent(e)
        self._top_timer.start()
        self._enforce_topmost()
        # The overlay becomes visible: this is where Chromium is really needed
        # (except in 'minimalist' mode, which remains on the Qt canvas).
        self.update_size_and_styles()
        if not self._poll_timer.isActive():
            self._poll_timer.start(16)
        # Apply saved color once page is loaded
        if self._pending_color_apply and self._config:
            self._pending_color_apply = False
            QTimer.singleShot(800, self._apply_saved_color)
        if not hasattr(self, "_pos_restored"):
            self._pos_restored = True
            if self._config:
                pos = self._config.get("pos_ctrl_overlay")
                if pos and len(pos) == 2:
                    screen = QApplication.primaryScreen().geometry()
                    sw, sh = screen.width(), screen.height()
                    x = int(pos[0]) if float(pos[0]) > 1.0 else int(pos[0] * sw)
                    y = int(pos[1]) if float(pos[1]) > 1.0 else int(pos[1] * sh)
                    self.move(int(x), int(y))
                    return
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right()-self.width()-20, screen.bottom()-self.height()-60)

    def hideEvent(self, e):
        super().hideEvent(e)
        self._poll_timer.stop()
        self._top_timer.stop()
        self._last_resolved_type = None
        self._last_js_data = None

    def _enforce_topmost(self):
        enforce_topmost(self)

    def _apply_saved_color(self):
        """Apply saved hue/brightness to the overlay on startup."""
        if self._config:
            hue = self._config.get("controller_overlay_hue", -1)
            brightness = self._config.get("controller_overlay_brightness", 100)
            self.apply_color(hue, brightness)
            
            if getattr(self, "_last_resolved_type", None):
                self.svg_canvas.set_controller_type(self._last_resolved_type)

    @staticmethod
    def _hue_to_hex(hue: int, brightness: int = 100) -> str | None:
        """Convert hue (0-360, or special 999=white, 998=black, -1=default) to a hex color string.
        Returns None if hue == -1 (default/no color).
        """
        if hue == -1:
            return None
        # Special: 998 = black
        if hue == 998:
            v = max(0, min(40, int(40 * brightness / 100)))
            return f"#{v:02x}{v:02x}{v:02x}"
        # Special: 999 = white/grey
        if hue >= 999:
            v = max(0, min(255, int(240 * brightness / 100)))
            return f"#{v:02x}{v:02x}{v:02x}"
        import colorsys
        # HSL with fixed saturation for vivid colors
        h = hue / 360.0
        s = 0.75
        l = 0.45 * (brightness / 100.0)
        l = max(0.0, min(1.0, l))
        r, g, b = colorsys.hls_to_rgb(h, l, s)
        ri, gi, bi = int(r * 255), int(g * 255), int(b * 255)
        return f"#{ri:02x}{gi:02x}{bi:02x}"

    def apply_color(self, hue: int, brightness: int = 100):
        """Apply color to the controller overlay.
        hue=-1: default SVG colors.
        hue=0..360: hue angle.
        hue=999: white/grey.
        brightness: 50..200.
        """
        try:
            ctype = self._config.get("controller_overlay_type", "auto") if self._config else "auto"
            if ctype == "minimalist":
                self.canvas.set_color(hue, brightness)
                return

            # hex_color = None → original colors of SVG
            self.svg_canvas.set_color(self._hue_to_hex(hue, brightness))
        except Exception:
            pass

    def _poll(self):
        try:
            from gamepad_state import get_detected_controller_type
            state = get_gamepad_state(0)
            
            ctype = self._config.get("controller_overlay_type", "auto") if self._config else "auto"
            
            if ctype == "minimalist":
                self.canvas.set_state(state)
            else:
                if ctype == "auto":
                    resolved_type = get_detected_controller_type()
                else:
                    resolved_type = ctype
                    
                if state:
                    gp = state.Gamepad
                    data = (gp.wButtons, gp.bLeftTrigger, gp.bRightTrigger,
                            gp.sThumbLX, gp.sThumbLY, gp.sThumbRX, gp.sThumbRY)
                else:
                    gp = None
                    data = None

                # Repaint only if type or state has changed
                type_changed = resolved_type != getattr(self, "_last_resolved_type", None)
                data_changed = data != getattr(self, "_last_js_data", None)

                if type_changed or data_changed:
                    self._last_resolved_type = resolved_type
                    self._last_js_data = data
                    if type_changed:
                        self.svg_canvas.set_controller_type(resolved_type)
                    if data_changed:
                        self.svg_canvas.set_state(gp)
        except Exception:
            pass

    def closeEvent(self, e):
        try:
            self._poll_timer.stop()
            self._top_timer.stop()
        except Exception:
            pass
        super().closeEvent(e)
