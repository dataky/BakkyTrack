"""services/mmr.py — MMRService : tracker.gg + fallback RLAPI (singleton RLAPI)."""
from i18n import message, tr
import os, time, json, threading, urllib.parse, urllib.request, urllib.error
from copy import deepcopy
from config import BASE_DIR, SSL_CTX, PLAYLIST_NAMES, PLAYLIST_ID_TO_KEY, RANKS, TRACKER_HEADERS, PLATFORM_SLUGS
from signals import AppSignals
from services.mmr_fetcher_rlapi import RLAPIMmrFetcher


class MMRService:
    _CACHE_DIR   = os.path.join(os.environ.get('LOCALAPPDATA', BASE_DIR), "BakkyTrack")
    _CACHE_PATH  = os.path.join(_CACHE_DIR, "mmr_cache.json")
    _MAX_RETRIES = 3
    _RETRY_WAIT  = 4
    _PEAK_FETCH_INTERVAL = 300

    _RANKS = RANKS
    _PLAYLIST_IDS = PLAYLIST_ID_TO_KEY
    _PLATFORM_SLUG = PLATFORM_SLUGS

    def __init__(self, config, signals: AppSignals):
        self.config            = config
        self.signals           = signals
        self.last_error = None
        self.selected_playlist = "3v3"
        self.all_mmr = {
            k: {"mmr": None, "mmr_start": None, "mmr_change": 0,
                "rank": "", "tier_id": 0, "div_id": 0, "peak_mmr": None}
            for k in PLAYLIST_NAMES
        }
        self._load_cache()
        # Recognised account in a previous session: avoids waiting
        # for a new detection in play to display the MMR on startup.
        self.detected_primary_id = self.config.get("last_detected_primary_id") or None
        self._last_player_name = self.config.get("last_detected_name", "") or ""
        self._last_player_primary_id = self.config.get("last_detected_primary_id", "") or ""
        self._fetch_lock = threading.Lock()
        self._peak_fetch_lock = threading.Lock()
        self._peak_refresh_timer = None
        self._first_peak_fetch_done = False
        # Connection to the detection signal with ID
        self.signals.player_detected_with_id.connect(self._on_player_detected)

    def _emit_error(self, text):
        self.last_error = text
        self.signals.mmr_error.emit(str(text))

    def _on_player_detected(self, name, team, primary_id):
        self.detected_primary_id = primary_id
        if name:
            self._last_player_name = name
        if primary_id:
            self._last_player_primary_id = primary_id
        self.signals.log_event.emit(tr('[MMR] In-game ID detected: {id}', id=primary_id))
        self._remember_account(name, primary_id)

    def _remember_account(self, name, primary_id):
        """Retains the recognized account for upcoming launches.

        Writes only if the value changes: this signal is issued to each party."""
        changed = False
        if name and self.config.get("last_detected_name") != name:
            self.config["last_detected_name"] = name
            changed = True
        if primary_id and self.config.get("last_detected_primary_id") != primary_id:
            self.config["last_detected_primary_id"] = primary_id
            changed = True
        if changed:
            self.config.save()
            self.signals.log_event.emit(tr('[MMR] Account remembered: {name}', name=name))

    def forget_account(self):
        """Forget the stored account (change account button).

        Also delete the hand-held nickname and the MMR cached, otherwise
        the old account would remain on display until the next game."""
        self.config["last_detected_name"] = ""
        self.config["last_detected_primary_id"] = ""
        self.config["username"] = ""
        self.config.save()
        self.detected_primary_id = None
        self._last_player_name = ""
        self._last_player_primary_id = ""
        self._first_peak_fetch_done = False
        for d in self.all_mmr.values():
            d.update({"mmr": None, "mmr_start": None, "mmr_change": 0,
                      "rank": "", "tier_id": 0, "div_id": 0, "peak_mmr": None})
        self._save_cache()
        self.signals.mmr_updated.emit()
        self.signals.log_event.emit(tr('[MMR] Account forgotten. Join a match to detect a new one.'))

    def _tier_id(self, rank_name: str) -> int:
        try: return self._RANKS.index(rank_name)
        except ValueError: return 0

    def _div_id(self, div_name: str) -> int:
        return {"Division I": 1, "Division II": 2,
                "Division III": 3, "Division IV": 4}.get(div_name, 0)

    def _load_cache(self):
        try:
            with open(self._CACHE_PATH, encoding="utf-8") as f:
                data = json.load(f)
            for k in PLAYLIST_NAMES:
                if k in data:
                    cached_mmr = data[k].get("mmr")
                    self.all_mmr[k]["mmr"]       = cached_mmr
                    self.all_mmr[k]["mmr_start"] = cached_mmr
                    self.all_mmr[k]["rank"]      = data[k].get("rank", "")
                    self.all_mmr[k]["tier_id"]   = data[k].get("tier_id", 0)
                    self.all_mmr[k]["div_id"]    = data[k].get("div_id", 0)
                    peak = data[k].get("peak_mmr")
                    if peak:
                        self.all_mmr[k]["peak_mmr"] = peak
        except Exception:
            pass

    def _save_cache(self):
        try:
            os.makedirs(self._CACHE_DIR, exist_ok=True)
            data = {
                k: {"mmr": v["mmr"], "rank": v.get("rank", ""),
                    "tier_id": v.get("tier_id", 0), "div_id": v.get("div_id", 0),
                    **({"peak_mmr": v["peak_mmr"]} if v.get("peak_mmr") else {})}
                for k, v in self.all_mmr.items()
                if v["mmr"] is not None or v.get("peak_mmr") is not None
            }
            with open(self._CACHE_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def reset_deltas(self):
        for d in self.all_mmr.values():
            d["mmr_start"] = d["mmr"]
            d["mmr_change"] = 0

    _TRACKER_COOLDOWN_S = 300
    _last_tracker_fetch_time = 0.0

    def fetch_async(self, player_name="", player_primary_id="", force=False):
        preferred = self.config.get("mmr_source", "rlapi")

        if player_name:
            self._last_player_name = player_name
        if player_primary_id:
            self._last_player_primary_id = player_primary_id

        # Detect if you have a valid username to recover the Peak
        platform = self.config["platform"].lower()
        slug = self._PLATFORM_SLUG.get(platform, "epic")
        username = ""
        eff_id = player_primary_id or self.detected_primary_id or self._last_player_primary_id or ""
        if slug == "steam":
            if eff_id.startswith("Steam|"):
                parts = eff_id.split("|")
                username = parts[1] if len(parts) >= 2 else ""
        if not username:
            username = self.config["username"] or player_name or self._last_player_name or ""

        if username and not self._first_peak_fetch_done:
            self.fetch_peak_async(username, eff_id, force=True)
            self._first_peak_fetch_done = True

        if preferred != "rlapi":
            # Cooldown only for tracker.gg (does not miss limits)
            now = time.time()
            if not force:
                elapsed = now - MMRService._last_tracker_fetch_time
                remaining = self._TRACKER_COOLDOWN_S - elapsed
                if remaining > 0:
                    mins = int(remaining // 60)
                    secs = int(remaining % 60)
                    self.signals.log_event.emit(
                        tr('[MMR] Next tracker.gg request in {minutes}m {seconds}s.', minutes=mins, seconds=secs))
                    return
            MMRService._last_tracker_fetch_time = now

        threading.Thread(target=self._fetch_worker,
                         args=(preferred, player_name, player_primary_id, force),
                         daemon=True).start()

    def _fetch_worker(self, preferred, player_name, player_primary_id, force):
        # The lock is held during ALL the fetish (and not only during the
        # thread launch): two fetishes can no longer run in parallel.
        if not self._fetch_lock.acquire(blocking=False):
            self.signals.log_event.emit(tr('[MMR] A request is already in progress.'))
            return
        try:
            fetch_started_at = time.time()
            if preferred == "rlapi":
                fetched = self._fetch_with_rlapi(player_name, player_primary_id, force)
            else:
                fetched = self._fetch_tracker(player_name, player_primary_id)
            # Only freshly recovered rows can be used to confirm an
            # end of the match: Peaks and cache display are not.
            if fetched is not None:
                fetched_primary_id, fetched_playlists = fetched
                self.signals.own_mmr_fetched.emit({
                    "playlists": deepcopy(fetched_playlists),
                    "fetch_started_at": fetch_started_at,
                    "fetched_at": time.time(),
                    "primary_id": fetched_primary_id,
                })
        finally:
            self._fetch_lock.release()

    def _get_rlapi_fetcher(self) -> RLAPIMmrFetcher:
        """Returns a singleton instance of RLAPIMmrFetcher."""
        if not hasattr(self, '_rlapi_fetcher') or self._rlapi_fetcher is None:
            self._rlapi_fetcher = RLAPIMmrFetcher(self.config, self.signals)
        return self._rlapi_fetcher

    def fetch_peak_async(self, player_name="", player_primary_id="", force=False):
        if not self._peak_fetch_lock.acquire(blocking=False):
            self.signals.log_event.emit(tr('[MMR] A peak MMR request is already in progress.'))
            return

        def _worker():
            try:
                self._fetch_peak_tracker(player_name, player_primary_id, force)
            finally:
                self._peak_fetch_lock.release()

        threading.Thread(target=_worker, daemon=True).start()

    def _schedule_peak_refresh(self):
        if self._peak_refresh_timer is not None:
            try:
                self._peak_refresh_timer.cancel()
            except Exception:
                pass
        self._peak_refresh_timer = threading.Timer(self._PEAK_FETCH_INTERVAL, self.fetch_peak_async)
        self._peak_refresh_timer.daemon = True
        self._peak_refresh_timer.start()

    def _fetch_peak_tracker(self, player_name="", player_primary_id="", force=False):
        platform = self.config["platform"].lower()
        slug = self._PLATFORM_SLUG.get(platform, "epic")
        
        effective_primary_id = player_primary_id or self.detected_primary_id or self._last_player_primary_id or ""
        effective_player_name = player_name or self._last_player_name or ""

        if slug == "steam":
            if effective_primary_id.startswith("Steam|"):
                parts = effective_primary_id.split("|")
                username = parts[1] if len(parts) >= 2 else ""
            else:
                username = self.config["username"] or effective_player_name
            encoded = username
        else:
            username = self.config["username"] or effective_player_name
            encoded = urllib.parse.quote(username, safe="")
        if not username:
            self._schedule_peak_refresh()
            return

        url = (f"https://api.tracker.gg/api/v2/rocket-league/standard/profile"
               f"/{slug}/{encoded}")
        for attempt in range(1, self._MAX_RETRIES + 1):
            try:
                req = urllib.request.Request(url, headers=TRACKER_HEADERS)
                self.signals.log_event.emit(
                    tr('[MMR] Peak MMR request {attempt}/{limit} for {name} ({platform})…', attempt=attempt, limit=self._MAX_RETRIES, name=username, platform=slug))
                try:
                    with urllib.request.urlopen(req, context=SSL_CTX, timeout=10) as resp:
                        raw = resp.read().decode("utf-8")
                except Exception:
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        raw = resp.read().decode("utf-8")
                data = json.loads(raw)
                if not isinstance(data.get("data"), dict):
                    raise ValueError(tr("tracker.gg returned no profile data."))

                updated = False
                for seg in data["data"].get("segments", []):
                    if seg.get("type") != "peak-rating":
                        continue
                    pid_val = seg.get("attributes", {}).get("playlistId")
                    pl_key = self._PLAYLIST_IDS.get(int(pid_val)) if pid_val is not None else None
                    peak_val = seg.get("stats", {}).get("peakRating", {}).get("value")
                    if pl_key and peak_val:
                        self.all_mmr[pl_key]["peak_mmr"] = int(peak_val)
                        updated = True

                if updated:
                    self._save_cache()
                    self.signals.mmr_updated.emit()
                    self.signals.log_event.emit(tr('✓ Rocket League Tracker peak updated'))
                else:
                    self.signals.log_event.emit(tr('[MMR] No peak MMR found.'))
                self._schedule_peak_refresh()
                return
            except Exception as e:
                self.signals.log_event.emit(
                    tr('[MMR] Peak MMR request {attempt} failed: {error}', attempt=attempt, error=str(e)[:60]))
                if attempt < self._MAX_RETRIES:
                    time.sleep(self._RETRY_WAIT * attempt)
                    continue
                self._emit_error(message("Peak MMR request failed after {count} attempts: {error}",
                                         count=self._MAX_RETRIES, error=str(e)[:55]))
                self._schedule_peak_refresh()
                return

    def _fetch_with_rlapi(self, player_name="", player_primary_id="", force=False):
        effective_primary_id = (self.detected_primary_id or player_primary_id
                                or self._last_player_primary_id or "")
        platform = self.config["platform"].lower()
        username = self.config["username"] or player_name or self._last_player_name

        epic_id = None
        if effective_primary_id and effective_primary_id.startswith("Epic|"):
            parts = effective_primary_id.split("|")
            if len(parts) >= 2:
                epic_id = parts[1]
                self.signals.log_event.emit(tr('[RLAPI] Using the detected Epic ID: {id}', id=epic_id))
        elif effective_primary_id and effective_primary_id.startswith("Steam|"):
            self.signals.log_event.emit(tr('[RLAPI] Steam PrimaryId detected. Trying tracker.gg.'))
            return self._fetch_tracker(player_name, effective_primary_id)

        if not epic_id and not username:
            self.signals.log_event.emit(tr('[RLAPI] Username or ID required.'))
            return

        self.signals.log_event.emit(tr('[RLAPI] Requesting MMR…'))
        fetcher = self._get_rlapi_fetcher()  # singleton reused
        try:
            if epic_id:
                data = fetcher.fetch_sync(username, platform, user_id=epic_id)
            else:
                data = fetcher.fetch_sync(username, platform)
        except Exception as e:
            self.signals.log_event.emit(tr('[RLAPI] Request failed: {error}. Trying tracker.gg.', error=str(e)[:80]))
            return self._fetch_tracker(player_name, effective_primary_id)

        fetched_playlists = {}
        for playlist_key, values in data.items():
            if playlist_key in self.all_mmr:
                d = self.all_mmr[playlist_key]
                d["mmr"] = values["mmr"]
                if d["mmr_start"] is None:
                    d["mmr_start"] = values["mmr"]
                d["mmr_change"] = d["mmr"] - (d["mmr_start"] or d["mmr"])
                d["rank"] = values["rank"]
                d["tier_id"] = values["tier_id"]
                d["div_id"] = values["div_id"]
                fetched_playlists[playlist_key] = deepcopy(d)
        if not fetched_playlists:
            self.signals.log_event.emit(tr('[RLAPI] No ranks retrieved for your account.'))
            return
        self._save_cache()
        self.signals.mmr_updated.emit()
        self.signals.log_event.emit(tr('✓ MMR and ranks updated (official RLAPI)'))
        return effective_primary_id, fetched_playlists

    def _fetch_tracker(self, player_name="", player_primary_id=""):
        """Update rows, then return ID and retrieved playlists."""
        platform = self.config["platform"].lower()
        slug     = self._PLATFORM_SLUG.get(platform, "epic")
        effective_primary_id = (player_primary_id or self.detected_primary_id
                                or self._last_player_primary_id or "")
        if slug == "steam":
            if effective_primary_id.startswith("Steam|"):
                parts = effective_primary_id.split("|")
                username = parts[1] if len(parts) >= 2 else ""
            else:
                username = self.config["username"] or player_name or self._last_player_name
            encoded = username
        else:
            username = self.config["username"] or player_name or self._last_player_name
            encoded = urllib.parse.quote(username, safe="")
        if not username:
            return
        # A configured pseudo may target an account other than the one detected.
        # Link the snapshot to this ID only if the request is for this account.
        fetched_primary_id = ""
        expected_prefix = {"steam": "Steam|", "epic": "Epic|", "psn": "PS4|",
                           "xbl": "XboxOne|", "switch": "Switch|"}.get(slug, "")
        if expected_prefix and effective_primary_id.startswith(expected_prefix):
            known_username = (effective_primary_id.split("|")[1] if slug == "steam"
                              else player_name or self._last_player_name)
            if str(username).strip().casefold() == str(known_username).strip().casefold():
                fetched_primary_id = effective_primary_id
        url = (f"https://api.tracker.gg/api/v2/rocket-league/standard/profile"
               f"/{slug}/{encoded}")
        for attempt in range(1, self._MAX_RETRIES + 1):
            try:
                req = urllib.request.Request(url, headers=TRACKER_HEADERS)
                self.signals.log_event.emit(
                    tr('[MMR] Request {attempt}/{limit} for {name} ({platform})…', attempt=attempt, limit=self._MAX_RETRIES, name=username, platform=slug))
                try:
                    with urllib.request.urlopen(req, context=SSL_CTX, timeout=10) as resp:
                        raw = resp.read().decode("utf-8")
                except Exception:
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        raw = resp.read().decode("utf-8")
                data = json.loads(raw)
                if not isinstance(data.get("data"), dict):
                    raise ValueError(tr("tracker.gg returned no profile data."))
                fetched_playlists = {}
                for seg in data["data"].get("segments", []):
                    if seg.get("type") != "playlist":
                        continue
                    pid    = seg.get("attributes", {}).get("playlistId")
                    pl_key = self._PLAYLIST_IDS.get(int(pid)) if pid is not None else None
                    if pl_key is None:
                        continue
                    s          = seg.get("stats", {})
                    tier_name  = ("Casual" if pl_key == "casual" else
                                  s.get("tier", {}).get("metadata", {}).get("name", "Unranked"))
                    div_str    = s.get("division",  {}).get("metadata", {}).get("name", "")
                    mmr_val    = s.get("rating",    {}).get("value", 0)
                    tier_id    = 0 if pl_key == "casual" else self._tier_id(tier_name)
                    div_id     = 0 if pl_key == "casual" else self._div_id(div_str)
                    mmr        = int(mmr_val) if mmr_val else 0
                    d = self.all_mmr[pl_key]
                    d["mmr_start"]  = mmr if d["mmr_start"] is None else d["mmr_start"]
                    d["mmr_change"] = mmr - d["mmr_start"]
                    d["mmr"]        = mmr
                    d["rank"]       = tier_name
                    d["tier_id"]    = tier_id
                    d["div_id"]     = div_id
                    div_txt = f" {div_str}" if div_str else ""
                    self.signals.log_event.emit(
                        f"[{pl_key}] {tier_name}{div_txt} — MMR: {mmr}")
                    fetched_playlists[pl_key] = deepcopy(d)
                if not fetched_playlists:
                    raise ValueError(tr("The profile contains no ranked playlists."))
                self._save_cache()
                self.signals.mmr_updated.emit()
                self.signals.log_event.emit(tr('✓ MMR and ranks updated (tracker.gg)'))
                return fetched_primary_id, fetched_playlists
            except Exception as e:
                self.signals.log_event.emit(
                    tr('[MMR] Request {attempt} failed: {error}', attempt=attempt, error=str(e)[:60]))
                if attempt < self._MAX_RETRIES:
                    time.sleep(self._RETRY_WAIT * attempt)
                else:
                    self._emit_error(message("Request failed after {count} attempts: {error}",
                                             count=self._MAX_RETRIES, error=str(e)[:55]))
