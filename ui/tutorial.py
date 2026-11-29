"""ui/tutorial.py — Tutorial page: starting and recalling functions.

Static content: no dependency on services, the page
remains visible even if Rocket League is not launched.
"""
from i18n import bind_text, message
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame

from style import (
    C_BG2, C_BG3, C_TEXT, C_MUTE, C_ORG, C_BLUE, C_GREEN, C_RED, C_GOLD,
    C_CYAN, card, lbl, hsep, R_CTRL,
)

# (number, title, detail) — the order is that of a first installation.
_STEPS = [
    ("1", message("Launch BakkyTrack"),
     message("Rocket League can export its statistics without a plugin. BakkyTrack "
             "enables this at startup by writing TAGame\\Config\\DefaultStatsAPI.ini.")),
    ("2", message("Launch Rocket League"),
     message("Restart the game if it was running during setup. It reads the "
             "configuration at startup. The dot in the upper right turns green "
             "when StatsAPI connects.")),
    ("3", message("Enter Free Play"),
     message("Once you are in the game, BakkyTrack detects your account and fetches "
             "your MMR. Enter your username in Settings if automatic detection fails.")),
    ("4", message("Play"),
     message("Wins, losses, streak and MMR update automatically after each match. "
             "Use the + and − buttons to correct a result.")),
]

_FEATURES = [
    ("🖥", message("Desktop overlays"), C_BLUE,
     message("Show your stats over the game. Choose a format in Overlays & Auto, "
             "then drag the window where you want it.")),
    ("🎮", message("Controller overlay"), C_GREEN,
     message("Show live controller inputs on stream. Choose PS5, PS4, Xbox or a "
             "minimal layout and adjust its color.")),
    ("⌨", message("Player overlay (F7)"), C_ORG,
     message("View the MMR and rank of everyone in the match. Hold the configured "
             "key to show the in-game overlay.")),
    ("⚡", message("Automation"), C_GOLD,
     message("Queue again, enter Free Play, or send “gg” automatically after "
             "a match. Each action has an adjustable delay.")),
    ("🎥", message("Streamer mode"), C_RED,
     message("Hide sensitive information and mute Rocket League outside matches. "
             "OBS can still capture the overlays.")),
    ("🔗", message("OBS & Discord"), C_CYAN,
     message("Switch OBS scenes between the lobby and a match, and send each "
             "match result through a Discord webhook.")),
]

_FAQ = [
    (message("The dot is red or says Disconnected"),
     message("Launch Rocket League, or restart it if it is already running. "
             "The game reads DefaultStatsAPI.ini at startup. Check the port under "
             "Statistics → StatsAPI Connection (49123 by default).")),
    (message("My MMR is missing"),
     message("Try Free Play, where account detection is most reliable. If it "
             "fails, enter your username in Settings. For Steam, enter your "
             "64-bit Steam ID.")),
    (message("An opponent shows [?]"),
     message("The profile is private or missing on tracker.gg. BakkyTrack then "
             "tries its own server, which provides current MMR only.")),
    (message("Where are the logs?"),
     message("Find them in %LOCALAPPDATA%\\BakkyTrack\\logs and attach them when "
             "reporting a problem.")),
]


def _step_row(num, title, detail):
    row = QFrame()
    row.setStyleSheet("background:transparent;")
    h = QHBoxLayout(row)
    h.setContentsMargins(0, 6, 0, 6)
    h.setSpacing(14)

    badge = QLabel(num)
    badge.setFixedSize(30, 30)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setStyleSheet(f"background:{C_ORG};color:#000000;font-size:13px;"
                        f"font-weight:900;border-radius:15px;")
    h.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

    box = QVBoxLayout()
    box.setSpacing(3)
    t = bind_text(QLabel(), title)
    t.setStyleSheet(f"color:{C_TEXT};font-size:12px;font-weight:700;"
                    f"background:transparent;")
    d = bind_text(QLabel(), detail)
    d.setWordWrap(True)
    d.setStyleSheet(f"color:{C_MUTE};font-size:10px;background:transparent;")
    box.addWidget(t)
    box.addWidget(d)
    h.addLayout(box, 1)
    return row


def _feature_row(icon, title, color, detail):
    row = QFrame()
    row.setStyleSheet("background:transparent;")
    h = QHBoxLayout(row)
    h.setContentsMargins(0, 6, 0, 6)
    h.setSpacing(14)

    badge = QLabel(icon)
    badge.setFixedSize(34, 34)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setStyleSheet(f"background:{color};color:#000000;font-size:15px;"
                        f"border-radius:{R_CTRL};")
    h.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

    box = QVBoxLayout()
    box.setSpacing(3)
    t = bind_text(QLabel(), title)
    t.setStyleSheet(f"color:{C_TEXT};font-size:12px;font-weight:700;"
                    f"background:transparent;")
    d = bind_text(QLabel(), detail)
    d.setWordWrap(True)
    d.setStyleSheet(f"color:{C_MUTE};font-size:10px;background:transparent;")
    box.addWidget(t)
    box.addWidget(d)
    h.addLayout(box, 1)
    return row


class TutorialTab(QWidget):
    """Help page: start, features, frequently asked questions."""

    def __init__(self, app_ref=None):
        super().__init__()
        self.app = app_ref
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 24)
        root.setSpacing(14)

        intro = card()
        il = QVBoxLayout(intro)
        il.setContentsMargins(16, 14, 16, 14)
        il.setSpacing(4)
        title = bind_text(QLabel(), message('Welcome to BakkyTrack'))
        title.setStyleSheet(f"color:{C_TEXT};font-size:16px;font-weight:800;"
                            f"background:transparent;")
        sub = bind_text(QLabel(), message('Track MMR, sessions and opponents in Rocket League.'))
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color:{C_MUTE};font-size:11px;background:transparent;")
        il.addWidget(title)
        il.addWidget(sub)
        root.addWidget(intro)

        # ── Start-up ────────────────────────────────────────────────
        root.addWidget(lbl(message('GETTING STARTED'), C_BLUE, 9, True))
        steps = card()
        sl = QVBoxLayout(steps)
        sl.setContentsMargins(16, 10, 16, 12)
        sl.setSpacing(0)
        for i, (num, t, d) in enumerate(_STEPS):
            if i:
                sl.addWidget(hsep())
            sl.addWidget(_step_row(num, t, d))
        root.addWidget(steps)

        # ── Features ──────────────────────────────────────────────
        root.addWidget(lbl(message('FEATURES'), C_BLUE, 9, True))
        feats = card()
        fl = QVBoxLayout(feats)
        fl.setContentsMargins(16, 10, 16, 12)
        fl.setSpacing(0)
        for i, (icon, t, color, d) in enumerate(_FEATURES):
            if i:
                fl.addWidget(hsep())
            fl.addWidget(_feature_row(icon, t, color, d))
        root.addWidget(feats)

        # ── Frequently Asked Questions ─────────────────────────────────────────
        root.addWidget(lbl(message('FREQUENTLY ASKED QUESTIONS'), C_BLUE, 9, True))
        faq = card()
        ql = QVBoxLayout(faq)
        ql.setContentsMargins(16, 10, 16, 12)
        ql.setSpacing(0)
        for i, (q, a) in enumerate(_FAQ):
            if i:
                ql.addWidget(hsep())
            box = QVBoxLayout()
            box.setContentsMargins(0, 6, 0, 6)
            box.setSpacing(3)
            qq = bind_text(QLabel(), q)
            qq.setWordWrap(True)
            qq.setStyleSheet(f"color:{C_TEXT};font-size:11px;font-weight:700;"
                             f"background:transparent;")
            aa = bind_text(QLabel(), a)
            aa.setWordWrap(True)
            aa.setStyleSheet(f"color:{C_MUTE};font-size:10px;background:transparent;")
            box.addWidget(qq)
            box.addWidget(aa)
            ql.addLayout(box)
        root.addWidget(faq)

        root.addStretch()
