"""ui/tabs.py — 3 modern tabs: Stats, Overlay & Auto, Settings."""
from i18n import add_combo_item, bind_text, date_time, message, number, percent, playlist_name, rank_name, refresh_on_language_change, tr
import csv, time, json, os, sys, urllib.parse
from datetime import datetime
from PyQt6.QtCore    import Qt, QTimer, QSize, QUrl, pyqtSignal as _pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QLineEdit, QComboBox, QTextEdit, QPlainTextEdit, QScrollArea, QCheckBox,
    QSlider, QStyle, QSizePolicy, QProgressBar, QDialog, QFileDialog,
    QStackedWidget, QTabWidget, QMessageBox,
)
from PyQt6.QtGui import QDesktopServices, QColor, QCursor, QFont, QIcon, QPalette

from style import (C_BG3_HOVER, C_ORG_HOVER, 
    C_BG, C_BG2, C_BG3, C_BLUE, C_ORG, C_TEXT, C_MUTE, C_GREEN, C_GOLD, C_RED,
    C_CYAN, C_PURPLE, C_GLASS, C_GLASS_HOVER,
    GRADIENT_BLUE, GRADIENT_ORG, GRADIENT_GREEN, GRADIENT_RED, GRADIENT_GOLD, GRADIENT_CYAN,
    card, lbl, btn, hsep, stat_block, stat_tile, gradient_btn, glass_card,
)
from utils import (
    _key_display, get_rank_pixmap, extract_auth_code,
)
from config import platform_from_id, id_from_primary_id, PLAYLIST_NAMES, PLAYLIST_KEY_TO_ID
from services.developer_watch import parse_developer_accounts
from ui.dialogs import (
    KeyCaptureWidget, OverlayBindDialog, _overlay_hotkey_display,
)


# ═══════════════════════════════════════════════════════════════════════════
#  STATS TAB
# ═══════════════════════════════════════════════════════════════════════════
class StatsTab(QWidget):
    """Tableau de bord : connexion, stats session, MMR, joueurs en match."""

    _PLAYLIST_KEY_TO_ID = PLAYLIST_KEY_TO_ID
    _TRACKER_COOLDOWN_S = 3
    _tracker_last_open: dict = {}
    _URL_SLUG = {"epic": "epic", "steam": "steam", "ps4": "psn", "xbox": "xbl", "switch": "switch"}

    def __init__(self, app_ref):
        super().__init__()
        self.app = app_ref
        self._players = []
        self._mmr_error_active = False
        self._build()
        self._connect_signals()
        self.refresh_history()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 24)
        root.setSpacing(14)

        intro = bind_text(QLabel(), message('Everything you need for your session, in one place.'))
        intro.setStyleSheet(f"color:{C_MUTE};font-size:11px;background:transparent;")
        root.addWidget(intro)

        # ── Connection bar ────────────────────────────────────────────
        # The status of the connection and the detected player are now
        # permanently displayed in the upper band. These three labels
        # remain created (existing slots feed them) but are no longer
        # shown here, so as not to duplicate the information.
        self._dot = QLabel("●")
        self._dot.setStyleSheet(f"color:{C_MUTE};font-size:14px;background:transparent;")
        self._status_lbl = lbl(message('Disconnected'), C_MUTE, 9)
        self._player_lbl = lbl("—", C_TEXT, 10, bold=True)
        for _w in (self._dot, self._status_lbl, self._player_lbl):
            _w.hide()

        conn = card(border=True)
        cl = QHBoxLayout(conn)
        cl.setContentsMargins(14, 10, 14, 10)
        cl.addWidget(lbl(message('STATSAPI CONNECTION'), C_MUTE, 8, bold=True))
        cl.addStretch()
        port_lbl = lbl(message('Port:'), C_MUTE, 9)
        self._port_edit = QLineEdit(str(self.app.config["statsapi_port"]))
        self._port_edit.setFixedWidth(55)
        reconn_btn = btn("↻", bg=C_BG3, size=9)
        reconn_btn.setFixedSize(28, 28)
        bind_text(reconn_btn, message('Reconnect to StatsAPI'), 'setToolTip')
        reconn_btn.clicked.connect(self.app.reconnect_statsapi)
        cl.addWidget(port_lbl); cl.addWidget(self._port_edit)
        cl.addSpacing(4); cl.addWidget(reconn_btn)
        root.addWidget(conn)

        # ── Carte MMR / Rang ──────────────────────────────────────────────
        mmr_card = card(border=True)
        ml = QHBoxLayout(mmr_card)
        ml.setContentsMargins(20, 18, 20, 18)
        ml.setSpacing(20)

        # Icon block + row
        rank_v = QVBoxLayout()
        rank_v.setSpacing(2)
        rank_v.addWidget(lbl(message('RANK'), C_MUTE, 8), alignment=Qt.AlignmentFlag.AlignCenter)
        self._rank_icon_lbl = QLabel()
        self._rank_icon_lbl.setFixedSize(36, 36)
        self._rank_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._rank_icon_lbl.setStyleSheet("background:transparent;")
        rank_v.addWidget(self._rank_icon_lbl, alignment=Qt.AlignmentFlag.AlignCenter)
        self._rank_lbl = lbl("—", C_MUTE, 9)
        rank_v.addWidget(self._rank_lbl, alignment=Qt.AlignmentFlag.AlignCenter)
        ml.addLayout(rank_v)

        # MMR block
        mmr_v = QVBoxLayout()
        mmr_v.setSpacing(0)
        mmr_v.addWidget(lbl("MMR", C_MUTE, 8), alignment=Qt.AlignmentFlag.AlignCenter)
        self._mmr_lbl = QLabel("—")
        self._mmr_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._mmr_lbl.setStyleSheet(f"color:{C_BLUE};font-size:34px;font-weight:800;background:transparent;")
        mmr_v.addWidget(self._mmr_lbl)
        self._delta_lbl = lbl("", C_GREEN, 11)
        mmr_v.addWidget(self._delta_lbl, alignment=Qt.AlignmentFlag.AlignCenter)
        ml.addLayout(mmr_v)

        # Playlist block
        pl_v = QVBoxLayout()
        pl_v.setSpacing(4)
        pl_v.addWidget(lbl(message('PLAYLIST'), C_MUTE, 8), alignment=Qt.AlignmentFlag.AlignCenter)
        self._playlist_combo = QComboBox()
        self._playlist_combo.setMinimumWidth(150)
        for key in PLAYLIST_NAMES:
            add_combo_item(self._playlist_combo, playlist_name(key), key)
        self._playlist_combo.setCurrentIndex(
            self._playlist_combo.findData(self.app.selected_playlist))
        self._playlist_combo.currentIndexChanged.connect(
            lambda _: self.app.select_playlist(self._playlist_combo.currentData()))
        pl_v.addWidget(self._playlist_combo)
        ref_btn = QPushButton()
        ref_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        ref_btn.setFixedSize(26, 26)
        ref_btn.setIcon(ref_btn.style().standardIcon(QStyle.StandardPixmap.SP_BrowserReload))
        ref_btn.setIconSize(QSize(14, 14))
        ref_btn.setStyleSheet(f"QPushButton{{background:{C_BG3};border:none;border-radius:4px;}}QPushButton:hover{{background:{C_BG3_HOVER};}}")
        ref_btn.clicked.connect(lambda: self.app.fetch_mmr_async(force=True))
        pl_v.addWidget(ref_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        ml.addLayout(pl_v)
        root.addWidget(mmr_card)

        # ── Tuiles de session ─────────────────────────────────────────────
        # Color flat with icon, then labeled + value:
        # tiles display their QLabel value, which
        # _refresh()/_tick_clock() update as before.
        wl = QHBoxLayout()
        wl.setSpacing(8)
        for icon, caption, value, color, attr in [
            ("✓", message('WINS'), "0", C_GREEN, "wins"),
            ("%", message('WIN RATE'),  "—", C_BLUE,  "wr"),
            ("✕", message('LOSSES'),  "0", C_RED,   "losses"),
        ]:
            tile = stat_tile(icon, caption, value, color, value_size=22)
            wl.addWidget(tile, 1)
            setattr(self, f"_{attr}_lbl", tile.value_label)
        root.addLayout(wl)

        info_row = QHBoxLayout()
        info_row.setSpacing(8)
        for icon, caption, color, attr in [
            ("Σ", message('TOTAL'), C_ORG,  "total"),
            ("★", message('STREAK'), C_GOLD, "streak"),
            # "I" and not "I": Windows makes the second one in emoji
            # color, which ignores the colour of the text on the flat.
            ("◷", message('DURATION'), C_CYAN, "clock"),
        ]:
            tile = stat_tile(icon, caption, "—", color, value_size=16,
                             tile_size=44, icon_size=16)
            info_row.addWidget(tile, 1)
            setattr(self, f"_{attr}_lbl", tile.value_label)
        root.addLayout(info_row)

        # ── Win rate progress bar ───────────────────────────────────
        self._wr_progress = QProgressBar()
        self._wr_progress.setRange(0, 100)
        self._wr_progress.setValue(0)
        self._wr_progress.setTextVisible(False)
        self._wr_progress.setFixedHeight(6)
        self._wr_progress.setStyleSheet(
            f"QProgressBar{{border:none;background:{C_BG3};border-radius:3px;}}"
            f"QProgressBar::chunk{{background:{GRADIENT_BLUE};border-radius:3px;}}"
        )
        root.addWidget(self._wr_progress)

        # ── +/− buttons for manual adjustment (all on one line) ──────
        adj_row = QHBoxLayout()
        adj_row.setSpacing(4)
        adj_row.addStretch()
        bp = btn(message('+ Win'), bg=C_BG3, fg=C_GREEN, size=9)
        bp.setFixedWidth(106)
        bp.setFixedHeight(36)
        bp.clicked.connect(lambda: self.app.add("win"))
        rmw = btn(message('− Win'), bg=C_BG3, fg=C_RED, size=9)
        rmw.setFixedWidth(106)
        rmw.setFixedHeight(36)
        rmw.clicked.connect(lambda: self.app.remove("win"))
        rml = btn(message('− Loss'), bg=C_BG3, fg=C_GREEN, size=9)
        rml.setFixedWidth(106)
        rml.setFixedHeight(36)
        rml.clicked.connect(lambda: self.app.remove("loss"))
        bm = btn(message('+ Loss'), bg=C_BG3, fg=C_RED, size=9)
        bm.setFixedWidth(106)
        bm.setFixedHeight(36)
        bm.clicked.connect(lambda: self.app.add("loss"))
        adj_row.addWidget(bp)
        adj_row.addSpacing(4)
        adj_row.addWidget(rmw)
        adj_row.addSpacing(4)
        adj_row.addWidget(rml)
        adj_row.addSpacing(4)
        adj_row.addWidget(bm)
        adj_row.addStretch()
        root.addLayout(adj_row)

        # ── Messages StatsAPI ─────────────────────────────────────────────
        dbg = card()
        dl = QVBoxLayout(dbg)
        dl.setContentsMargins(12, 8, 12, 8)
        dl.addWidget(lbl(message('STATSAPI MESSAGES'), C_MUTE, 8))
        self._log = QPlainTextEdit()
        # Mandatory limit: Without it the widget grows indefinitely during the
        # session (StatsAPI continuously broadcasts), and each appendPlainText
        # relays an increasingly large document on the GUI thread.
        self._log.setMaximumBlockCount(500)
        self._log.setReadOnly(True)
        self._log.setFixedHeight(60)
        self._log.setMaximumBlockCount(200)
        self._log.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self._log.setStyleSheet(
            f"QPlainTextEdit{{background:{C_BG3};color:{C_MUTE};border:none;"
            f"font-family:'Consolas','Courier New',monospace;font-size:8px;padding:4px;border-radius:4px;}}")
        dl.addWidget(self._log)
        root.addWidget(dbg)

        # ── Joueurs en match ──────────────────────────────────────────────
        players_header = QHBoxLayout()
        players_header.addWidget(lbl(message('PLAYERS IN MATCH'), C_MUTE, 9))
        players_header.addStretch()
        open_all_btn = btn(message('Open all →'), bg=C_BG3, size=8)
        open_all_btn.clicked.connect(self._open_all)
        players_header.addWidget(open_all_btn)
        root.addLayout(players_header)

        self._list_widget = QWidget()
        self._list_layout = QVBoxLayout(self._list_widget)
        self._list_layout.setContentsMargins(0, 0, 0, 0)
        self._list_layout.setSpacing(4)
        scroll = QScrollArea()
        self._players_scroll = scroll
        scroll.setWidget(self._list_widget)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background:transparent;border:none;")
        scroll.setFixedHeight(56)
        root.addWidget(scroll)
        self._show_empty_players()

        # The games are already recorded in SQLite: making them visible
        # avoids having to search the base by hand after a session.
        history_header = QHBoxLayout()
        history_header.addWidget(lbl(message('RECENT MATCHES'), C_MUTE, 9, True))
        history_header.addStretch()
        self._export_history_btn = btn(message('Export CSV'), bg=C_BG3, size=8)
        bind_text(self._export_history_btn, message('Export all recorded matches'), 'setToolTip')
        self._export_history_btn.clicked.connect(self._export_history)
        history_header.addWidget(self._export_history_btn)
        root.insertLayout(root.indexOf(dbg), history_header)

        history_card = card(border=True)
        history_layout = QVBoxLayout(history_card)
        history_layout.setContentsMargins(12, 6, 12, 6)
        history_layout.setSpacing(0)
        self._history_empty = lbl(message('No matches recorded yet'), C_MUTE, 9)
        history_layout.addWidget(self._history_empty)
        self._history_rows = []
        for _ in range(5):
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(2, 6, 2, 6)
            row_layout.setSpacing(8)
            date_label = lbl("", C_MUTE, 8)
            result_label = lbl("", C_TEXT, 9, True)
            score_label = lbl("", C_TEXT, 9)
            delta_label = lbl("", C_MUTE, 9, True)
            date_label.setMinimumWidth(84)
            delta_label.setMinimumWidth(54)
            row_layout.addWidget(date_label)
            row_layout.addWidget(result_label, 1)
            row_layout.addWidget(score_label)
            row_layout.addWidget(delta_label, 0, Qt.AlignmentFlag.AlignRight)
            history_layout.addWidget(row)
            self._history_rows.append((row, date_label, result_label, score_label, delta_label))
            row.hide()
        root.insertWidget(root.indexOf(dbg), history_card)

        reset_btn = btn(message('Reset session'), bg=C_BG, fg=C_MUTE, size=9)
        reset_btn.clicked.connect(self.app.reset_session)
        root.addWidget(reset_btn, alignment=Qt.AlignmentFlag.AlignHCenter)

    def _show_empty_players(self):
        self._players_scroll.setFixedHeight(56)
        self._clear_players()
        empty = lbl(message('No match in progress'), C_MUTE, 10)
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._list_layout.addWidget(empty)
        self._list_layout.addStretch()

    def _clear_players(self):
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _connect_signals(self):
        s = self.app.signals
        s.status_changed.connect(self._on_status)
        s.player_detected.connect(lambda name, _: self._player_lbl.setText(name if name else "—"))
        s.match_result.connect(self._refresh)
        s.log_event.connect(self._on_log)
        s.mmr_updated.connect(self._on_mmr)
        s.mmr_error.connect(self._on_mmr_error)
        s.players_updated.connect(self._on_players)
        s.history_updated.connect(self._apply_history)
        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._tick_clock)
        self._clock_timer.start(1000)

    def _on_status(self, state, msg):
        colors = {"connected": C_GREEN, "error": C_ORG}
        c = colors.get(state, C_MUTE)
        self._dot.setStyleSheet(f"color:{c};font-size:14px;background:transparent;")
        bind_text(self._status_lbl, msg)
        self._status_lbl.setStyleSheet(f"color:{c};font-size:9px;background:transparent;")

    def _refresh(self, _=None):
        a = self.app
        self._wins_lbl.setText(number(a.wins))
        self._losses_lbl.setText(number(a.losses))
        total = a.wins + a.losses
        self._total_lbl.setText(number(total))
        if total == 0:
            self._wr_lbl.setText("—")
            self._wr_progress.setValue(0)
            self._streak_lbl.setText("—")
        else:
            wr = round(a.wins / total * 100)
            self._wr_lbl.setText(percent(wr))
            self._wr_progress.setValue(wr)
            if a.streak > 1:
                icon = "🔥" if a.streak_type == "win" else "💀"
                self._streak_lbl.setText(f"{icon} {number(a.streak)}")
            else:
                self._streak_lbl.setText("—")

    def retranslate_dynamic(self):
        self._refresh()
        if not self._mmr_error_active:
            self._on_mmr()
        if hasattr(self, "_history_for_display"):
            self._apply_history(*self._history_for_display)
        self._on_players(self._players)

    def _on_mmr(self):
        d = self.app.all_mmr.get(self.app.selected_playlist, {})
        mmr = d.get("mmr")
        if self._mmr_error_active:
            self._mmr_error_active = False
            self._mmr_lbl.setStyleSheet(
                f"color:{C_BLUE};font-size:34px;font-weight:800;background:transparent;")
            bind_text(self._rank_lbl, "", "setToolTip")
            self._rank_lbl.setStyleSheet(
                f"color:{C_MUTE};font-size:9px;font-weight:500;background:transparent;")
        self._mmr_lbl.setText(number(mmr) if mmr is not None else "—")
        bind_text(self._rank_lbl, rank_name(d.get("rank")))
        tier_id = d.get("tier_id", 0)
        pm = get_rank_pixmap(tier_id, 34)
        if pm:
            self._rank_icon_lbl.setPixmap(pm)
        else:
            self._rank_icon_lbl.clear()
        chg = d.get("mmr_change", 0)
        if chg != 0 and mmr is not None:
            sign = "+" if chg > 0 else ""
            clr = C_GREEN if chg > 0 else C_RED
            icon = "▲" if chg > 0 else "▼"
            self._delta_lbl.setText(f"{icon} {sign}{number(chg)}")
            self._delta_lbl.setStyleSheet(f"color:{clr};font-size:11px;font-weight:700;background:transparent;")
        else:
            self._delta_lbl.setText("")
        index = self._playlist_combo.findData(self.app.selected_playlist)
        if index >= 0 and index != self._playlist_combo.currentIndex():
            self._playlist_combo.blockSignals(True)
            self._playlist_combo.setCurrentIndex(index)
            self._playlist_combo.blockSignals(False)

    def _on_mmr_error(self, msg):
        self._mmr_error_active = True
        self._mmr_lbl.setText("⚠")
        self._mmr_lbl.setStyleSheet(f"color:{C_ORG};font-size:28px;font-weight:700;background:transparent;")
        self._delta_lbl.setText("")
        bind_text(self._rank_lbl, message("MMR unavailable"))
        bind_text(self._rank_lbl, self.app.mmr.last_error or msg, "setToolTip")
        self._rank_lbl.setStyleSheet(f"color:{C_ORG};font-size:9px;background:transparent;")

    def _on_log(self, msg):
        self._log.appendPlainText(f"[{time.strftime('%H:%M:%S')}] {msg}")
        sb = self._log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _tick_clock(self):
        elapsed = int(time.time() - self.app.session_start)
        m, s = divmod(elapsed, 60)
        h, m = divmod(m, 60)
        if h > 0:
            self._clock_lbl.setText(f"{h}h{m:02d}")
        else:
            self._clock_lbl.setText(f"{m}:{s:02d}")

    def refresh_history(self):
        self.app.request_history_refresh()

    def _apply_history(self, matches, error):
        self._history_for_display = (matches, error)
        if error:
            bind_text(self._history_empty, message("History unavailable: {error}", error=error))
            self._history_empty.show()
            self._export_history_btn.setEnabled(False)
            return
        bind_text(self._history_empty, message("No matches recorded yet"))
        self._history_empty.setVisible(not matches)
        self._export_history_btn.setEnabled(bool(matches))
        for widgets, match in zip(self._history_rows, matches):
            row, date_label, result_label, score_label, delta_label = widgets
            date_label.setText(date_time(match["timestamp"]))
            won = match["result"] == "win"
            playlist = playlist_name(match["playlist"])
            result = tr("Win") if won else tr("Loss")
            result_label.setText(f"{result} · {playlist}")
            result_label.setStyleSheet(
                f"color:{C_GREEN if won else C_RED};font-size:9px;font-weight:700;background:transparent;")
            my_score = match['my_score'] if match['my_score'] is not None else '—'
            opp_score = match['opp_score'] if match['opp_score'] is not None else '—'
            score_label.setText(f"{my_score} – {opp_score}")
            delta = match["mmr_change"] or 0
            delta_label.setText(f"{delta:+d} MMR" if delta else "—")
            delta_label.setStyleSheet(
                f"color:{C_GREEN if delta > 0 else C_RED if delta < 0 else C_MUTE};"
                "font-size:9px;font-weight:700;background:transparent;")
            row.show()
        for row, *_ in self._history_rows[len(matches):]:
            row.hide()

    def _export_history(self):
        path, _ = QFileDialog.getSaveFileName(
            self, tr('Export match history'), "bakkytrack_matchs.csv", tr('CSV files (*.csv)'))
        if not path:
            return
        try:
            matches = self.app.db.get_history(limit=None)
            with open(path, "w", encoding="utf-8-sig", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(("date", "playlist", "resultat", "score_pour", "score_contre",
                                 "mmr_debut", "mmr_fin", "variation_mmr"))
                for match in matches:
                    writer.writerow((
                        datetime.fromtimestamp(match["timestamp"]).isoformat(timespec="seconds"),
                        match["playlist"], match["result"], match["my_score"],
                        match["opp_score"], match["mmr_start"], match["mmr_end"],
                        match["mmr_change"],
                    ))
        except Exception as exc:
            QMessageBox.warning(self, tr('Export failed'), str(exc))

    def get_port(self):
        return self._port_edit.text().strip()

    # ── Joueurs en match ─────────────────────────────────────────────────
    def _on_players(self, players):
        self._players = players
        if not players:
            self._show_empty_players()
            return
        self._players_scroll.setFixedHeight(140)
        self._clear_players()
        # A single snapshot of the in-game cache for all the rebuild (the
        # property copys the dict under lock: useless to do it per player).
        stats_cache = getattr(self.app, "_ingame_stats_cache", {})
        blues = [p for p in players if p.get("TeamNum") == 0]
        oranges = [p for p in players if p.get("TeamNum") == 1]
        for team_name, team_color, team_players in [
            (message("🔵  BLUE"), C_BLUE, blues), (message("🟠  ORANGE"), C_ORG, oranges),
        ]:
            if team_players:
                self._list_layout.addWidget(lbl(team_name, team_color, 8, True))
                for p in team_players:
                    self._list_layout.addWidget(self._make_player_row(p, team_color, stats_cache))
        self._list_layout.addStretch()

    def _make_player_row(self, player, color, stats_cache=None):
        row = card(bg=C_BG2)
        row.setFixedHeight(48)
        rl = QHBoxLayout(row)
        rl.setContentsMargins(10, 4, 10, 4)
        primary_id = player.get("PrimaryId", "")
        platform = platform_from_id(primary_id)
        raw_id = id_from_primary_id(primary_id) or player.get("Name", "")
        user_id = raw_id if platform == "steam" else player.get("Name", raw_id)

        plat_lbl = QLabel(platform.upper())
        plat_lbl.setStyleSheet(f"color:{C_MUTE};background:{C_BG3};border-radius:3px;padding:1px 4px;font-size:7px;font-weight:700;border:none;")
        name_lbl = lbl(player.get("Name", "?"), color, 11, True)

        cache = stats_cache if stats_cache is not None else getattr(self.app, "_ingame_stats_cache", {})
        entry = cache.get(primary_id, {})
        status = entry.get("status", "")
        pl_key = getattr(self.app, "selected_playlist", "3v3")
        pid_int = self._PLAYLIST_KEY_TO_ID.get(pl_key)
        pl_data = entry.get("playlists", {}).get(pid_int, {})

        if status == "ok" and pl_data:
            mmr_text = f"{rank_name(pl_data.get('tier_name'))}  {number(pl_data.get('mmr', 0))}"
            mmr_color = C_GOLD
        elif status == "loading":
            mmr_text = "⏳"
            mmr_color = C_MUTE
        elif status == "error":
            mmr_text = "—"
            mmr_color = C_MUTE
        else:
            mmr_text = ""
            mmr_color = C_MUTE
        mmr_lbl = lbl(mmr_text, mmr_color, 8, bold=(status == "ok"))
        stats_lbl = lbl(f"⚽{player.get('Goals',0)} 🅰{player.get('Assists',0)} 🛡{player.get('Saves',0)}", C_MUTE, 8)

        open_btn = btn("→", bg=C_BG3, size=8)
        open_btn.setFixedSize(24, 24)
        open_btn.clicked.connect(lambda _, uid=user_id, pl=platform: self._open_profile(uid, pl))

        rl.addWidget(plat_lbl)
        rl.addSpacing(6)
        rl.addWidget(name_lbl, 1)
        rl.addWidget(stats_lbl)
        rl.addSpacing(6)
        rl.addWidget(mmr_lbl)
        rl.addSpacing(4)
        rl.addWidget(open_btn)
        return row

    def _open_profile(self, user_id, platform):
        now = time.time()
        last = self._tracker_last_open.get(user_id, 0)
        if now - last < self._TRACKER_COOLDOWN_S:
            return
        self._tracker_last_open[user_id] = now
        slug = self._URL_SLUG.get(platform, platform)
        url = f"https://rocketleague.tracker.network/rocket-league/profile/{slug}/{urllib.parse.quote(user_id)}/overview"
        QDesktopServices.openUrl(QUrl(url))

    def _open_all(self):
        for p in self._players:
            primary_id = p.get("PrimaryId", "")
            pl = platform_from_id(primary_id)
            raw_id = id_from_primary_id(primary_id) or p.get("Name", "")
            user_id = raw_id if pl == "steam" else p.get("Name", raw_id)
            self._open_profile(user_id, pl)


# ═══════════════════════════════════════════════════════════════════════════
#  OBLET 2: OVERLAY & AUTO (OverlayTab + AutomationTab merged)
# ═══════════════════════════════════════════════════════════════════════════
_OVERLAY_NAMES = {
    "aurora": message("Aurora"),
    "badge_hud": message("Badge HUD"),
    "badge_hud2": message("Badge HUD 2"),
    "banner": message("Banner"),
    "banner_classic": message("Classic banner"),
    "compact": message("Compact"),
    "focus": message("Focus"),
    "gauge": message("Gauge"),
    "glassmorph": message("Frosted glass"),
    "harmony": message("Harmony"),
    "hud": message("Tactical HUD"),
    "neon": message("Neon"),
    "orbit": message("Orbit"),
    "pill": message("Pill"),
    "prestige": message("Prestige"),
    "pulse": message("Pulse"),
    "scoreboard": message("Scoreboard"),
    "sidebar": message("Sidebar"),
    "vivid": message("Vivid"),
}


class OverlayAutoTab(QWidget):
    """Overlay in play + automations (skip, tail, freeplay, GG, overlay players)."""

    def __init__(self, app_ref):
        super().__init__()
        self.app = app_ref
        self._active = False
        self._ctrl_active = False
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 24)
        root.setSpacing(14)

        # ── Main overlay ───────────────────────────────────
        root.addWidget(lbl(message('OVERLAY'), C_BLUE, 9, True))
        ov_card = card()
        ovl = QVBoxLayout(ov_card)
        ovl.setContentsMargins(14, 12, 14, 12)
        ovl.setSpacing(8)

        # Toggle
        self._toggle_btn = btn(message('▶  ENABLE OVERLAY'), bg=C_BG3, fg=C_TEXT, size=11)
        self._toggle_btn.setFixedHeight(38)
        self._toggle_btn.clicked.connect(self._toggle)
        ovl.addWidget(self._toggle_btn)

        # Mode
        from overlay_widgets import _load_overlay_plugins
        mode_row = QHBoxLayout()
        mode_row.addWidget(lbl(message('Format:'), C_TEXT, 10))
        self._mode_combo = QComboBox()
        self._available_modes = _load_overlay_plugins(instantiate=False)
        self._MODE_MAP = {}
        self._MODE_REVERSE = {}
        for idx, (mode_name, mode_info) in enumerate(sorted(self._available_modes.items())):
            width, height = mode_info.get("size", (0, 0))
            name = _OVERLAY_NAMES.get(mode_name, mode_name)
            add_combo_item(self._mode_combo,
                           message("{name} ({width}×{height})", name=name, width=width, height=height))
            self._MODE_MAP[idx] = mode_name
            self._MODE_REVERSE[mode_name] = idx
        self._mode_combo.setFixedWidth(200)
        self._mode_combo.currentIndexChanged.connect(
            lambda i: self._set_mode(self._MODE_MAP.get(i, "compact")))
        mode_row.addStretch()
        mode_row.addWidget(self._mode_combo)
        ovl.addLayout(mode_row)

        # MMR display
        mmr_row = QHBoxLayout()
        mmr_row.addWidget(lbl(message('MMR display:'), C_TEXT, 10))
        self._mmr_btns = {}
        for mode, label in [("both", "MMR+Delta"), ("mmr", "MMR"), ("delta", "Delta")]:
            b = btn(label, bg=C_BG3, fg=C_MUTE, size=9)
            b.setFixedHeight(28)
            b.clicked.connect(lambda _, m=mode: self._set_mmr_mode(m))
            mmr_row.addWidget(b)
            self._mmr_btns[mode] = b
        mmr_row.addStretch()
        ovl.addLayout(mmr_row)

        # Display player rank (ingame overlay)
        rank_mode_row = QHBoxLayout()
        rank_mode_row.addWidget(lbl(message('Player ranks:'), C_TEXT, 10))
        saved_rank_mode = self.app.config.get("tab_rank_mode", "2v2")
        self._rank_mode_combo = QComboBox()
        add_combo_item(self._rank_mode_combo, message('Best competitive rank'), "best")
        for mode_key in PLAYLIST_NAMES:
            add_combo_item(self._rank_mode_combo, playlist_name(mode_key), mode_key)
        self._rank_mode_combo.setCurrentIndex(
            max(0, self._rank_mode_combo.findData(saved_rank_mode)))
        self._rank_mode_combo.currentIndexChanged.connect(
            lambda _: self._set_rank_mode(self._rank_mode_combo.currentData()))
        rank_mode_row.addWidget(self._rank_mode_combo)
        rank_mode_row.addStretch()
        ovl.addLayout(rank_mode_row)
        root.addWidget(ov_card)

        # ── Controller overlay ──────────────────────────────────────
        ctrl_card = card()
        ctl = QVBoxLayout(ctrl_card)
        ctl.setContentsMargins(14, 10, 14, 10)
        ctl.setSpacing(6)
        ctl.addWidget(lbl(message('CONTROLLER OVERLAY'), C_MUTE, 9))
        self._ctrl_toggle_btn = btn(message('🎮  ENABLE CONTROLLER OVERLAY'), bg=C_BG3, fg=C_TEXT, size=10)
        self._ctrl_toggle_btn.setFixedHeight(34)
        self._ctrl_toggle_btn.clicked.connect(self._toggle_controller)
        ctl.addWidget(self._ctrl_toggle_btn)

        type_row = QHBoxLayout()
        type_row.addWidget(lbl(message('Controller:'), C_TEXT, 10))
        self._ctrl_type_btns = {}
        for type_key, type_label in [("auto", message('Auto (detected)')), ("ps5", "PS5"), ("ps4", "PS4"), ("xbox", "Xbox"), ("minimalist", message('Minimal'))]:
            b = btn(type_label, bg=C_BG3, fg=C_MUTE, size=9)
            b.setFixedHeight(28)
            b.clicked.connect(lambda _, t=type_key: self._set_ctrl_type(t))
            type_row.addWidget(b)
            self._ctrl_type_btns[type_key] = b
        type_row.addStretch()
        ctl.addLayout(type_row)

        # ── Colour of the controller (swatches + slider) ─────────────────────
        color_sep = QFrame()
        color_sep.setFrameShape(QFrame.Shape.HLine)
        color_sep.setStyleSheet(f"color:{C_GLASS};background:{C_GLASS};")
        color_sep.setFixedHeight(1)
        ctl.addWidget(color_sep)

        ctl.addWidget(lbl(message('Color:'), C_TEXT, 9))

        # Swatches rapides
        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(6)
        swatch_row.addWidget(lbl(message('Hue:'), C_MUTE, 8))
        self._ctrl_color_swatches = {}
        # (label, hue, hex)
        _SWATCHES = [
            (message("Default"), -1, "#4e5068"),
            (message("Blue"),    210, "#1a8cff"),
            (message("Purple"),  270, "#a855f7"),
            (message("Pink"),    320, "#f472b6"),
            (message("Red"),   0,   "#ff3d57"),
            (message("Orange"),  25,  "#ff7c32"),
            (message("Green"),    140, "#22c55e"),
            (message("Cyan"),    180, "#22d3ee"),
            (message("White"),   999, "#e2e8f0"),
            (message("Black"),    998, "#1a1a1a"),
        ]
        for sw_label, sw_hue, sw_hex in _SWATCHES:
            sw_btn = QPushButton()
            sw_btn.setFixedSize(22, 22)
            bind_text(sw_btn, sw_label, "setToolTip")
            sw_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            sw_btn.setStyleSheet(
                f"QPushButton{{background:{sw_hex};border:2px solid transparent;border-radius:11px;}}"
                f"QPushButton:hover{{border:2px solid white;}}"
            )
            sw_btn.clicked.connect(lambda _, h=sw_hue: self._set_ctrl_color(h))
            swatch_row.addWidget(sw_btn)
            self._ctrl_color_swatches[sw_hue] = sw_btn
        swatch_row.addStretch()
        ctl.addLayout(swatch_row)

        # Fine hue slider
        hue_row = QHBoxLayout()
        hue_row.setSpacing(8)
        hue_row.addWidget(lbl("🎨", C_MUTE, 10))
        self._ctrl_hue_slider = QSlider(Qt.Orientation.Horizontal)
        self._ctrl_hue_slider.setRange(-1, 360)
        saved_hue = int(self.app.config.get("controller_overlay_hue", -1))
        self._ctrl_hue_slider.setValue(saved_hue)
        self._ctrl_hue_slider.setFixedHeight(18)
        self._ctrl_hue_slider.setStyleSheet(
            "QSlider::groove:horizontal{height:6px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "stop:0 #ff0000,stop:0.17 #ffff00,stop:0.33 #00ff00,stop:0.5 #00ffff,"
            "stop:0.67 #0000ff,stop:0.83 #ff00ff,stop:1 #ff0000);border-radius:3px;}"
            "QSlider::handle:horizontal{width:14px;height:14px;background:white;"
            "border:2px solid #888;border-radius:7px;margin:-4px 0;}"
        )
        hue_row.addWidget(self._ctrl_hue_slider, 1)
        self._ctrl_hue_val = bind_text(QLabel(), f"{saved_hue}°" if saved_hue >= 0 else message("Default"))
        self._ctrl_hue_val.setMinimumWidth(42)
        self._ctrl_hue_val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._ctrl_hue_val.setStyleSheet(f"color:{C_TEXT};font-size:9px;font-weight:700;background:transparent;")
        hue_row.addWidget(self._ctrl_hue_val)
        ctl.addLayout(hue_row)
        self._ctrl_hue_slider.valueChanged.connect(lambda v: self._set_ctrl_color(v))

        # Brightness
        bright_row = QHBoxLayout()
        bright_row.setSpacing(8)
        bright_row.addWidget(lbl("☀️", C_MUTE, 9))
        self._ctrl_bright_slider = QSlider(Qt.Orientation.Horizontal)
        self._ctrl_bright_slider.setRange(50, 200)
        saved_bright = int(self.app.config.get("controller_overlay_brightness", 100))
        self._ctrl_bright_slider.setValue(saved_bright)
        self._ctrl_bright_slider.setFixedHeight(18)
        self._ctrl_bright_slider.setStyleSheet(
            f"QSlider::groove:horizontal{{height:6px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            f"stop:0 #333,stop:1 #fff);border-radius:3px;}}"
            f"QSlider::handle:horizontal{{width:14px;height:14px;background:white;"
            f"border:2px solid #888;border-radius:7px;margin:-4px 0;}}"
        )
        bright_row.addWidget(self._ctrl_bright_slider, 1)
        self._ctrl_bright_val = QLabel(f"{saved_bright}%")
        self._ctrl_bright_val.setFixedWidth(42)
        self._ctrl_bright_val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._ctrl_bright_val.setStyleSheet(f"color:{C_TEXT};font-size:9px;font-weight:700;background:transparent;")
        bright_row.addWidget(self._ctrl_bright_val)
        ctl.addLayout(bright_row)
        self._ctrl_bright_slider.valueChanged.connect(lambda v: self._set_ctrl_brightness(v))

        ctl.addWidget(lbl(message('Drag the controller to move it. Scroll to resize it.'), C_MUTE, 8))
        root.addWidget(ctrl_card)

        # ── Ball speed overlay ────────────────────────────────
        root.addWidget(lbl(message('BALL SPEED OVERLAY'), C_BLUE, 9, True))

        ball_card = card()
        ball = QVBoxLayout(ball_card)
        ball.setContentsMargins(16, 14, 16, 14)
        ball.setSpacing(10)

        # ── Header: description + live indicator ──────────────────────
        header_row = QHBoxLayout()
        header_row.setSpacing(8)

        desc_col = QVBoxLayout()
        desc_col.setSpacing(2)
        desc_col.addWidget(lbl(message('Show the ball speed'), C_TEXT, 10))
        desc_col.addWidget(lbl(message('in km/h on your screen during play.'), C_MUTE, 9))
        header_row.addLayout(desc_col, 1)

        # Live speed tablet
        live_box = QFrame()
        live_box.setStyleSheet(f"background:{C_BG3};border-radius:8px;border:none;")
        live_box.setFixedSize(80, 44)
        live_v = QVBoxLayout(live_box)
        live_v.setContentsMargins(6, 4, 6, 4)
        live_v.setSpacing(0)
        live_v.addWidget(lbl(message('LIVE'), C_MUTE, 7, bold=True), alignment=Qt.AlignmentFlag.AlignCenter)
        self._ball_speed_val = QLabel("—")
        self._ball_speed_val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._ball_speed_val.setStyleSheet(f"color:{C_GOLD};font-size:18px;font-weight:900;background:transparent;")
        live_v.addWidget(self._ball_speed_val)
        header_row.addWidget(live_box)
        ball.addLayout(header_row)

        # ── Speed bar ─────────────────────────────────────────────
        self._ball_speed_bar = QProgressBar()
        self._ball_speed_bar.setRange(0, 216)
        self._ball_speed_bar.setValue(0)
        self._ball_speed_bar.setTextVisible(False)
        self._ball_speed_bar.setFixedHeight(5)
        self._ball_speed_bar.setStyleSheet(
            f"QProgressBar{{background:{C_BG3};border-radius:3px;border:none;}}"
            f"QProgressBar::chunk{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            f"stop:0 {C_GREEN},stop:0.6 {C_GOLD},stop:1 {C_ORG});border-radius:3px;}}")
        ball.addWidget(self._ball_speed_bar)

        ball.addWidget(hsep())

        # ── Button ON/OFF ─────────────────────────────────────────────────
        # Status Variable
        self._ball_overlay_active = bool(self.app.config.get("ball_overlay_active", False))
        self._ball_overlay_win = None

        self._ball_ovl_btn = btn(
            message("⚽  DISABLE BALL SPEED OVERLAY") if self._ball_overlay_active
            else message("⚽  ENABLE BALL SPEED OVERLAY"),
            bg=C_ORG if self._ball_overlay_active else C_BG3,
            fg=C_TEXT, size=10)
        self._ball_ovl_btn.setFixedHeight(36)
        self._ball_ovl_btn.clicked.connect(self._toggle_ball_overlay)
        ball.addWidget(self._ball_ovl_btn)

        # ── Text size ───────────────────────────────────────────────
        font_size = int(self.app.config.get("ball_overlay_font_size", 28))

        font_row = QHBoxLayout()
        font_row.setSpacing(8)
        font_icon = lbl("Aa", C_MUTE, 9)
        font_icon.setFixedWidth(20)
        font_row.addWidget(font_icon)

        self._ball_font_slider = QSlider(Qt.Orientation.Horizontal)
        self._ball_font_slider.setRange(14, 64)
        self._ball_font_slider.setValue(font_size)
        self._ball_font_slider.setFixedHeight(20)
        font_row.addWidget(self._ball_font_slider, 1)

        self._ball_font_val = QLabel(f"{font_size}px")
        self._ball_font_val.setFixedWidth(36)
        self._ball_font_val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._ball_font_val.setStyleSheet(f"color:{C_TEXT};font-size:10px;font-weight:700;background:transparent;")
        font_row.addWidget(self._ball_font_val)
        ball.addLayout(font_row)

        font_hint = lbl(message('Overlay text size'), C_MUTE, 8)
        ball.addWidget(font_hint)

        # ── Number of decimal places ──────────────────────────────────────────
        dec_row = QHBoxLayout()
        dec_row.setSpacing(6)
        dec_row.addWidget(lbl(message('Decimal places:'), C_TEXT, 10))
        self._ball_dec_btns = {}
        current_dec = int(self.app.config.get("ball_speed_decimals", 2))
        for d in [0, 1, 2, 3]:
            b = btn(str(d), bg=C_BG3, fg=C_MUTE, size=9)
            b.setFixedSize(36, 28)
            b.clicked.connect(lambda _, val=d: self._set_ball_decimals(val))
            dec_row.addWidget(b)
            self._ball_dec_btns[d] = b
        dec_row.addStretch()
        ball.addLayout(dec_row)
        self._highlight_ball_decimals(current_dec)

        def _on_font_size(v):
            self._ball_font_val.setText(f"{v}px")
            self.app.config["ball_overlay_font_size"] = v
            if self._ball_overlay_win is not None:
                self._ball_overlay_win.set_font_size(v)
        self._ball_font_slider.valueChanged.connect(_on_font_size)

        # ── Conseil ───────────────────────────────────────────────────────
        tip_row = QHBoxLayout()
        tip_row.setSpacing(6)
        tip_row.addWidget(lbl("💡", C_GOLD, 10))
        tip_row.addWidget(lbl(message('Drag the overlay to reposition it on your screen.'), C_MUTE, 8))
        tip_row.addStretch()
        ball.addLayout(tip_row)

        root.addWidget(ball_card)

        # ── Reset positions of all overlays ──────────────────────────
        reset_ovl_btn = btn(message('🔄  Reset the position of all overlays'), bg=C_BG3, fg=C_MUTE, size=9)
        reset_ovl_btn.setFixedHeight(28)
        reset_ovl_btn.clicked.connect(self._reset_overlays_positions)
        root.addWidget(reset_ovl_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        # Restore the overlay so active in the config (without retoggle)
        if self._ball_overlay_active:
            QTimer.singleShot(200, lambda: self._restore_ball_overlay())

        # Connect the ball speed signal for display in the tab
        self.app.signals.ball_speed_updated.connect(self._on_ball_speed)

        # ── Automation ─────────────────────────────────────
        root.addWidget(hsep())
        root.addWidget(lbl(message('AUTOMATION'), C_BLUE, 9, True))

        auto_card = card()
        autol = QVBoxLayout(auto_card)
        autol.setContentsMargins(14, 12, 14, 12)
        autol.setSpacing(8)

        def _parse_delay(v, default):
            try:
                return float(v.replace(",", "."))
            except:
                return default

        def _delay_row(label, cfg_key, default):
            row = QHBoxLayout()
            row.addWidget(lbl(label, C_TEXT, 10))
            field = QLineEdit(str(self.app.config.get(cfg_key, default)))
            field.setFixedWidth(60)
            field.setAlignment(Qt.AlignmentFlag.AlignCenter)
            field.textChanged.connect(lambda v, k=cfg_key, d=default: self.app.config.__setitem__(k, _parse_delay(v, d)))
            row.addStretch()
            row.addWidget(field)
            row.addWidget(lbl(message('sec'), C_MUTE, 9))
            return row

        def _key_row(label, cfg_key, default):
            row = QHBoxLayout()
            row.addWidget(lbl(label, C_TEXT, 10))
            row.addStretch()
            w = KeyCaptureWidget(self.app.config.get(cfg_key, default))
            w.key_changed.connect(lambda v, k=cfg_key: self.app.config.__setitem__(k, v))
            row.addWidget(w)
            return row

        cfg = self.app.config



        # Self-playing
        self._queue_cb = bind_text(QCheckBox(), message('Queue automatically'))
        self._queue_cb.setChecked(bool(cfg.get("auto_queue", False)))
        self._queue_cb.toggled.connect(lambda v: cfg.__setitem__("auto_queue", v))
        autol.addWidget(self._queue_cb)
        autol.addLayout(_key_row(message('Queue key:'), "queue_key", "key:return"))
        autol.addLayout(_delay_row(message('Queue delay:'), "queue_delay", 5))

        # Auto freeplay
        self._freeplay_cb = bind_text(QCheckBox(), message('Start Free Play automatically'))
        self._freeplay_cb.setChecked(bool(cfg.get("auto_freeplay", False)))
        self._freeplay_cb.toggled.connect(lambda v: cfg.__setitem__("auto_freeplay", v))
        autol.addWidget(self._freeplay_cb)
        autol.addLayout(_key_row(message('Free Play key:'), "freeplay_key", "key:f"))
        autol.addLayout(_delay_row(message('Free Play delay:'), "freeplay_delay", 55))

        # Auto GG
        self._agg_cb = bind_text(QCheckBox(), message('Send GG automatically'))
        self._agg_cb.setChecked(bool(cfg.get("auto_gg", False)))
        self._agg_cb.toggled.connect(lambda v: cfg.__setitem__("auto_gg", v))
        autol.addWidget(self._agg_cb)
        autol.addLayout(_key_row(message('Chat key:'), "auto_gg_key", "key:t"))
        autol.addLayout(_delay_row(message('GG delay:'), "auto_gg_delay", 4))
        gg_row = QHBoxLayout()
        gg_row.addWidget(lbl(message('Text:'), C_TEXT, 10))
        gg_row.addStretch()
        gg_field = QLineEdit(str(cfg.get("auto_gg_text", "gg")))
        gg_field.setFixedWidth(60)
        gg_field.setAlignment(Qt.AlignmentFlag.AlignCenter)
        gg_field.textChanged.connect(lambda v: cfg.__setitem__("auto_gg_text", v))
        gg_row.addWidget(gg_field)
        autol.addLayout(gg_row)

        # Overlay joueurs hotkey
        autol.addWidget(hsep())
        po_label = lbl(message('PLAYER OVERLAY (SHORTCUT)'), C_MUTE, 9)
        autol.addWidget(po_label)
        autol.addLayout(_key_row(message('Key:'), "players_overlay_key", "key:f7"))

        # Key hold-to-show
        autol.addWidget(hsep())
        autol.addWidget(lbl(message('OVERLAY KEY (HOLD)'), C_MUTE, 9))
        hk_row = QHBoxLayout()
        self._hk_display = QLabel(_overlay_hotkey_display(self.app.config))
        refresh_on_language_change(self._hk_display, "overlay_key", lambda:
                                   self._hk_display.setText(_overlay_hotkey_display(self.app.config)))
        self._hk_display.setFixedWidth(160)
        self._hk_display.setStyleSheet(f"background:{C_BG3};color:{C_TEXT};border-radius:4px;padding:4px 8px;font-size:10px;border:none;")
        hk_bind_btn = bind_text(QPushButton(), message('Configure'))
        hk_bind_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        hk_bind_btn.setStyleSheet(
            f"QPushButton{{background:{C_BG3};color:{C_TEXT};border:none;border-radius:4px;padding:4px 8px;font-size:9px;font-weight:700;}}"
            f"QPushButton:hover{{background:{C_BLUE};color:{C_TEXT};}}")
        hk_bind_btn.clicked.connect(self._reconfigure_hotkey)
        hk_row.addWidget(self._hk_display)
        hk_row.addWidget(hk_bind_btn)
        hk_row.addStretch()
        autol.addLayout(hk_row)

        root.addWidget(auto_card)

        # Restore Saved Status
        self._ctrl_active = cfg.get("controller_overlay_enabled", False)
        self._update_ctrl_btn_style()
        self._set_ctrl_type(cfg.get("controller_overlay_type", "auto"), save=False)
        saved_mode = cfg.get("overlay_mode", "compact")
        if saved_mode not in self._available_modes:
            saved_mode = next(iter(self._available_modes), "compact")
        self._mode_combo.setCurrentIndex(self._MODE_REVERSE.get(saved_mode, 0))
        self._set_mode(saved_mode)
        self._set_mmr_mode(cfg.get("mmr_display_mode", "both"))
        if cfg.get("overlay_active", False):
            self._toggle(save=False)
        # Restore the saved shade (highlight swatch)
        _saved_hue = int(cfg.get("controller_overlay_hue", -1))
        for sw_hue, sw_btn in self._ctrl_color_swatches.items():
            is_active = sw_hue == _saved_hue
            cur = sw_btn.styleSheet()
            if is_active:
                sw_btn.setStyleSheet(cur.replace("border:2px solid transparent;", "border:2px solid white;"))
            else:
                sw_btn.setStyleSheet(cur.replace("border:2px solid white;", "border:2px solid transparent;"))

    def _toggle(self, *args, save=True):
        self._active = not self._active
        if save:
            self.app.config["overlay_active"] = self._active
            self.app.config.save()
        if self._active:
            self.app.overlay_win.show()
            bind_text(self._toggle_btn, message('■  DISABLE OVERLAY'))
            self._toggle_btn.setStyleSheet(
                f"QPushButton{{background:{C_ORG};color:#000000;border:none;border-radius:6px;padding:5px 12px;font-size:11px;font-weight:700;}}"
                f"QPushButton:hover{{background:{C_ORG_HOVER};}}")
        else:
            self.app.overlay_win.hide()
            bind_text(self._toggle_btn, message('▶  ENABLE OVERLAY'))
            self._toggle_btn.setStyleSheet(
                f"QPushButton{{background:{C_BG3};color:{C_TEXT};border:none;border-radius:6px;padding:5px 12px;font-size:11px;font-weight:700;}}"
                f"QPushButton:hover{{background:{C_BG3_HOVER};}}")

    def _set_mode(self, mode):
        self.app.overlay_win.set_mode(mode)
        self.app.config["overlay_mode"] = mode
        idx = self._MODE_REVERSE.get(mode, 0)
        if self._mode_combo.currentIndex() != idx:
            self._mode_combo.setCurrentIndex(idx)

    def _set_mmr_mode(self, mode):
        self.app.overlay_win.set_mmr_mode(mode)
        self.app.config["mmr_display_mode"] = mode
        for m, b in self._mmr_btns.items():
            active = m == mode
            b.setStyleSheet(
                f"QPushButton{{background:{C_BLUE if active else C_BG3};color:{C_TEXT if active else C_MUTE};"
                f"border:none;border-radius:6px;padding:4px 10px;font-size:9px;font-weight:700;}}"
                f"{'' if active else 'QPushButton:hover{color:' + C_TEXT + ';}'}")

    def _set_rank_mode(self, mode):
        """Change the playlist displayed in the overlay to play."""
        self.app.config["tab_rank_mode"] = mode
        self.app.config.save()
        self.app.ingame_mmr_overlay._rank_mode = mode

    def _toggle_controller(self):
        self._ctrl_active = not self._ctrl_active
        self.app.config["controller_overlay_enabled"] = self._ctrl_active
        self.app.config.save()
        if self._ctrl_active:
            self.app.controller_overlay.show()
        else:
            self.app.controller_overlay.hide()
        self._update_ctrl_btn_style()

    def _update_ctrl_btn_style(self):
        if self._ctrl_active:
            bind_text(self._ctrl_toggle_btn, message('🎮  DISABLE CONTROLLER OVERLAY'))
            self._ctrl_toggle_btn.setStyleSheet(
                f"QPushButton{{background:{C_ORG};color:#000000;border:none;border-radius:6px;padding:4px 10px;font-size:10px;font-weight:700;}}"
                f"QPushButton:hover{{background:{C_ORG_HOVER};}}")
        else:
            bind_text(self._ctrl_toggle_btn, message('🎮  ENABLE CONTROLLER OVERLAY'))
            self._ctrl_toggle_btn.setStyleSheet(
                f"QPushButton{{background:{C_BG3};color:{C_TEXT};border:none;border-radius:6px;padding:4px 10px;font-size:10px;font-weight:700;}}"
                f"QPushButton:hover{{background:{C_BG3_HOVER};}}")

    def _set_ctrl_mode(self, mode, save=True):
        self.app.controller_overlay.set_mode(mode)
        if save:
            self.app.config["controller_overlay_mode"] = mode
            self.app.config.save()

    def _set_ctrl_type(self, ctype, save=True):
        if save:
            self.app.config["controller_overlay_type"] = ctype
            self.app.config.save()
        if hasattr(self.app, "controller_overlay") and self.app.controller_overlay is not None:
            self.app.controller_overlay.update_size_and_styles()
        for t, b in self._ctrl_type_btns.items():
            active = t == ctype
            b.setStyleSheet(
                f"QPushButton{{background:{C_BLUE if active else C_BG3};color:{C_TEXT if active else C_MUTE};"
                f"border:none;border-radius:6px;padding:4px 10px;font-size:9px;font-weight:700;}}"
                f"{'' if active else 'QPushButton:hover{color:' + C_TEXT + ';}'}"
            )

    def _set_ctrl_color(self, hue: int):
        """Apply a hue-rotate to the overlay controller. hue=-1 = original color."""
        self.app.config["controller_overlay_hue"] = hue
        self.app.config.save()
        # Updating label
        bind_text(self._ctrl_hue_val, f"{hue}°" if hue >= 0 else message("Default"))
        if hasattr(self, '_ctrl_hue_slider') and self._ctrl_hue_slider.value() != hue:
            self._ctrl_hue_slider.blockSignals(True)
            self._ctrl_hue_slider.setValue(max(-1, min(360, hue)))
            self._ctrl_hue_slider.blockSignals(False)
        # Highlight swatch actif
        for sw_hue, sw_btn in self._ctrl_color_swatches.items():
            is_active = sw_hue == hue
            cur = sw_btn.styleSheet()
            # Replace the border
            if is_active:
                new_ss = cur.replace("border:2px solid transparent;", "border:2px solid white;")
            else:
                new_ss = cur.replace("border:2px solid white;", "border:2px solid transparent;")
            sw_btn.setStyleSheet(new_ss)
        # Appliquer en live sur l'overlay web
        if hasattr(self.app, "controller_overlay") and self.app.controller_overlay is not None:
            self.app.controller_overlay.apply_color(hue, self.app.config.get("controller_overlay_brightness", 100))

    def _set_ctrl_brightness(self, value: int):
        """Apply brightness to the overlay controller."""
        self.app.config["controller_overlay_brightness"] = value
        self.app.config.save()
        self._ctrl_bright_val.setText(f"{value}%")
        hue = self.app.config.get("controller_overlay_hue", -1)
        if hasattr(self.app, "controller_overlay") and self.app.controller_overlay is not None:
            self.app.controller_overlay.apply_color(hue, value)

    def _apply_ball_obs_flags(self):
        """Apply OBS capture mode + overlay pinning speed (created on the fly)."""
        if self._ball_overlay_win is None:
            return
        obs_mode = self.app.config.get("obs_capture_mode", False)
        on_top   = self.app.config.get("overlay_always_on_top", True)
        if obs_mode or not on_top:
            from utils import apply_obs_capture_flags
            apply_obs_capture_flags(self._ball_overlay_win,
                                    "BakkyTrack Overlay - Vitesse balle",
                                    obs_mode, on_top=on_top)

    def _restore_ball_overlay(self):
        """Restores overlay speed on boot without toggle (use saved state)."""
        if self._ball_overlay_win is None:
            from ui.ball_speed_overlay import BallSpeedOverlay
            self._ball_overlay_win = BallSpeedOverlay(self.app.signals, self.app.config)
            pos = self.app.config.get("pos_ball_overlay")
            if pos and len(pos) == 2:
                from PyQt6.QtWidgets import QApplication
                screen = QApplication.primaryScreen().geometry()
                sw, sh = screen.width(), screen.height()
                x = int(pos[0]) if float(pos[0]) > 1.0 else int(pos[0] * sw)
                y = int(pos[1]) if float(pos[1]) > 1.0 else int(pos[1] * sh)
                self._ball_overlay_win.move(int(x), int(y))
            self._apply_ball_obs_flags()
        self._ball_overlay_win.show()
        bind_text(self._ball_ovl_btn, message('⚽  DISABLE BALL SPEED OVERLAY'))
        self._ball_ovl_btn.setStyleSheet(
            f"QPushButton{{background:{C_ORG};color:#000000;border:none;border-radius:6px;padding:4px 10px;font-size:10px;font-weight:700;}}"
            f"QPushButton:hover{{background:{C_ORG_HOVER};}}")

    def _toggle_ball_overlay(self, *args, save=True):
        self._ball_overlay_active = not self._ball_overlay_active
        if save:
            self.app.config["ball_overlay_active"] = self._ball_overlay_active
            self.app.config.save()
        if self._ball_overlay_active:
            if self._ball_overlay_win is None:
                from ui.ball_speed_overlay import BallSpeedOverlay
                self._ball_overlay_win = BallSpeedOverlay(self.app.signals, self.app.config)
                pos = self.app.config.get("pos_ball_overlay")
                if pos and len(pos) == 2:
                    from PyQt6.QtWidgets import QApplication
                    screen = QApplication.primaryScreen().geometry()
                    sw, sh = screen.width(), screen.height()
                    x = int(pos[0]) if float(pos[0]) > 1.0 else int(pos[0] * sw)
                    y = int(pos[1]) if float(pos[1]) > 1.0 else int(pos[1] * sh)
                    self._ball_overlay_win.move(int(x), int(y))
                self._apply_ball_obs_flags()
            self._ball_overlay_win.show()
            bind_text(self._ball_ovl_btn, message('⚽  DISABLE BALL SPEED OVERLAY'))
            self._ball_ovl_btn.setStyleSheet(
                f"QPushButton{{background:{C_ORG};color:#000000;border:none;border-radius:6px;padding:4px 10px;font-size:10px;font-weight:700;}}"
                f"QPushButton:hover{{background:{C_ORG_HOVER};}}")
        else:
            if self._ball_overlay_win:
                self._ball_overlay_win.hide()
            bind_text(self._ball_ovl_btn, message('⚽  ENABLE BALL SPEED OVERLAY'))
            self._ball_ovl_btn.setStyleSheet(
                f"QPushButton{{background:{C_BG3};color:{C_TEXT};border:none;border-radius:6px;padding:4px 10px;font-size:10px;font-weight:700;}}"
                f"QPushButton:hover{{background:{C_BG3_HOVER};}}")

    def _on_ball_speed(self, kmh: float):
        # Limit updates to the speed label and bar to roughly 15 per second.
        now = time.time()
        if hasattr(self, '_ball_speed_last_ui') and now - self._ball_speed_last_ui < 0.065:
            return
        self._ball_speed_last_ui = now
        self._last_ball_speed = kmh
        self._refresh_ball_speed_text()
        self._ball_speed_bar.setValue(min(216, int(kmh)))

    def _refresh_ball_speed_text(self):
        if hasattr(self, "_last_ball_speed"):
            decimals = int(self.app.config.get("ball_speed_decimals", 2))
            self._ball_speed_val.setText(number(self._last_ball_speed, decimals))

    def _set_ball_decimals(self, val: int):
        """Change the number of decimal places displayed on the overlay speed."""
        self.app.config["ball_speed_decimals"] = val
        self.app.config.save()
        self._highlight_ball_decimals(val)
        self._refresh_ball_speed_text()
        # Updates the live overlay so active (via setter direct)
        if self._ball_overlay_win is not None:
            self._ball_overlay_win.set_decimals(val)

    def _reset_overlays_positions(self):
        """Put all the overlays back in the center of the screen."""
        from PyQt6.QtWidgets import QApplication
        screen = QApplication.primaryScreen().geometry()
        cx = screen.width() // 2
        cy = screen.height() // 2

        # Overlay speed ball
        self.app.config["pos_ball_overlay"] = (cx / screen.width(), cy / screen.height())
        if self._ball_overlay_win is not None:
            self._ball_overlay_win.move(cx - self._ball_overlay_win.width() // 2,
                                        cy - self._ball_overlay_win.height() // 2)

        # Main overlay
        if hasattr(self.app, 'overlay_win') and self.app.overlay_win is not None:
            self.app.overlay_win.move(cx - self.app.overlay_win.width() // 2,
                                      cy - self.app.overlay_win.height() // 2)

        # Overlay controller
        if hasattr(self.app, 'controller_overlay') and self.app.controller_overlay is not None:
            self.app.controller_overlay.move(cx - self.app.controller_overlay.width() // 2,
                                             cy - self.app.controller_overlay.height() // 2)

        # Overlay joueurs ingame
        if hasattr(self.app, 'ingame_mmr_overlay') and self.app.ingame_mmr_overlay is not None:
            self.app.ingame_mmr_overlay.move(cx - self.app.ingame_mmr_overlay.width() // 2,
                                             cy - self.app.ingame_mmr_overlay.height() // 2)

        self.app.config.save()
        self.app.signals.log_event.emit(tr('✓ Overlay positions reset to the center'))

    def _highlight_ball_decimals(self, val: int):
        """Highlight the selected decimal button."""
        for d, b in self._ball_dec_btns.items():
            active = d == val
            b.setStyleSheet(
                f"QPushButton{{background:{C_BLUE if active else C_BG3};color:{C_TEXT if active else C_MUTE};"
                f"border:none;border-radius:6px;padding:4px 8px;font-size:9px;font-weight:700;}}"
                f"{'' if active else 'QPushButton:hover{color:' + C_TEXT + ';}'}")

    def _reconfigure_hotkey(self):
        dlg = OverlayBindDialog(self.window())
        if dlg.exec() == QDialog.DialogCode.Accepted:
            if dlg.is_controller:
                self.app.config["overlay_hotkey_type"] = "controller"
                self.app.config["overlay_hotkey_controller_btn"] = dlg.controller_btn
                self.app.config["overlay_hotkey_key"] = ""
            else:
                self.app.config["overlay_hotkey_type"] = "key"
                self.app.config["overlay_hotkey_key"] = dlg.captured_key or ""
                self.app.config["overlay_hotkey_controller_btn"] = 0
            self.app.config.save()
            self._hk_display.setText(_overlay_hotkey_display(self.app.config))

    def refresh_preview(self, stats):
        if hasattr(self, "_preview") and hasattr(self._preview, "update_stats"):
            self._preview.update_stats(stats, self.app.config.get("mmr_display_mode", "both"))


# ═══════════════════════════════════════════════════════════════════════════
#  NUCLEAR 3: PARAMETERS (SoundTab + SettingsTab merged)
# ═══════════════════════════════════════════════════════════════════════════
_SOUND_EVENTS = [
    ("developer_detected", message("Known developer in the match")),
    ("goal_scored",   message("🎯  Goal scored")),
    ("goal_conceded", message("💀  Goal conceded")),
    ("crossbar",      message("🏐  Post / crossbar")),
    ("demo_me",       message("💥  You were demolished")),
    ("demo_opponent", message("🔥  Opponent demolished")),
    ("epic_save",     message("🧤  Epic save")),
    ("save",          message("🛡  Save")),
]


class SettingsTab(QWidget):
    """Settings: player, streamer mode, anti-smurf, overlay result, OBS, webhook, sounds, statsAPI."""

    def __init__(self, app_ref):
        super().__init__()
        self.app = app_ref
        self._streamer_active = self.app.config.get("streamer_mode", False)
        self._build()
        self._update_streamer_btn()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 24)
        root.setSpacing(14)

        # ── PLAYER ────────────────────────────────────────────────────────
        root.addWidget(lbl(message('PLAYER'), C_BLUE, 9, True))
        player_card = card()
        pl = QVBoxLayout(player_card)
        pl.setContentsMargins(14, 10, 14, 10)
        pl.setSpacing(8)

        row_plat = QHBoxLayout()
        row_plat.addWidget(lbl(message('Platform:'), C_TEXT, 10))
        self._platform = QComboBox()
        self._platform.addItems(["epic", "steam", "ps4", "xbox", "switch"])
        self._platform.setCurrentText(self.app.config["platform"])
        self._platform.setFixedWidth(110)
        row_plat.addStretch()
        row_plat.addWidget(self._platform)
        pl.addLayout(row_plat)
        self._platform.currentTextChanged.connect(self._on_platform_changed)

        row_user = QHBoxLayout()
        self._username_lbl = lbl(message('Username:'), C_TEXT, 10)
        row_user.addWidget(self._username_lbl)
        self._username = QLineEdit(self.app.config["username"])
        self._username.setFixedWidth(200)
        row_user.addStretch()
        row_user.addWidget(self._username)
        pl.addLayout(row_user)
        self._on_platform_changed(self._platform.currentText())

        # ── Automatically recognized account ────────────────────────────────
        pl.addWidget(hsep())
        acc_row = QHBoxLayout()
        acc_col = QVBoxLayout()
        acc_col.setSpacing(2)
        acc_col.addWidget(lbl(message('DETECTED ACCOUNT'), C_MUTE, 8, True))
        self._account_lbl = lbl("—", C_TEXT, 10, bold=True)
        acc_col.addWidget(self._account_lbl)
        acc_row.addLayout(acc_col)
        acc_row.addStretch()
        self._forget_btn = btn(message('Change account'), bg=C_BG3, size=9)
        bind_text(self._forget_btn, message('Forget the remembered account and its MMR.\nJoin a match to detect a new account.'), 'setToolTip')
        self._forget_btn.clicked.connect(self._forget_account)
        acc_row.addWidget(self._forget_btn)
        pl.addLayout(acc_row)
        self._refresh_account_label()
        if self.app.signals is not None:
            self.app.signals.player_detected.connect(
                lambda *_: self._refresh_account_label())

        root.addWidget(player_card)

        # ── APPLICATION ───────────────────────────────────────────────────
        root.addWidget(lbl(message('APPLICATION'), C_BLUE, 9, True))
        app_card = card()
        al = QVBoxLayout(app_card)
        al.setContentsMargins(14, 10, 14, 10)
        al.setSpacing(8)

        from services.startup import is_enabled as _startup_is_enabled
        self._startup_cb = bind_text(QCheckBox(), message('Launch BakkyTrack when Windows starts'))
        self._startup_cb.setChecked(_startup_is_enabled())
        self._startup_cb.toggled.connect(self._on_startup_toggled)
        al.addWidget(self._startup_cb)

        self._startup_hint = lbl("", C_MUTE, 8)
        al.addWidget(self._startup_hint)

        al.addWidget(hsep())
        al.addWidget(lbl(message('ROCKET LEAGUE FOLDER'), C_MUTE, 8, True))
        rl_row = QHBoxLayout()
        self._rl_path = QLineEdit(self.app.config.get("rl_install_path", ""))
        bind_text(self._rl_path, message('Automatic detection'), 'setPlaceholderText')
        self._rl_path.setReadOnly(True)
        browse_btn = btn(message('Browse…'), bg=C_BG3, size=9)
        browse_btn.clicked.connect(self._browse_rl_path)
        detect_btn = btn(message('Detect'), bg=C_BG3, size=9)
        detect_btn.clicked.connect(self._detect_rl_path)
        rl_row.addWidget(self._rl_path, 1)
        rl_row.addWidget(browse_btn)
        rl_row.addWidget(detect_btn)
        al.addLayout(rl_row)
        self._rl_path_hint = lbl(
            message('Leave blank to let BakkyTrack look for it (Steam, Epic or the running game).'),
            C_MUTE, 8)
        al.addWidget(self._rl_path_hint)
        root.addWidget(app_card)

        # ── MODE STREAMER ─────────────────────────────────────────────────
        streamer_card = card()
        stl = QVBoxLayout(streamer_card)
        stl.setContentsMargins(14, 10, 14, 10)
        stl.setSpacing(6)
        stl.addWidget(lbl(message('STREAMER MODE'), C_MUTE, 9))
        self._streamer_btn = btn(message('🎥  ENABLE STREAMER MODE'), bg=C_BG3, fg=C_TEXT, size=10)
        self._streamer_btn.setFixedHeight(34)
        self._streamer_btn.clicked.connect(self._toggle_streamer)
        stl.addWidget(self._streamer_btn)
        mute_row = QHBoxLayout()
        mute_row.addWidget(lbl(message('Mute audio outside matches'), C_TEXT, 10))
        self._streamer_mute_chk = QCheckBox()
        self._streamer_mute_chk.setChecked(self.app.config.get("streamer_mute_audio", True))
        self._streamer_mute_chk.stateChanged.connect(self._on_streamer_mute_changed)
        mute_row.addStretch()
        mute_row.addWidget(self._streamer_mute_chk)
        stl.addLayout(mute_row)
        self._streamer_hint = lbl("", C_GREEN, 9)
        stl.addWidget(self._streamer_hint)
        root.addWidget(streamer_card)

        # ── ANTI-SMURF ────────────────────────────────────────────────────
        smurf_card = card()
        sml = QVBoxLayout(smurf_card)
        sml.setContentsMargins(14, 10, 14, 10)
        sml.setSpacing(6)
        sml.addWidget(lbl(message('SMURF DETECTION'), C_MUTE, 9))
        smurf_row = QHBoxLayout()
        smurf_row.addWidget(lbl(message('Detect smurfs'), C_TEXT, 10))
        self._smurf_cb = QCheckBox()
        self._smurf_cb.setChecked(bool(self.app.config.get("smurf_detection_enabled", True)))
        self._smurf_cb.toggled.connect(lambda v: self.app.config.__setitem__("smurf_detection_enabled", v))
        smurf_row.addStretch()
        smurf_row.addWidget(self._smurf_cb)
        sml.addLayout(smurf_row)
        root.addWidget(smurf_card)

        # Audited accounts: Stats API identifies players in the game, but
        # does not publish their Developer title or global presence.
        dev_card = card()
        devl = QVBoxLayout(dev_card)
        devl.setContentsMargins(14, 10, 14, 10)
        devl.setSpacing(6)
        devl.addWidget(lbl(message('DEVELOPER DETECTION'), C_MUTE, 9, True))
        devl.addWidget(lbl(message('One verified ID per line: Epic|id|0 ; name or Steam|id|0 ; name'), C_TEXT, 9))
        self._developer_accounts_edit = QPlainTextEdit(
            self.app.config.get("developer_accounts", ""))
        bind_text(self._developer_accounts_edit, message('Epic|id|0 ; developer name'), 'setPlaceholderText')
        self._developer_accounts_edit.setFixedHeight(75)
        self._developer_accounts_edit.textChanged.connect(self._on_developer_accounts_changed)
        devl.addWidget(self._developer_accounts_edit)
        self._developer_status = lbl("", C_GOLD, 9)
        self._developer_status.setWordWrap(True)
        devl.addWidget(self._developer_status)
        self.update_developer_status({})
        root.addWidget(dev_card)

        # ── OVERLAY RESULT ──────────────────────────────────────────────
        result_card = card()
        rl = QVBoxLayout(result_card)
        rl.setContentsMargins(14, 10, 14, 10)
        rl.setSpacing(6)
        rl.addWidget(lbl(message('WIN / LOSS OVERLAY'), C_MUTE, 9))
        r_on = QHBoxLayout()
        r_on.addWidget(lbl(message('Enable'), C_TEXT, 10))
        self._result_overlay_enabled = QCheckBox()
        self._result_overlay_enabled.setChecked(self.app.config.get("result_overlay_enabled", True))
        r_on.addStretch()
        r_on.addWidget(self._result_overlay_enabled)
        rl.addLayout(r_on)
        r_th = QHBoxLayout()
        r_th.addWidget(lbl(message('Theme:'), C_TEXT, 10))
        self._result_theme = QComboBox()
        for key, label in (
            ("auto", message("Automatic")), ("rl_classic", message("Rocket League Classic")),
            ("victory", message("Victory")), ("defeat", message("Defeat")),
            ("neon", message("Neon")), ("dark_minimal", message("Dark Minimal")),
        ):
            add_combo_item(self._result_theme, label, key)
        self._result_theme.setCurrentIndex(
            max(0, self._result_theme.findData(self.app.config.get("result_overlay_theme", "auto"))))
        r_th.addStretch()
        r_th.addWidget(self._result_theme)
        rl.addLayout(r_th)
        root.addWidget(result_card)

        # ── INTEGRATIONS ──────────────────────────────────────────────────
        root.addWidget(lbl(message('INTEGRATIONS'), C_BLUE, 9, True))

        # Webhook Discord
        wh_card = card()
        whl = QVBoxLayout(wh_card)
        whl.setContentsMargins(14, 10, 14, 10)
        whl.setSpacing(6)
        whl.addWidget(lbl(message('DISCORD WEBHOOK'), C_MUTE, 9))
        self._wh_cb = bind_text(QCheckBox(), message('Send match results to Discord'))
        self._wh_cb.setChecked(bool(self.app.config.get("webhook_enabled", False)))
        self._wh_cb.toggled.connect(lambda v: self.app.config.__setitem__("webhook_enabled", v))
        whl.addWidget(self._wh_cb)
        wh_edit = QLineEdit(str(self.app.config.get("webhook_url", "")))
        wh_edit.textChanged.connect(lambda v: self.app.config.__setitem__("webhook_url", v))
        whl.addLayout(self._labeled_row(message('URL:'), wh_edit))
        root.addWidget(wh_card)

        # OBS
        obs_card = card()
        obsl = QVBoxLayout(obs_card)
        obsl.setContentsMargins(14, 10, 14, 10)
        obsl.setSpacing(6)
        obsl.addWidget(lbl(message('OBS WEBSOCKET'), C_MUTE, 9))
        self._obs_cb = bind_text(QCheckBox(), message('Switch OBS scenes automatically'))
        self._obs_cb.setChecked(bool(self.app.config.get("obs_ws_enabled", False)))
        self._obs_cb.toggled.connect(lambda v: self.app.config.__setitem__("obs_ws_enabled", v))
        obsl.addWidget(self._obs_cb)
        for label, key in [
            (message('Host:'), "obs_ws_host"), (message('Port:'), "obs_ws_port"),
            (message('Password:'), "obs_ws_password"),
            (message('In-game scene:'), "obs_scene_ingame"),
            (message('Lobby scene:'), "obs_scene_outgame"),
        ]:
            edit = QLineEdit(str(self.app.config.get(key, "")))
            edit.setStyleSheet(f"background:{C_BG3};color:{C_TEXT};border:1px solid {C_GLASS};border-radius:6px;padding:4px 8px;font-size:10px;")
            edit.textChanged.connect(lambda v, k=key: self.app.config.__setitem__(k, v))
            obsl.addLayout(self._labeled_row(label, edit))
        root.addWidget(obs_card)

        # Overlay pinning (pin foreground)
        pin_card = card()
        pnl = QVBoxLayout(pin_card)
        pnl.setContentsMargins(14, 10, 14, 10)
        pnl.setSpacing(6)
        pnl.addWidget(lbl(message('PIN OVERLAYS'), C_MUTE, 9))
        pin_row = QHBoxLayout()
        pin_row.addWidget(lbl(message('📌 Always on top (pin)'), C_TEXT, 10))
        self._pin_cb = QCheckBox()
        self._pin_cb.setChecked(bool(self.app.config.get("overlay_always_on_top", True)))
        self._pin_cb.toggled.connect(self.app.apply_overlay_pin)
        pin_row.addStretch()
        pin_row.addWidget(self._pin_cb)
        pnl.addLayout(pin_row)
        pnl.addWidget(lbl(message('When off, other windows can cover the overlays.'), C_MUTE, 8))
        root.addWidget(pin_card)

        # Overlay capture in OBS
        obscap_card = card()
        ocl = QVBoxLayout(obscap_card)
        ocl.setContentsMargins(14, 10, 14, 10)
        ocl.setSpacing(6)
        ocl.addWidget(lbl(message('CAPTURE OVERLAYS IN OBS'), C_MUTE, 9))
        self._obscap_cb = bind_text(QCheckBox(), message('Allow overlay capture (Window Capture)'))
        self._obscap_cb.setChecked(bool(self.app.config.get("obs_capture_mode", False)))
        self._obscap_cb.toggled.connect(self.app.apply_obs_capture_mode)
        ocl.addWidget(self._obscap_cb)
        ocl.addWidget(lbl(message('Supported overlays: MMR stats, in-game MMR (TAB), controller and ball speed.'), C_MUTE, 8))
        ocl.addWidget(lbl(message('In OBS: Window Capture source → “BakkyTrack Overlay - …” window'), C_MUTE, 8))
        ocl.addWidget(lbl(message('Select the Windows 10 (1903+) method and allow transparency.'), C_MUTE, 8))
        ocl.addWidget(lbl(message('In capture mode, overlays appear in the taskbar.'), C_MUTE, 8))
        root.addWidget(obscap_card)

        # ── STATSAPI ──────────────────────────────────────────────────────
        api_card = card(bg="#091409")
        al = QVBoxLayout(api_card)
        al.setContentsMargins(14, 10, 14, 10)
        al.setSpacing(6)
        al.addWidget(lbl("STATSAPI", C_GREEN, 9, True))
        al.addWidget(lbl(message('Configure this file before launching Rocket League:'), C_TEXT, 9))
        al.addWidget(lbl("TAGame\\Config\\DefaultStatsAPI.ini", C_GOLD, 9, True))
        ini_preview = QTextEdit()
        ini_preview.setReadOnly(True)
        ini_preview.setFixedHeight(50)
        ini_preview.setText("[TAGame.MatchStatsExporter_TA]\nPacketSendRate=15\nPort=49123")
        al.addWidget(ini_preview)
        open_btn = btn(message('📂 Open Rocket League config folder'), bg=C_BG3, size=9)
        open_btn.clicked.connect(self._open_rl_config)
        auto_btn = btn(message('⚡ Configure automatically'), bg=C_GREEN, fg="#000000", size=9)
        auto_btn.clicked.connect(self._auto_configure_ini)
        btn_row = QHBoxLayout()
        btn_row.addWidget(open_btn)
        btn_row.addWidget(auto_btn)
        al.addLayout(btn_row)
        self._ini_status = lbl("", C_GREEN, 9)
        self._ini_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        al.addWidget(self._ini_status)
        root.addWidget(api_card)

        # ── SONS ──────────────────────────────────────────────────────────
        root.addWidget(lbl(message('SOUNDS'), C_BLUE, 9, True))

        vol_card = card()
        vl = QVBoxLayout(vol_card)
        vl.setContentsMargins(14, 10, 14, 10)
        vl.setSpacing(6)
        vl.addWidget(lbl(message('Master volume'), C_MUTE, 9))
        vol_row = QHBoxLayout()
        vol_icon = lbl("🔈", C_TEXT, 12)
        self._vol_slider = QSlider(Qt.Orientation.Horizontal)
        self._vol_slider.setRange(0, 100)
        self._vol_slider.setValue(int(self.app.config.get("sound_volume", 100)))
        self._vol_slider.setFixedHeight(20)
        self._vol_pct = lbl(f"{self._vol_slider.value()}%", C_TEXT, 10, bold=True)
        self._vol_pct.setFixedWidth(36)

        def _on_vol(v):
            self._vol_pct.setText(f"{v}%")
            self.app.config["sound_volume"] = v
        self._vol_slider.valueChanged.connect(_on_vol)
        vol_row.addWidget(vol_icon)
        vol_row.addWidget(self._vol_slider, 1)
        vol_row.addWidget(lbl("🔊", C_TEXT, 12))
        vol_row.addWidget(self._vol_pct)
        vl.addLayout(vol_row)
        root.addWidget(vol_card)

        for key, label in _SOUND_EVENTS:
            cfg_en = f"sound_{key}"
            cfg_file = f"snd_file_{key}"
            c = card()
            cl = QVBoxLayout(c)
            cl.setContentsMargins(14, 8, 14, 8)
            cl.setSpacing(4)
            cb = bind_text(QCheckBox(), label)
            cb.setChecked(bool(self.app.config.get(cfg_en, True)))
            cb.toggled.connect(lambda v, k=cfg_en: self.app.config.__setitem__(k, v))
            cl.addWidget(cb)
            file_row = QHBoxLayout()
            field = QLineEdit(self.app.config.get(cfg_file, ""))
            bind_text(field, message('sound.wav'), 'setPlaceholderText')
            field.setStyleSheet(f"background:{C_BG3};color:{C_TEXT};border:1px solid {C_GLASS};border-radius:6px;padding:3px 8px;font-size:9px;")
            field.textChanged.connect(lambda v, k=cfg_file: self.app.config.__setitem__(k, v.strip()))
            browse_btn = QPushButton("📂")
            browse_btn.setFixedWidth(30)
            browse_btn.setStyleSheet(
                f"QPushButton{{background:{C_BG3};color:{C_TEXT};border:none;border-radius:4px;padding:3px;font-size:10px;}}"
                f"QPushButton:hover{{background:{C_BLUE};}}")
            browse_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            browse_btn.clicked.connect(lambda _, f=field, k=cfg_file: self._browse(f, k))
            test_btn = QPushButton("▶")
            test_btn.setFixedWidth(30)
            test_btn.setStyleSheet(
                f"QPushButton{{background:{C_BG3};color:{C_GREEN};border:none;border-radius:4px;padding:3px;font-size:10px;}}"
                f"QPushButton:hover{{background:{C_BG3};color:white;}}")
            test_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            if key == "developer_detected":
                test_btn.clicked.connect(
                    lambda _, f=field: self.app._play_sound(f.text().strip())
                    if f.text().strip() else self.app.sound.trigger_sound("developer_detected"))
            else:
                test_btn.clicked.connect(lambda _, f=field: self.app._play_sound(f.text().strip()))
            file_row.addWidget(field, 1)
            file_row.addWidget(browse_btn)
            file_row.addWidget(test_btn)
            cl.addLayout(file_row)
            root.addWidget(c)

        # ── Backup button ──────────────────────────────────────────
        save_btn = btn(message('💾  Save settings'), bg=C_BLUE, fg=C_TEXT, size=11)
        save_btn.setFixedHeight(38)
        save_btn.clicked.connect(self._save_all)
        root.addWidget(save_btn)
        self._save_lbl = lbl("", C_GREEN, 10)
        self._save_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._save_lbl)
        root.addStretch()

    def _on_developer_accounts_changed(self):
        self.app.config["developer_accounts"] = self._developer_accounts_edit.toPlainText()
        self.app._on_developer_players(self.app.match.current_players)
        self.app.players_overlay_win.update_players(self.app.match.current_players)

    def update_developer_status(self, found):
        self._developers_for_display = found
        accounts = parse_developer_accounts(self.app.config.get("developer_accounts", ""))
        if not accounts:
            bind_text(self._developer_status, message('No accounts added. Online status unavailable.'))
            return
        lines = []
        for key, label in accounts.items():
            if key in found:
                lines.append(tr("{name}: in your match", name=found[key]))
            else:
                lines.append(tr("{name}: online status unknown", name=label))
        bind_text(self._developer_status, "\n".join(lines))

    def _labeled_row(self, label_text, widget):
        row = QHBoxLayout()
        row.addWidget(lbl(label_text, C_TEXT, 10))
        row.addStretch()
        row.addWidget(widget)
        return row

    # ── STREAMER ──────────────────────────────────────────────────────────
    def _on_streamer_mute_changed(self, state):
        self.app.config["streamer_mute_audio"] = bool(state)
        self.app.config.save()
        self._update_streamer_btn()

    def _toggle_streamer(self):
        self._streamer_active = not self._streamer_active
        self.app.config["streamer_mode"] = self._streamer_active
        self.app.config.save()
        self.app._apply_streamer_mode(self._streamer_active)
        self._update_streamer_btn()

    def _update_streamer_btn(self):
        if self._streamer_active:
            bind_text(self._streamer_btn, message('🎥  DISABLE STREAMER MODE'))
            self._streamer_btn.setStyleSheet(
                f"QPushButton{{background:{C_ORG};color:#000000;border:none;border-radius:6px;padding:5px 10px;font-size:10px;font-weight:700;}}"
                f"QPushButton:hover{{background:{C_ORG_HOVER};}}")
            bind_text(self._streamer_hint, message('✓  Black bar active and audio muted'))
        else:
            bind_text(self._streamer_btn, message('🎥  ENABLE STREAMER MODE'))
            self._streamer_btn.setStyleSheet(
                f"QPushButton{{background:{C_BG3};color:{C_TEXT};border:none;border-radius:6px;padding:5px 10px;font-size:10px;font-weight:700;}}"
                f"QPushButton:hover{{background:{C_BG3_HOVER};}}")
            bind_text(self._streamer_hint, "")

    # ── ACCOUNT ───────────────────────────────────────────────────────────
    def _refresh_account_label(self):
        """Display the stored account, with its platform if known."""
        cfg = self.app.config
        name = (cfg.get("last_detected_name") or "").strip()
        pid = (cfg.get("last_detected_primary_id") or "").strip()
        if not name and not pid:
            self._account_lbl.setText("—")
            self._account_lbl.setStyleSheet(
                f"color:{C_MUTE};font-size:10px;font-weight:700;background:transparent;")
            self._forget_btn.setEnabled(False)
            return
        plat = pid.split("|", 1)[0] if "|" in pid else ""
        self._account_lbl.setText(f"{name or pid}" + (f"  ·  {plat}" if plat else ""))
        self._account_lbl.setStyleSheet(
            f"color:{C_TEXT};font-size:10px;font-weight:700;background:transparent;")
        self._forget_btn.setEnabled(True)

    def _forget_account(self):
        from PyQt6.QtWidgets import QMessageBox
        name = self.app.config.get("last_detected_name") or tr("this account")
        answer = QMessageBox.question(
            self, tr('Change account'),
            tr("Forget {name}?\n\nThe remembered username and cached MMR will be cleared. "
               "Join a match to detect a new account.", name=name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.app.mmr.forget_account()
        self.app.match.detected_player_name = ""
        self.app.match.detected_player_primary_id = ""
        self._username.setText("")
        self._refresh_account_label()

    # ── APPLICATION ──────────────────────────────────────────────────────
    def _on_startup_toggled(self, checked: bool):
        from services.startup import set_enabled, is_enabled
        if not set_enabled(checked):
            # Re-set the box in its actual state without re-switching the signal
            self._startup_cb.blockSignals(True)
            self._startup_cb.setChecked(is_enabled())
            self._startup_cb.blockSignals(False)
            bind_text(self._startup_hint, message('⚠ Could not change automatic startup.'))
            self._startup_hint.setStyleSheet(
                f"color:{C_ORG};font-size:8px;background:transparent;")
            return
        self.app.config["launch_at_startup"] = checked
        self.app.config.save()
        bind_text(self._startup_hint, message("✓ BakkyTrack will start with Windows.") if checked else "")
        self._startup_hint.setStyleSheet(
            f"color:{C_GREEN};font-size:8px;background:transparent;")

    def _browse_rl_path(self):
        from PyQt6.QtWidgets import QFileDialog
        chosen = QFileDialog.getExistingDirectory(
            self, tr('Rocket League installation folder'),
            self._rl_path.text() or "C:/")
        if chosen:
            self._set_rl_path(chosen)

    def _detect_rl_path(self):
        """Re-launch automatic detection and display what has been found."""
        self.app.config["rl_install_path"] = ""
        try:
            found = self.app._find_rl_config_dirs()
        except Exception as e:
            found = []
            self.app.signals.log_event.emit(tr('[API] Detection failed: {error}', error=str(e)[:60]))
        self._rl_path.setText("")
        if found:
            bind_text(self._rl_path_hint, message("✓ Found: {path}", path=found[0]))
            color = C_GREEN
        else:
            bind_text(self._rl_path_hint, message('⚠ Folder not found. Use Browse to select it.'))
            color = C_ORG
        self._rl_path_hint.setStyleSheet(
            f"color:{color};font-size:8px;background:transparent;")
        self.app.config.save()

    def _set_rl_path(self, path: str):
        import os
        self._rl_path.setText(path)
        self.app.config["rl_install_path"] = path
        self.app.config.save()
        ok = (os.path.isdir(os.path.join(path, "TAGame", "Config"))
              or os.path.basename(path).lower() == "config")
        bind_text(self._rl_path_hint, message("✓ Valid folder.") if ok
                  else message("⚠ TAGame\\Config was not found here. Check the folder."))
        self._rl_path_hint.setStyleSheet(
            f"color:{C_GREEN if ok else C_ORG};font-size:8px;background:transparent;")

    # ── PLATFORM ─────────────────────────────────────────────────────────
    def _on_platform_changed(self, platform):
        if platform == "steam":
            bind_text(self._username_lbl, message('Steam ID (64-bit):'))
            bind_text(self._username, "76561198012345678", "setPlaceholderText")
        else:
            bind_text(self._username_lbl, message('Username:'))
            bind_text(self._username, message('MyUsername#1234'), 'setPlaceholderText')

    # ── RL CONFIG ─────────────────────────────────────────────────────────
    def _find_rl_config_dirs(self):
        rl_variants = ["rocketleague", "Rocket League", "RocketLeague"]
        base_paths = [
            r"C:\Program Files\Epic Games", r"C:\Program Files (x86)\Epic Games",
            r"C:\Program Files (x86)\Steam\steamapps\common", r"C:\Program Files\Steam\steamapps\common",
        ]
        found = []
        for base in base_paths:
            if not os.path.exists(base):
                continue
            for variant in rl_variants:
                cfg_dir = os.path.join(base, variant, "TAGame", "Config")
                if os.path.exists(cfg_dir):
                    found.append(cfg_dir)
        return found

    def _open_rl_config(self):
        dirs = self._find_rl_config_dirs()
        QDesktopServices.openUrl(QUrl.fromLocalFile(dirs[0] if dirs else os.path.expanduser("~")))

    def _auto_configure_ini(self):
        dirs = self._find_rl_config_dirs()
        found = []
        ini_content = "[TAGame.MatchStatsExporter_TA]\nPacketSendRate=15\nPort=49123\n"
        for cfg_dir in dirs:
            ini_path = os.path.join(cfg_dir, "DefaultStatsAPI.ini")
            try:
                with open(ini_path, "w", encoding="utf-8") as f:
                    f.write(ini_content)
                found.append(ini_path)
            except Exception as e:
                bind_text(self._ini_status, message("Error: {error}", error=e))
                return
        if found:
            self._ini_status.setStyleSheet(f"color:{C_GREEN};font-size:9px;")
            bind_text(self._ini_status, message("✓ Configured in %n folder(s)", n=len(found)))
        else:
            self._ini_status.setStyleSheet(f"color:{C_ORG};font-size:9px;")
            bind_text(self._ini_status, message('⚠  Rocket League folder not found'))
        QTimer.singleShot(5000, lambda: bind_text(self._ini_status, ""))

    # ── SOUND ─────────────────────────────────────────────────────────────
    def _browse(self, field, cfg_key):
        import os as _os
        path, _ = QFileDialog.getOpenFileName(
            self, tr('Choose a sound'), "", tr("Audio (*.wav *.mp3 *.ogg *.flac);;All files (*)"))
        if path:
            rel = _os.path.relpath(path, _get_app_dir())
            if not rel.startswith(".."):
                path = rel
            field.setText(path)
            self.app.config[cfg_key] = path
            self.app.config.save()

    # ── SAVE ──────────────────────────────────────────────────────────────
    def _save_all(self):
        self.app.config["platform"] = self._platform.currentText()
        self.app.config["username"] = self._username.text().strip()
        self.app.config["result_overlay_enabled"] = self._result_overlay_enabled.isChecked()
        self.app.config["result_overlay_theme"] = self._result_theme.currentData()
        self.app.config.save()
        bind_text(self._save_lbl, message('✓  Saved!'))
        QTimer.singleShot(2500, lambda: bind_text(self._save_lbl, ""))
        self.app.fetch_mmr_async(force=True)


def _get_app_dir() -> str:
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _open_guest_browser(url: str):
    import subprocess, webbrowser
    browsers = [
        (r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--guest"),
        (r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe", "--guest"),
        (r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", "--guest"),
        (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "--guest"),
        (r"C:\Program Files\Mozilla Firefox\firefox.exe", "--private-window"),
        (r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe", "--private-window"),
    ]
    for exe, flag in browsers:
        if os.path.exists(exe):
            try:
                subprocess.Popen([exe, flag, url])
                return
            except Exception:
                continue
    webbrowser.open(url)
