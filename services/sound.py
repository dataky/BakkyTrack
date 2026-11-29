"""services/sound.py — SoundService + cache in-game tracker.gg."""
from i18n import tr
import os, time, threading, urllib.parse, urllib.request, urllib.error, json
from concurrent.futures import ThreadPoolExecutor
from config import BASE_DIR, SSL_CTX, SSL_CTX_NOVERIFY, PLAYLIST_KEY_TO_ID, RANKS, TRACKER_HEADERS
from signals import AppSignals

try:
    import pygame
    PYGAME_AVAILABLE = True
except ImportError:
    PYGAME_AVAILABLE = False

_PLAT_TO_SLUG = {
    "Epic": "epic", "Steam": "steam",
    "PS4": "psn", "XboxOne": "xbl", "Switch": "switch",
}

_INGAME_CACHE_TTL = 86400  # Allow long sessions and clear the cache on match events.
_ingame_fetch_lock = threading.Lock()
_ingame_fetch_last = 0.0
_INGAME_FETCH_GAP  = 0.0  # The thread pool handles parallel lookups.
_INGAME_POOL_SIZE  = 6
_ingame_executor   = ThreadPoolExecutor(max_workers=_INGAME_POOL_SIZE)
# Protect the cache while background workers write and the GUI copies it.
_ingame_cache_lock = threading.Lock()

# Track PrimaryIds already queued in the pool. Repeated player updates can
# otherwise grow its unbounded work queue and overwhelm the GUI with signals.
_ingame_inflight: set = set()
_INGAME_ERROR_BACKOFF = 60.0  # Delay before retrying a failed lookup.
_INGAME_MAX_ATTEMPTS  = 3     # Stop retrying until the next game.

# Batch worker notifications because each signal rebuilds the GUI overlays.
_NOTIFY_MIN_INTERVAL = 0.25
_notify_lock  = threading.Lock()
_notify_last  = 0.0
_notify_timer = None


def _flush_notify(signals):
    global _notify_last, _notify_timer
    with _notify_lock:
        _notify_timer = None
        _notify_last  = time.monotonic()
    try:
        signals.mmr_updated.emit()
    except RuntimeError:
        pass


def _notify_cache_updated(signals):
    """Issue mmr_updated no more than once every _NOTIFY_MIN_INTERVAL s.

    Updates arriving during the window are grouped together and delivered
    by a single deferred emit (so you never lose the last one)."""
    global _notify_last, _notify_timer
    if signals is None:
        return
    with _notify_lock:
        now   = time.monotonic()
        delay = _NOTIFY_MIN_INTERVAL - (now - _notify_last)
        if delay <= 0:
            _notify_last = now
            emit_now = True
        else:
            emit_now = False
            if _notify_timer is None:
                _notify_timer = threading.Timer(delay, _flush_notify, args=(signals,))
                _notify_timer.daemon = True
                _notify_timer.start()
    if emit_now:
        try:
            signals.mmr_updated.emit()
        except RuntimeError:
            pass


def _store_error(cache: dict, primary_id: str, http_code: int, permanent: bool = False):
    """Writes a failure entry by keeping the attempt counter.

    `permanent`: failure that cannot be resolved by retending (malformed ID)."""
    with _ingame_cache_lock:
        old = cache.get(primary_id, {})
        attempts = _INGAME_MAX_ATTEMPTS if permanent else old.get("attempts", 0) + 1
        cache[primary_id] = {
            "status": "error", "http_code": http_code,
            "playlists": old.get("playlists", {}),
            "attempts": attempts, "timestamp": time.time(),
        }


# Render server replica: text playlist → digital id used by cache
_SERVER_PLAYLIST_IDS = PLAYLIST_KEY_TO_ID

# HTTP tracker.gg codes that trigger the server fold (retrieving is useless).
_SERVER_FALLBACK_CODES = frozenset({403, 404, 429})


def _fetch_player_from_server(primary_id: str, cache: dict, server_fetcher, signals=None) -> bool:
    """Replies via the Render server when tracker.gg does not know the player.

    The server only returns MMR/rang: no peak, no number of wins.
    Smurf detection is therefore inactive for this player (is_smurf=False),
    and the TAB overlay simply masks the Peak. Only works for Epic IDs.
    Return True if the cache has been filled in."""
    if server_fetcher is None or not primary_id.startswith("Epic|"):
        return False
    parts = primary_id.split("|")
    epic_id = parts[1].strip() if len(parts) >= 2 else ""
    if not epic_id:
        return False
    try:
        data = server_fetcher.fetch_sync(epic_id, "epic", user_id=epic_id)
    except Exception as e:
        if signals:
            signals.log_event.emit(tr('[Fallback server] Request for {id} failed: {error}', id=epic_id, error=str(e)[:60]))
        return False

    playlists = {}
    for pl_key, values in (data or {}).items():
        pl_id = _SERVER_PLAYLIST_IDS.get(pl_key)
        if pl_id is None or not isinstance(values, dict):
            continue
        try:
            playlists[pl_id] = {
                "mmr": int(values.get("mmr") or 0),
                "tier_name": values.get("rank") or "Unranked",
                "tier_id": int(values.get("tier_id") or 0),
            }
        except (TypeError, ValueError):
            continue
    if not playlists:
        return False

    with _ingame_cache_lock:
        cache[primary_id] = {
            "status": "ok", "playlists": playlists, "source": "server",
            "is_smurf": False, "attempts": 0, "timestamp": time.time(),
        }
    if signals:
        signals.log_event.emit(tr('[Fallback server] Current MMR retrieved for {id}.', id=epic_id))
    return True


def _fetch_player_for_ingame(primary_id: str, display_name: str, cache: dict,
                             smurf_enabled: bool = True, signals=None,
                             server_fetcher=None, server_first=False):
    """Release the in-flight guard when a lookup finishes, even on error.

    Mark unexpected failures as errors so the next match can retry the lookup.
    Entries left as "loading" would remain ineligible for retry.
    """
    try:
        _fetch_player_for_ingame_impl(
            primary_id, display_name, cache, smurf_enabled, signals,
            server_fetcher, server_first)
    except BaseException as e:
        _store_error(cache, primary_id, 0)
        if signals:
            try:
                signals.log_event.emit(
                    tr('[In-game MMR] Unexpected error for {name}: {kind}: {error}', name=display_name, kind=type(e).__name__, error=str(e)[:60]))
            except Exception:
                pass
        _notify_cache_updated(signals)
        raise
    finally:
        with _ingame_cache_lock:
            _ingame_inflight.discard(primary_id)


def _fetch_player_for_ingame_impl(primary_id: str, display_name: str, cache: dict,
                                  smurf_enabled: bool = True, signals=None,
                                  server_fetcher=None, server_first=False):
    global _ingame_fetch_last
    parts = primary_id.split("|")
    if len(parts) < 2:
        _store_error(cache, primary_id, 0, permanent=True)
        return
    plat_raw = parts[0]
    user_id  = parts[1]
    slug     = _PLAT_TO_SLUG.get(plat_raw, "epic")
    target   = user_id if slug == "steam" else urllib.parse.quote(display_name, safe="")
    if not target:
        _store_error(cache, primary_id, 0, permanent=True)
        return
    if server_first and _fetch_player_from_server(primary_id, cache, server_fetcher, signals):
        _notify_cache_updated(signals)
        return
    # No global lock — calls are paralleled by ThreadPoolExecutor
    url = (f"https://api.tracker.gg/api/v2/rocket-league/standard/profile"
           f"/{slug}/{target}")
    _MAX_ATTEMPTS = 2
    _RETRY_WAIT   = 1
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            req = urllib.request.Request(url, headers=TRACKER_HEADERS)
            ctx = SSL_CTX if SSL_CTX is not None else SSL_CTX_NOVERIFY
            try:
                with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
                    raw = resp.read().decode("utf-8")
            except Exception:
                with urllib.request.urlopen(req, timeout=8) as resp:
                    raw = resp.read().decode("utf-8")
            data = json.loads(raw)
            if not isinstance(data.get("data"), dict):
                raise ValueError("No profile data")
            playlists = {}
            total_wins = 0
            trn_score = 0
            for seg in data["data"].get("segments", []):
                if seg.get("type") == "overview":
                     wins_val = seg.get("stats", {}).get("wins", {}).get("value")
                     if wins_val is not None:
                         total_wins = int(wins_val)
                     score_val = seg.get("stats", {}).get("score", {}).get("value")
                     if score_val is not None:
                         trn_score = float(score_val)
                if seg.get("type") != "playlist":
                    continue
                pid_val   = seg.get("attributes", {}).get("playlistId")
                s         = seg.get("stats", {})
                tier_name = s.get("tier", {}).get("metadata", {}).get("name", "Unranked")
                mmr_val   = s.get("rating", {}).get("value", 0)
                try:
                    tier_id = RANKS.index(tier_name)
                except ValueError:
                    tier_id = 0
                playlists[pid_val] = {
                    "mmr": int(mmr_val) if mmr_val else 0,
                    "tier_name": tier_name, "tier_id": tier_id,
                }
            for seg in data["data"].get("segments", []):
                if seg.get("type") != "peak-rating":
                    continue
                pid_val  = seg.get("attributes", {}).get("playlistId")
                peak_val = seg.get("stats", {}).get("peakRating", {}).get("value")
                if pid_val is not None and peak_val:
                    if pid_val in playlists:
                        playlists[pid_val]["peak_mmr"] = int(peak_val)
                    else:
                        playlists[pid_val] = {"mmr": 0, "tier_name": "Unranked",
                                              "tier_id": 0, "peak_mmr": int(peak_val)}
            
            is_smurf = False
            max_tier = max([p.get("tier_id", 0) for p in playlists.values()] + [0])
            if smurf_enabled:
                if max_tier >= 16:  # Champion or above
                    if (0 < trn_score < 150000) or (0 < total_wins < 250):
                        is_smurf = True
                elif 10 <= max_tier <= 15:  # Diamond & Platinum
                    if (0 < trn_score < 80000) or (0 < total_wins < 120):
                        is_smurf = True
                
            with _ingame_cache_lock:
                cache[primary_id] = {"status": "ok", "playlists": playlists, "wins": total_wins,
                                     "is_smurf": is_smurf, "attempts": 0, "timestamp": time.time()}
            _notify_cache_updated(signals)
            return
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < _MAX_ATTEMPTS:
                time.sleep(_RETRY_WAIT * attempt)
                continue
            # Codes for which tracker.gg will not give anything more by retending:
            #   404 = Player Not Found (private profile, pseudo changed, unindexed)
            #   403 = blocked by Cloudflare
            #   429 = limit rate (attempts already exhausted above)
            # Switch to the BakkyTrack server rather than leave [?].
            if e.code in _SERVER_FALLBACK_CODES:
                if signals:
                    signals.log_event.emit(
                        tr('[tracker.gg] HTTP {code} for {name}. Trying the fallback server.', code=e.code, name=display_name))
                if _fetch_player_from_server(primary_id, cache, server_fetcher, signals):
                    _notify_cache_updated(signals)
                    return
            _store_error(cache, primary_id, e.code)
            _notify_cache_updated(signals)
            return
        except Exception:
            if attempt < _MAX_ATTEMPTS:
                time.sleep(_RETRY_WAIT * attempt)
                continue
            _store_error(cache, primary_id, 0)
            _notify_cache_updated(signals)


class SoundService:
    def __init__(self, config, signals: AppSignals):
        self.config  = config
        self.signals = signals
        self._ingame_stats_cache: dict = {}
        self._saved_system_vol = None
        self._server_fetcher = None

    def _get_server_fetcher(self):
        """Fetcher Render server, used in fold of 404 tracker.gg.
        Created on request; the pool of connections is shared at the class level."""
        if self._server_fetcher is None:
            try:
                from services.mmr_fetcher_rlapi import RLAPIMmrFetcher
                self._server_fetcher = RLAPIMmrFetcher(self.config, self.signals)
            except Exception as e:
                self.signals.log_event.emit(tr('[Fallback server] Unavailable: {error}', error=str(e)[:60]))
                return None
        return self._server_fetcher

    def clear_opponents_cache(self, my_pid):
        with _ingame_cache_lock:
            my_entry = self._ingame_stats_cache.get(my_pid)
            self._ingame_stats_cache.clear()
            if my_pid and my_entry:
                self._ingame_stats_cache[my_pid] = my_entry

    def play_sound(self, file_str):
        if not PYGAME_AVAILABLE or not file_str:
            return
        def _play(f=file_str):
            try:
                path = f if os.path.isabs(f) else os.path.join(BASE_DIR, f)
                if not os.path.exists(path):
                    self.signals.log_event.emit(tr('[Sound] File not found: {path}', path=f))
                    return
                try:
                    if not pygame.mixer.get_init():
                        pygame.mixer.init()
                except Exception:
                    pass
                snd = pygame.mixer.Sound(path)
                vol = self.config.get("sound_volume", 100) / 100.0
                snd.set_volume(max(0.0, min(1.0, vol)))
                snd.play()
                ms = int(snd.get_length() * 1000) + 100
                pygame.time.wait(min(ms, 10000))
            except Exception as e:
                self.signals.log_event.emit(tr('[Sound] Error: {error}', error=e))
        threading.Thread(target=_play, daemon=True).start()

    def trigger_sound(self, event_key: str):
        if not self.config.get(f"sound_{event_key}", True):
            return
        f = self.config.get(f"snd_file_{event_key}", "")
        if f:
            self.play_sound(f)
        elif event_key == "developer_detected" and self.config.get("sound_volume", 100) > 0:
            # Its built-in Windows when no custom file is selected.
            try:
                import winsound
                threading.Thread(target=lambda: winsound.MessageBeep(winsound.MB_ICONEXCLAMATION),
                                 daemon=True).start()
            except (ImportError, RuntimeError):
                pass

    def fetch_players_for_ingame(self, players: list, my_pid: str,
                                 mmr_to_ingame_entry_fn):
        now = time.time()
        server_fetcher = self._get_server_fetcher()
        for p in players:
            pid  = p.get("PrimaryId", "")
            name = p.get("Name", "")
            if not pid:
                continue
            # Fetch decision fully locked: the test and installation of
            # the "loading"/inflight marker must be atomic, otherwise
            # two close players_updateds submit twice the same player.
            with _ingame_cache_lock:
                if pid in _ingame_inflight:
                    continue  # task already in queue or in progress
                entry = self._ingame_stats_cache.get(pid)
                if pid == my_pid and not entry:
                    self._ingame_stats_cache[pid] = mmr_to_ingame_entry_fn()
                    entry = self._ingame_stats_cache.get(pid)
                if entry:
                    status = entry.get("status")
                    age    = now - entry.get("timestamp", 0)
                    if status == "ok" and age < _INGAME_CACHE_TTL:
                        continue
                    if status == "loading":
                        continue  # safety net if the entry survives a clear
                    if status == "error":
                        attempts = entry.get("attempts", 1)
                        # A 429/403 of tracker.gg does not resolve itself by
                        # immediately retending: backoff growing, then abandoning.
                        if attempts >= _INGAME_MAX_ATTEMPTS:
                            continue
                        if age < _INGAME_ERROR_BACKOFF * attempts:
                            continue
                self._ingame_stats_cache[pid] = {
                    "status": "loading",
                    "playlists": (entry or {}).get("playlists", {}),
                    "attempts": (entry or {}).get("attempts", 0),
                    "timestamp": now,
                }
                _ingame_inflight.add(pid)
            # Parallel launch via ThreadPoolExecutor (no 1.2s gap)
            try:
                _ingame_executor.submit(
                    _fetch_player_for_ingame,
                    pid, name, self._ingame_stats_cache,
                    self.config.get("smurf_detection_enabled", True),
                    self.signals, server_fetcher, pid == my_pid
                )
            except Exception:
                # Pool stopped (app closed): do not leave the pid blocked
                with _ingame_cache_lock:
                    _ingame_inflight.discard(pid)
        # We do not block — the results arrive asynchronously

    def refresh_own_ingame_cache(self, my_pid: str, entry: dict):
        if my_pid:
            with _ingame_cache_lock:
                self._ingame_stats_cache[my_pid] = entry

    @property
    def ingame_stats_cache(self):
        # Give the GUI a snapshot it can read while workers update the cache.
        with _ingame_cache_lock:
            return dict(self._ingame_stats_cache)

    def mute_system_audio(self):
        """Thread-safe wrapper — executes the mute in a dedicated thread."""
        import threading
        threading.Thread(target=self._mute_system_audio_impl, daemon=True).start()

    def _mute_system_audio_impl(self):
        import sys as _sys
        if _sys.platform != "win32":
            return
        if not self.config.get("streamer_mute_audio", True):
            return
        try:
            from pycaw.pycaw import AudioUtilities, ISimpleAudioVolume
            RL_NAMES = {"rocketleague.exe", "rocket league.exe"}
            sessions = AudioUtilities.GetAllSessions()
            muted_sessions = []
            for session in sessions:
                try:
                    if session.Process and session.Process.name().lower() in RL_NAMES:
                        vol = session._ctl.QueryInterface(ISimpleAudioVolume)
                        if not vol.GetMute():
                            vol.SetMute(1, None)
                            muted_sessions.append(vol)
                except Exception:
                    continue
            if muted_sessions:
                if self._saved_system_vol is None:
                    self._saved_system_vol = ("pycaw_session", muted_sessions)
                self.signals.log_event.emit(
                    tr('[Streamer] Rocket League muted (%n audio session(s))', n=len(muted_sessions)))
            else:
                self.signals.log_event.emit(
                    tr('[Streamer] Rocket League was not found in the audio sessions.'))
            return
        except ImportError:
            self.signals.log_event.emit(
                tr('[Streamer] Install pycaw to control game audio.'))
        except Exception as e:
            self.signals.log_event.emit(tr('[Streamer] Could not mute Rocket League: {error}', error=e))

    def restore_system_audio(self):
        """Thread-safe wrapper — executes the restorer in a dedicated thread."""
        import threading
        threading.Thread(target=self._restore_system_audio_impl, daemon=True).start()

    def _restore_system_audio_impl(self):
        import sys as _sys
        if _sys.platform != "win32" or self._saved_system_vol is None:
            return
        try:
            method = self._saved_system_vol[0]
            if method == "pycaw_session":
                _, sessions = self._saved_system_vol
                for vol in sessions:
                    try: vol.SetMute(0, None)
                    except Exception: pass
            self._saved_system_vol = None
            self.signals.log_event.emit(tr('[Streamer] Rocket League audio restored.'))
        except Exception as e:
            self.signals.log_event.emit(tr('[Streamer] Could not restore audio: {error}', error=e))
