"""Three sober session overlays, without additional animation or polling."""

from i18n import fitted_font, number, percent, rank_name, tr
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from utils import get_rank_pixmap


BLUE = QColor("#438FF4")
GREEN = QColor("#41BA8A")
RED = QColor("#E46D73")


def _text(painter, text, x, y, width, height, size, color, weight=QFont.Weight.Normal,
          alignment=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter):
    font = QFont("Segoe UI")
    font.setPixelSize(size)
    font.setWeight(weight)
    text = str(text)
    painter.setFont(fitted_font(font, text, width))
    painter.setPen(color)
    painter.drawText(QRectF(x, y, width, height), alignment, text)


def _rank_icon(painter, stats, x, y, size):
    pixmap = get_rank_pixmap(stats.get("tier_id", 0), size)
    if pixmap is not None:
        painter.drawPixmap(x, y, pixmap)


def _delta(stats):
    try:
        value = int(stats.get("mmr_change") or 0)
    except (ValueError, TypeError):
        value = 0
    return (f"{value:+d}" if value else "±0", GREEN if value > 0 else RED if value < 0 else None)


class _ModernOverlay(QWidget):
    SIZE = (300, 100)

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(*self.SIZE)
        self._stats = {}
        self._mmr_mode = "both"

    def update_stats(self, stats, mmr_mode="both"):
        self._stats = dict(stats or {})
        self._mmr_mode = mmr_mode
        self.update()

    @property
    def mmr_text(self):
        if self._mmr_mode == "delta":
            return _delta(self._stats)[0]
        mmr = self._stats.get("mmr")
        return "—" if mmr is None else number(mmr)

    @property
    def rank_text(self):
        return rank_name(self._stats.get("rank"))

    @property
    def winrate(self):
        wins = max(0, int(self._stats.get("wins") or 0))
        losses = max(0, int(self._stats.get("losses") or 0))
        return wins / (wins + losses) if wins + losses else 0.5


class HarmonyOverlay(_ModernOverlay):
    """Clear card for OBS, with row, MMR and session balance."""

    SIZE = (396, 116)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 42))
        p.drawRoundedRect(QRectF(3, 6, 390, 108), 20, 20)
        p.setBrush(QColor(250, 252, 255, 248))
        p.setPen(QPen(QColor(62, 106, 160, 55), 1))
        p.drawRoundedRect(QRectF(2, 2, 390, 108), 20, 20)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(BLUE)
        p.drawRoundedRect(QRectF(20, 16, 47, 4), 2, 2)
        _rank_icon(p, self._stats, 21, 32, 30)
        dark = QColor("#17283F")
        muted = QColor("#687A91")
        _text(p, tr("RANKED SESSION"), 60, 27, 164, 17, 10, muted, QFont.Weight.DemiBold)
        _text(p, self.rank_text, 60, 45, 166, 21, 13, dark, QFont.Weight.Bold)
        _text(p, self.mmr_text, 20, 67, 132, 37, 32, dark, QFont.Weight.Bold)
        if self._mmr_mode == "both":
            delta, delta_color = _delta(self._stats)
            _text(p, delta, 150, 78, 62, 21, 15,
                  delta_color or muted, QFont.Weight.Bold)
        _text(p, "MMR" if self._mmr_mode != "delta" else tr("DELTA"), 202, 83, 38, 14, 9, muted)

        p.setPen(QPen(QColor("#DDE7F2"), 1))
        p.drawLine(240, 22, 240, 93)
        p.setPen(Qt.PenStyle.NoPen)
        wins = int(self._stats.get("wins") or 0)
        losses = int(self._stats.get("losses") or 0)
        _text(p, number(wins), 258, 27, 60, 28, 23, QColor("#28976E"), QFont.Weight.Bold)
        _text(p, number(losses), 324, 27, 62, 28, 23, QColor("#C9575F"), QFont.Weight.Bold)
        _text(p, tr("Wins"), 258, 53, 62, 15, 10, muted)
        _text(p, tr("Losses"), 324, 53, 62, 15, 10, muted)
        _text(p, tr("WR: {percent}", percent=percent(self.winrate * 100)), 258, 76, 130, 17,
              11, dark, QFont.Weight.DemiBold)
        p.setBrush(QColor("#DFE8F2"))
        p.drawRoundedRect(QRectF(258, 97, 112, 4), 2, 2)
        p.setBrush(BLUE)
        p.drawRoundedRect(QRectF(258, 97, 112 * self.winrate, 4), 2, 2)
        p.end()


class FocusOverlay(_ModernOverlay):
    """Small dark blindfold legible in a corner of the screen."""

    SIZE = (286, 84)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(12, 23, 40, 230))
        p.drawRoundedRect(QRectF(2, 2, 282, 80), 17, 17)
        p.setPen(QPen(QColor(142, 174, 212, 70), 1))
        p.drawRoundedRect(QRectF(2.5, 2.5, 281, 79), 17, 17)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(BLUE)
        p.drawRoundedRect(QRectF(10, 19, 4, 46), 2, 2)
        _rank_icon(p, self._stats, 23, 25, 28)
        light = QColor("#F4F8FF")
        muted = QColor("#A6B8D0")
        _text(p, self.rank_text, 59, 10, 180, 20, 11, muted, QFont.Weight.DemiBold)
        _text(p, self.mmr_text, 58, 29, 127, 38, 27, light, QFont.Weight.Bold)
        if self._mmr_mode == "both":
            delta, color = _delta(self._stats)
            _text(p, delta, 159, 42, 56, 24, 13, color or muted, QFont.Weight.Bold)
        _text(p, "MMR" if self._mmr_mode != "delta" else tr("DELTA"),
              60, 65, 58, 14, 9, muted)
        wins = int(self._stats.get("wins") or 0)
        losses = int(self._stats.get("losses") or 0)
        _text(p, tr("{count}W", count=number(wins)), 214, 23, 60, 21, 13, GREEN, QFont.Weight.Bold,
              Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        _text(p, tr("{count}L", count=number(losses)), 214, 46, 60, 21, 13, RED, QFont.Weight.Bold,
              Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        p.end()


class OrbitOverlay(_ModernOverlay):
    """Circular dial: the ring represents the session win rate."""

    SIZE = (192, 192)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(12, 23, 40, 238))
        p.drawEllipse(QRectF(2, 2, 188, 188))
        ring = QRectF(17, 17, 158, 158)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#354A63"), 10, cap=Qt.PenCapStyle.RoundCap))
        p.drawArc(ring, 90 * 16, -360 * 16)
        p.setPen(QPen(BLUE, 10, cap=Qt.PenCapStyle.RoundCap))
        p.drawArc(ring, 90 * 16, -round(360 * 16 * self.winrate))
        _rank_icon(p, self._stats, 80, 32, 32)
        center = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
        _text(p, "MMR" if self._mmr_mode != "delta" else tr("DELTA"), 36, 69, 120, 17,
              10, QColor("#A6B8D0"), QFont.Weight.DemiBold, center)
        _text(p, self.mmr_text, 28, 87, 136, 37, 30,
              QColor("#F4F8FF"), QFont.Weight.Bold, center)
        if self._mmr_mode == "both":
            delta, color = _delta(self._stats)
            _text(p, delta, 55, 122, 82, 18, 13,
                  color or QColor("#A6B8D0"), QFont.Weight.Bold, center)
        _text(p, tr("WR: {percent}", percent=percent(self.winrate * 100)), 46, 145, 100, 19,
              11, QColor("#A6B8D0"), QFont.Weight.DemiBold, center)
        p.end()


OVERLAY_PRESETS = {
    "harmony": {"class": HarmonyOverlay, "size": HarmonyOverlay.SIZE},
    "focus": {"class": FocusOverlay, "size": FocusOverlay.SIZE},
    "orbit": {"class": OrbitOverlay, "size": OrbitOverlay.SIZE},
}
