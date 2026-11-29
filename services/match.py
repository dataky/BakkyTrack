"""services/match.py — MatchService : StatsAPI TCP, parsing events, session W/L."""
from i18n import message, tr
import time, socket, json, threading, re
from signals import AppSignals
from services.match_result import MatchResultTracker, team_number


_B_OPEN      = ord('{')
_B_CLOSE     = ord('}')
_B_QUOTE     = ord('"')
_B_BACKSLASH = ord('\\')

# Name of the event read directly in the rough bytes, above all json.loads.
_EVENT_RE = re.compile(rb'"Event"\s*:\s*"([^"]{1,40})"')

# Only these events have an effect in _process_event. The StatsAPI
# emits many more (ball touches, clock, replays...) : with each
# dribble or aerial key, they arrive in a gust. Decoding and
# displaying them cost ~0.4 ms of thread GUI each, to end up ignored.
_HANDLED_EVENTS = frozenset((
    b"UpdateState", b"MatchCreated", b"MatchInitialized",
    b"RoundStarted", b"CountdownBegin", b"StatfeedEvent",
    b"CrossbarHit", b"MatchEnded", b"MatchDestroyed", b"ReplayCreated",
))

# Journaled at most once per second: continuously issued during the game.
_THROTTLED_LOG_EVENTS = frozenset((b"UpdateState", b"StatfeedEvent"))


class MatchService:
    def __init__(self, config, signals: AppSignals):
        self.config  = config
        self.signals = signals
        self.wins          = 0
        self.losses        = 0
        self.streak        = 0
        self.streak_type   = None
        self.history       = []
        self.session_start = time.time()
        self.my_team              = None
        self._last_known_my_team  = None
        self.team_scores          = {}
        self._last_scores         = {}
        self.current_players         = []
        self._current_player_names   = frozenset()
        self.current_game_state      = {}
        self.detected_player_name    = ""
        self.detected_player_primary_id = ""
        self._result_tracker      = MatchResultTracker()
        self._goal_counts         = {0: 0, 1: 0}
        self._prev_tgt_stats      = {}
        self._match_result_saved  = False
        self._match_started       = False
        self._had_opponent        = False
        self._last_update_log_t   = 0.0
        self._ignored_events      = 0     # filtered events from last log
        self._last_ball_speed_t   = 0.0   # throttle signal emission ball_speed (~15Hz)
        self._BALL_SPEED_INTERVAL = 0.065 # 65ms ≈ 15Hz (identique au throttle de l'overlay)
        self._running  = True
        self._tcp_sock = None

    def _emit_status(self, state, text):
        self.signals.status_changed.emit(state, text)

    def add(self, t, auto=False):
        if t == "win": self.wins += 1
        else:          self.losses += 1
        if self.streak_type == t: self.streak += 1
        else: self.streak = 1; self.streak_type = t
        self.history.insert(0, (t, time.strftime("%H:%M:%S"), auto))
        self.signals.match_result.emit(t)

    def remove(self, t):
        if t == "win"  and self.wins   > 0: self.wins   -= 1
        elif t == "loss" and self.losses > 0: self.losses -= 1
        else: return
        for i, h in enumerate(self.history):
            if h[0] == t: self.history.pop(i); break
        self._recalc_streak()
        self.signals.match_result.emit(t)

    def _recalc_streak(self):
        if not self.history:
            self.streak = 0; self.streak_type = None; return
        self.streak_type = self.history[0][0]; self.streak = 0
        for h in self.history:
            if h[0] == self.streak_type: self.streak += 1
            else: break

    def reset_session(self, mmr_service=None):
        self.wins = 0; self.losses = 0; self.history = []
        self.streak = 0; self.streak_type = None
        self.session_start = time.time()
        self.signals.match_result.emit("reset")
        if mmr_service:
            mmr_service.reset_deltas()
            self.signals.mmr_updated.emit()

    def start(self):
        self._running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self._running = False
        if self._tcp_sock:
            try: self._tcp_sock.close()
            except: pass
            self._tcp_sock = None

    def restart(self, port=None):
        self.stop()
        if port is not None:
            self.config["statsapi_port"] = port
        # Use QTimer instead of time.sleep to avoid blocking GUI
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(250, self.start)

    def _loop(self):
        while self._running:
            port = self.config["statsapi_port"]
            self._emit_status("", message("Connecting to StatsAPI on port {port}…", port=port))
            sock = None
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(5)
                sock.connect(("127.0.0.1", port))
                sock.settimeout(None)
                self._tcp_sock = sock
                self._emit_status("connected", message("StatsAPI connected · port {port}", port=port))
                buf = b""
                while self._running:
                    try:    chunk = sock.recv(4096)
                    except OSError: break
                    if not chunk: break
                    buf += chunk
                    while buf:
                        start = buf.find(b"{")
                        if start == -1: buf = b""; break
                        buf = buf[start:]
                        depth = end = 0; in_str = escaped = False
                        for i, bv in enumerate(buf):
                            if escaped:          escaped = False; continue
                            if bv == _B_BACKSLASH and in_str: escaped = True; continue
                            if bv == _B_QUOTE:   in_str = not in_str; continue
                            if in_str:           continue
                            if bv == _B_OPEN:    depth += 1
                            elif bv == _B_CLOSE:
                                depth -= 1
                                if depth == 0: end = i; break
                        if end == 0 and depth != 0: break
                        msg = buf[:end + 1]; buf = buf[end + 1:]

                        # Filtering BEFORE json.loads and before log: An unmanaged
                        # event should not cost the GUI thread. If the name is
                        # unreadable, you let it pass (you don't lose anything).
                        _m = _EVENT_RE.search(msg, 0, 200)
                        _ev = _m.group(1) if _m else None
                        if _ev is not None and _ev not in _HANDLED_EVENTS:
                            self._ignored_events += 1
                            continue

                        try:
                            _now = time.monotonic()
                            if _ev in _THROTTLED_LOG_EVENTS:
                                # One log/s, and we report what has been filtered
                                # in the meantime to keep the journal honest.
                                if (_now - self._last_update_log_t) >= 1.0:
                                    self._last_update_log_t = _now
                                    _extra = ""
                                    if self._ignored_events:
                                        _extra = "  (+" + tr("%n ignored event(s)", n=self._ignored_events) + ")"
                                        self._ignored_events = 0
                                    self.signals.log_event.emit(msg[:80].decode(errors="replace") + _extra)
                            else:
                                self.signals.log_event.emit(msg[:80].decode(errors="replace"))
                        except RuntimeError:
                            return
                        try:
                            self._process_event(json.loads(msg))
                        except Exception as e:
                            try: self.signals.log_event.emit(tr('StatsAPI parse error: {error}', error=e))
                            except RuntimeError: return
            except ConnectionRefusedError:
                if not self._running: return
                try: self._emit_status("error", message("Connection refused. Launch Rocket League."))
                except RuntimeError: return
            except socket.timeout:
                if not self._running: return
                try: self._emit_status("error", message("Connection timed out. Restart Rocket League."))
                except RuntimeError: return
            except Exception as e:
                if not self._running: return
                try: self._emit_status("error", message("Error: {error}", error=str(e)[:50]))
                except RuntimeError: return
            finally:
                if sock:
                    try: sock.close()
                    except: pass
                self._tcp_sock = None; self.my_team = None
                try: self._emit_status("error", message("Disconnected"))
                except RuntimeError: pass
            if self._running:
                time.sleep(3)
                try: self.signals.log_event.emit(tr("Reconnecting to StatsAPI…"))
                except RuntimeError: return

    def _process_event(self, outer: dict):
        if not isinstance(outer, dict):
            return
        event = outer.get("Event", "")
        inner = outer.get("Data", {})
        if isinstance(inner, str):
            try: inner = json.loads(inner)
            except: return
        if not isinstance(inner, dict):
            return

        if event == "UpdateState":
            game    = inner.get("Game", {})
            players = inner.get("Players", [])
            if not isinstance(game, dict) or not isinstance(players, list):
                return
            players = [p for p in players if isinstance(p, dict)]
            # If MatchCreated was missed during a reconnection,
            # do not reuse the team and the previous match score.
            guid = inner.get("MatchGuid", "")
            if guid and guid != self._result_tracker.active_guid:
                self.my_team = None
                self._last_known_my_team = None
                self._match_result_saved = False
                self._match_started = False
                self._had_opponent = False
                self.team_scores = {}
                self._last_scores = {}
                self._goal_counts = {0: 0, 1: 0}
            self.current_game_state = game
            self.current_players = players
            _ball_speed_kmh = game.get("Ball", {}).get("Speed", 0.0)
            # Throttle: emit at max 15Hz (do not saturate the Qt cross-thread tail at 60Hz)
            _now_bs = time.monotonic()
            if _now_bs - self._last_ball_speed_t >= self._BALL_SPEED_INTERVAL:
                self._last_ball_speed_t = _now_bs
                self.signals.ball_speed_updated.emit(round(_ball_speed_kmh, 3))
            # frozenset and not tuple : the order of the table Players provided by the
            # StatsAPI changes during the game (reordering the scoreboard).
            # With a tuple, players_updated was re-ejected in a loop
            # and pulled all the players' MMR fetch pipeline.
            new_names = frozenset((p.get("Name"), p.get("TeamNum")) for p in players)
            if new_names != self._current_player_names:
                self._current_player_names = new_names
                self.signals.players_updated.emit(players)
            for team in game.get("Teams", []):
                if not isinstance(team, dict):
                    continue
                tnum = team_number(team.get("TeamNum"))
                score = team.get("Score")
                if tnum is None or type(score) is not int or score < 0:
                    continue
                prev  = self._last_scores.get(tnum, -1)
                if prev >= 0 and score > prev:
                    self._goal_counts[tnum] = self._goal_counts.get(tnum, 0) + 1
                    if self.my_team is not None:
                        snd = "goal_scored" if tnum == self.my_team else "goal_conceded"
                        self.signals.trigger_sound.emit(snd)

                self._last_scores[tnum] = score
                self.team_scores[tnum]  = score
            match_guid = inner.get("MatchGuid", "")
            if match_guid:
                if not self._had_opponent:
                    self._had_opponent = True
                    if self._match_started:
                        self.signals.game_phase_changed.emit("ingame")
            else:
                self._had_opponent = False
            if self.my_team is None:
                self._detect_local_player(players)
            self._observe_result(event, inner)

        elif event == "MatchCreated":
            self._match_result_saved = False
            self._match_started      = False
            self._had_opponent       = False
            self.my_team             = None
            self._last_known_my_team = None
            self.team_scores         = {}
            self._last_scores        = {}
            self._goal_counts        = {0: 0, 1: 0}
            self.current_players         = []
            self._current_player_names   = frozenset()
            self.current_game_state      = {}
            self._observe_result(event, inner)
            self.signals.game_phase_changed.emit("lobby")

        elif event in ("MatchInitialized",):
            self._observe_result(event, inner)

        elif event in ("RoundStarted", "CountdownBegin"):
            # The countdown also exists before a cancelled
            # match. Only active play is proof of start.
            if event == "RoundStarted":
                self._match_started = True
            self._observe_result(event, inner)
            if self._match_started and self._had_opponent:
                self.signals.game_phase_changed.emit("ingame")

        elif event == "StatfeedEvent":
            ev_name     = inner.get("EventName", "")
            main_target = inner.get("MainTarget", {})
            sec_target  = inner.get("SecondaryTarget", {})
            my_name     = self.detected_player_name
            if ev_name == "Demolish":
                if sec_target.get("Name") == my_name:
                    self.signals.trigger_sound.emit("demo_me")
                elif main_target.get("Name") == my_name:
                    self.signals.trigger_sound.emit("demo_opponent")
            elif ev_name in ("Save", "AerialSave", "AerialSaveReward"):
                if main_target.get("Name") == my_name:
                    self.signals.trigger_sound.emit("save")
            elif ev_name in ("EpicSave", "EpicAerialSave"):
                if main_target.get("Name") == my_name:
                    self.signals.trigger_sound.emit("epic_save")

        elif event == "CrossbarHit":
            self.signals.trigger_sound.emit("crossbar")

        elif event == "MatchEnded":
            if not self._observe_result(event, inner):
                self.signals.log_event.emit(
                    tr('Match ended without a new result. It was already recorded, had not started, or had an unknown player or winner.'))
            # A late event of an old GUID does not empty the new part.
            # Its report uses the context chosen by the tracker.
            if inner.get("MatchGuid") == self._result_tracker.active_guid:
                self.my_team = None
                self._match_started = False
                self.signals.game_phase_changed.emit("lobby")

        elif event == "MatchDestroyed":
            self._observe_result(event, inner)
            guid = inner.get("MatchGuid", "")
            if guid and guid != self._result_tracker.active_guid:
                return
            if not self._match_result_saved and self._match_started:
                self.signals.log_event.emit(
                    tr('Left without a result. The match had not started, was tied, or had no known winner.'))
            self.my_team              = None
            self._last_known_my_team  = None
            self._prev_tgt_stats      = {}
            self._match_result_saved  = False
            self._match_started       = False
            self._had_opponent        = False
            self.current_players         = []
            self._current_player_names   = frozenset()
            self.signals.players_updated.emit([])
            self.signals.game_phase_changed.emit("lobby")

        elif event == "ReplayCreated":
            self._observe_result(event, inner)

        elif event in ("PodiumStart", "GoalReplayStart"):
            pass

    def _detect_local_player(self, players):
        """Identify a configured/remembered account without guessing its team.

        Target is the spectator POV; Boost/Speed and platform membership do
        not identify the local player. Require a unique name or PrimaryId.
        """
        configured = str(self.config.get("username") or "").strip()
        known_id = (self.detected_player_primary_id or
                    self.config.get("last_detected_primary_id") or "")
        known_name = (configured or self.detected_player_name or
                      self.config.get("last_detected_name") or "").strip().casefold()
        candidates = []
        if known_id and not configured:
            candidates = [p for p in players if p.get("PrimaryId") == known_id]
        if not candidates and known_name:
            platform = self.config.get("platform", "epic").lower()
            prefix = {"epic": "Epic", "steam": "Steam", "ps4": "PS4",
                      "xbox": "XboxOne", "switch": "Switch"}.get(platform, "Epic")
            for p in players:
                pid = str(p.get("PrimaryId") or "")
                parts = pid.split("|")
                name_matches = str(p.get("Name") or "").strip().casefold() == known_name
                id_matches = (pid.casefold() == known_name or
                              (len(parts) >= 2 and parts[0] == prefix and
                               parts[1].casefold() == known_name))
                if name_matches or id_matches:
                    candidates.append(p)
        # Duplicate display names, bots and spectating are deliberately not
        # assigned an arbitrary team. A known ID resolves duplicate names.
        if len(candidates) > 1 and known_id:
            candidates = [p for p in candidates if p.get("PrimaryId") == known_id]
        if len(candidates) != 1:
            return
        player = candidates[0]
        team = team_number(player.get("TeamNum"))
        if team is None:
            return
        self.my_team = self._last_known_my_team = team
        self.detected_player_name = str(player.get("Name") or "")
        self.detected_player_primary_id = str(player.get("PrimaryId") or "")
        self.signals.player_detected.emit(self.detected_player_name, team)
        self.signals.player_detected_with_id.emit(
            self.detected_player_name, team, self.detected_player_primary_id)

    def _observe_result(self, event, data):
        my_team = self.my_team
        if my_team is None:
            my_team = self._last_known_my_team
        report = self._result_tracker.observe(
            event, data, my_team, self.detected_player_name,
            self.detected_player_primary_id)
        if report is None:
            return False
        if report["match_guid"] == self._result_tracker.active_guid:
            self._match_result_saved = True
        score = f"{report['my_score']}-{report['opp_score']}"
        source = report["result_source"]
        if source == "score au départ":
            source = "score at departure"
        self.signals.log_event.emit(
            f"{source} → {report['result'].upper()} ({score})")
        if hasattr(self.signals, "match_completed"):
            self.signals.match_completed.emit(report)
        else:
            self.signals.match_result.emit("__auto__" + report["result"])
        return True
