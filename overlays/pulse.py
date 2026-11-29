"""Auto-generated — overlay plugin for RL Tracker. (pulse edition)"""
from i18n import bind_text, message, number
import sys, os
from PyQt6.QtCore    import Qt, QTimer, QRectF, QByteArray, QPointF, QPropertyAnimation, QEasingCurve
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QStackedWidget, QGraphicsOpacityEffect
from PyQt6.QtGui     import (QColor, QPainter, QBrush, QPen, QLinearGradient,
                              QRadialGradient, QFont, QPolygonF, QCursor, QFontDatabase, QPainterPath)
from PyQt6.QtSvg     import QSvgRenderer

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(os.path.join(__file__, "..")))
from PyQt6.QtGui import QPixmap

_RANK_FOLDER = os.path.join(BASE_DIR, "all rank")
_rank_cache: dict = {}

def _get_rank_pixmap(tier_id: int, size: int = 24):
    key = (tier_id, size)
    if key in _rank_cache:
        return _rank_cache[key]
    path = os.path.join(_RANK_FOLDER, f"{tier_id}.png")
    if os.path.exists(path):
        pm = QPixmap(path)
        if not pm.isNull():
            scaled = pm.scaled(size, size,
                               Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
            _rank_cache[key] = scaled
            return scaled
    _rank_cache[key] = None
    return None

# ── Palette ──────────────────────────────────────────────────────────────────
C_BG      = "#080A10"
C_SURFACE = "#0E1118"
C_BORDER  = "#1E2535"
C_BLUE    = "#3D9EFF"
C_CYAN    = "#00D4FF"
C_GREEN   = "#00E676"
C_GREEN2  = "#00B84A"
C_RED     = "#FF3D57"
C_RED2    = "#CC1F2E"
C_GOLD    = "#FFD700"
C_TEXT    = "#D6DDF0"
C_MUTE    = "#4A5570"
C_SEP     = "#1C2232"


class _GlowDot(QWidget):
    """Small separator light point."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(6, 36)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = 3, 18
        g = QRadialGradient(cx, cy, 4)
        g.setColorAt(0.0, QColor(100, 120, 180, 160))
        g.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(cx - 4, cy - 4, 8, 8)
        p.end()


class _StatSeg(QWidget):
    """A label + value segment, with hover glow."""

    def __init__(self, key, label, color, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._color = color
        self._hovered = False
        self.setMouseTracking(True)

        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 10, 0)
        h.setSpacing(5)

        self._lbl_w = bind_text(QLabel(), label)
        self._lbl_w.setStyleSheet(
            "color:rgba(140,155,190,0.50);"
            "font-size:7px;"
            "letter-spacing:2px;"
            "font-weight:700;"
            "background:transparent;"
        )

        self._val_w = QLabel("--")
        self._val_w.setStyleSheet(
            f"color:{color};"
            "font-size:14px;"
            "font-weight:900;"
            "background:transparent;"
            "letter-spacing:-0.5px;"
        )

        h.addWidget(self._lbl_w)
        h.addWidget(self._val_w)
        self._key = key

    def set_value(self, text, color=None):
        self._val_w.setText(text)
        if color:
            self._val_w.setStyleSheet(
                f"color:{color};"
                "font-size:14px;"
                "font-weight:900;"
                "background:transparent;"
                "letter-spacing:-0.5px;"
            )

    def enterEvent(self, event):
        self._hovered = True
        self.update()

    def leaveEvent(self, event):
        self._hovered = False
        self.update()

    def paintEvent(self, event):
        if not self._hovered:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        c = QColor(self._color)
        c.setAlpha(18)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(c))
        p.drawRoundedRect(QRectF(2, 4, w - 4, h - 8), 6, 6)
        p.end()


class _PulseCard(QWidget):
    """
    Ultra-compact Pulse overlay with a 400×40 horizontal bar.
    Premium design: satin background, micro-separators, two-tone WR bar.
    """

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(400, 40)
        self._winrate = 0.5
        self._target_winrate = 0.5
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick_winrate)
        self._anim_timer.setInterval(16)
        self._segs: dict[str, _StatSeg] = {}
        self._build()

    def _build(self):
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 10, 0)
        lay.setSpacing(0)

        # ── Icon of rank ─────────────────────────────────────────────────
        self._rank_icon = QLabel()
        self._rank_icon.setFixedSize(24, 24)
        self._rank_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._rank_icon.setStyleSheet("background:transparent;")
        lay.addWidget(self._rank_icon)

        def sep():
            return _GlowDot()

        def seg(key, label, color):
            s = _StatSeg(key, label, color, self)
            self._segs[key] = s
            return s

        lay.addWidget(seg("mmr",    "MMR",  C_CYAN))
        lay.addWidget(sep())
        lay.addWidget(seg("delta",  "Δ",    "#aaaaaa"))
        lay.addWidget(sep())
        lay.addWidget(seg("wins",   message('W'),    C_GREEN))
        lay.addWidget(sep())
        lay.addWidget(seg("losses", message('L'),    C_RED))
        lay.addWidget(sep())
        lay.addWidget(seg("stk",    message('STK'),  C_GREEN))

    # ── Smooth win rate bar animation ─────────────────────────────────
    def _tick_winrate(self):
        diff = self._target_winrate - self._winrate
        if abs(diff) < 0.002:
            self._winrate = self._target_winrate
            self._anim_timer.stop()
        else:
            self._winrate += diff * 0.12
        self.update()

    # ── Rendering ─────────────────────────────────────────────────────────────
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        R = h // 2   # radius of corners

        # — Main body: semi-transparent dark background —
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), R, R)

        p.setPen(Qt.PenStyle.NoPen)

        # Background
        p.setBrush(QBrush(QColor(10, 12, 18, 225)))
        p.drawPath(path)

        # Subtle reflection at the top (highlight)
        hl = QLinearGradient(0, 0, 0, h * 0.55)
        hl.setColorAt(0.0, QColor(255, 255, 255, 12))
        hl.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(hl))
        p.drawPath(path)

        # — Winrate bar at the bottom (3px) — clipped in the tablet —
        bar_h = 3
        bar_y = h - bar_h
        win_w = max(0, min(w, int(w * self._winrate)))

        p.setClipPath(path)   # ← clip: the bar stays in rounded corners

        if win_w > 0:
            g = QLinearGradient(0, 0, win_w, 0)
            g.setColorAt(0.0, QColor(C_GREEN2))
            g.setColorAt(1.0, QColor(C_GREEN))
            p.setBrush(QBrush(g))
            p.drawRect(QRectF(0, bar_y, win_w, bar_h))

        if win_w < w:
            g2 = QLinearGradient(win_w, 0, w, 0)
            g2.setColorAt(0.0, QColor(C_RED2))
            g2.setColorAt(1.0, QColor(C_RED))
            p.setBrush(QBrush(g2))
            p.drawRect(QRectF(win_w, bar_y, w - win_w, bar_h))

        p.setClipping(False)  # ← release the clip for the continuation

        # Glow around the tablet (peripheral glow)
        glow = QRadialGradient(w / 2, h / 2, w * 0.55)
        glow.setColorAt(0.0, QColor(0, 0, 0, 0))
        glow.setColorAt(0.7, QColor(0, 0, 0, 0))
        glow.setColorAt(1.0, QColor(30, 150, 255, 14))
        p.setBrush(QBrush(glow))
        p.drawPath(path)

        # — Thin border ─────────────────────────────────────────────────
        pen = QPen(QColor(40, 55, 90, 150))
        pen.setWidthF(0.8)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(0.4, 0.4, w - 0.8, h - 0.8), R, R)

        p.end()

    # ── Updating data ───────────────────────────────────────────
    def update_stats(self, d: dict, mmr_mode: str = "both"):
        mmr    = d.get("mmr")
        chg    = d.get("mmr_change", 0)
        sv     = d.get("streak_val", 0)
        st     = d.get("streak_type", "")
        wins   = d.get("wins", 0)
        losses = d.get("losses", 0)
        total  = wins + losses

        # Winrate with animation
        self._target_winrate = (wins / total) if total > 0 else 0.5
        if not self._anim_timer.isActive():
            self._anim_timer.start()

        # Icon of rank
        pm = _get_rank_pixmap(d.get("tier_id", 0), 24)
        if pm:
            self._rank_icon.setPixmap(pm)
        else:
            self._rank_icon.clear()

        # MMR
        self._segs["mmr"].set_value(number(mmr) if mmr and mmr_mode != "delta" else "")

        # Delta MMR
        if chg and mmr_mode != "mmr":
            sign = "+" if chg > 0 else ""
            clr  = C_GREEN if chg > 0 else C_RED
            self._segs["delta"].set_value(f"{sign}{chg}", clr)
        else:
            self._segs["delta"].set_value("")

        # W / L
        self._segs["wins"].set_value(number(wins) if wins else "--")
        self._segs["losses"].set_value(number(losses) if losses else "--")

        # Streak
        if sv and sv > 0:
            clr = C_GREEN if st == "win" else C_RED
            pfx = "+" if st == "win" else "-"
            self._segs["stk"].set_value(f"{pfx}{sv}", clr)
        else:
            self._segs["stk"].set_value("--", C_MUTE)


OVERLAY_NAME = 'pulse'
OVERLAY_SIZE = (400, 40)
Overlay = _PulseCard