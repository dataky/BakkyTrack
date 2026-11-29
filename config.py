"""config.py — Constants, Config, paths, context SSL, shared helpers."""
import os, sys, json, ssl as _ssl, threading

# ── Chemins ──────────────────────────────────────────────────────────────
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

_CONFIG_DIR    = os.path.join(os.environ.get('LOCALAPPDATA', BASE_DIR), "BakkyTrack")
CONFIG_PATH    = os.path.join(_CONFIG_DIR, "config.json")
CONFIG_TEMPLATE = os.path.join(BASE_DIR, "config.json")
OVERLAY_PORT = 49124
REFRESH_MS   = 2000

PLAYLIST_NAMES = {
    "casual": "Casual",
    "1v1": "Ranked Duel 1v1",
    "2v2": "Ranked Doubles 2v2",
    "3v3": "Ranked Standard 3v3",
    "4v4": "Ranked Quads 4v4",
    "hoops": "Hoops",
    "rumble": "Rumble",
    "dropshot": "Dropshot",
    "snowday": "Snow Day",
}
PLAYLIST_ID_TO_KEY = {
    0: "casual", 10: "1v1", 11: "2v2", 13: "3v3", 61: "4v4",
    27: "hoops", 28: "rumble", 29: "dropshot", 30: "snowday",
}
PLAYLIST_KEY_TO_ID = {key: pid for pid, key in PLAYLIST_ID_TO_KEY.items()}

# ── Ranks Rocket League (single source — imported by mmr.py, sound.py) ────
RANKS = [
    "Unranked",
    "Bronze I", "Bronze II", "Bronze III",
    "Silver I", "Silver II", "Silver III",
    "Gold I", "Gold II", "Gold III",
    "Platinum I", "Platinum II", "Platinum III",
    "Diamond I", "Diamond II", "Diamond III",
    "Champion I", "Champion II", "Champion III",
    "Grand Champion I", "Grand Champion II", "Grand Champion III",
    "Supersonic Legend",
]

# ── Headers HTTP tracker.gg (source unique) ───────────────────────────────
TRACKER_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/124.0.0.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://rocketleague.tracker.network/",
    "Origin": "https://rocketleague.tracker.network",
    "Connection": "keep-alive",
    "sec-fetch-site": "same-site",
    "sec-fetch-mode": "cors",
    "sec-fetch-dest": "empty",
}

# ── Mapping plateforme ↔ slug tracker.gg ──────────────────────────────────
PLATFORM_SLUGS = {
    "epic": "epic", "steam": "steam",
    "ps4": "psn", "xbox": "xbl", "switch": "switch",
}

# ── Prefixes PrimaryId → platform ───────────────────────────────────────
_PLAT_PREFIX_MAP = {
    "Steam|": "steam", "Epic|": "epic", "PS4|": "ps4",
    "XboxOne|": "xbox", "Switch|": "switch",
}


def platform_from_id(primary_id: str) -> str:
    """Deducts the platform from a PrimaryId (ex: 'Steam|123' → 'steam')."""
    for prefix, plat in _PLAT_PREFIX_MAP.items():
        if primary_id.startswith(prefix):
            return plat
    return "epic"


def id_from_primary_id(primary_id: str) -> str:
    """Extract the user ID from a PrimaryId (ex: 'Steam|123' → '123')."""
    parts = primary_id.split("|")
    return parts[1] if len(parts) >= 2 else primary_id

# ── SSL context — use bundled certifi when available (PyInstaller) ───────
try:
    import certifi as _certifi
    SSL_CTX = _ssl.create_default_context(cafile=_certifi.where())
except Exception:
    try:
        SSL_CTX = _ssl.create_default_context()
    except Exception:
        SSL_CTX = None

SSL_CTX_NOVERIFY = _ssl.create_default_context()
SSL_CTX_NOVERIFY.check_hostname = False
SSL_CTX_NOVERIFY.verify_mode    = _ssl.CERT_NONE

# ── Default icon (base64) ────────────────────────────────────────────
DEFAULT_ICON_B64 = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAB4ElEQVR4nO2bXVLDMAyEVYZzwDXhBHBNuEh5asd47FiKtdIm8ffYyY92tbYzaSyyuDa3yJu9fdzvmuN+v29hdUFvpBU8AmmI+4W9RPfwNsPtYmjhNV5GTF8kWnjNrBEvMydni/eoYbd7XuJ/vsbHvH+Oj9mbhFfrCQxdb/Goy2qEaQh4i/fqfom1RrUBrJ1vYalVZQBCvKb7M2hrnloF0Fjjv4ehAUeKfo2m9k0DUOLR8S8ZaegakN15z/hvaaGeAyJoGoDsPmLt19DTtBJQ/5DdfSQtbXQJiFj7S+gMiOafAWeO/4NaI1UCouMvEmQAS/dbUCUgg6cBZ3r0HVFqNb8Ss6KNf9YT4mGGACohhzEABdQAr9kfOT/QJwA9OcIMYF77S6gTELE0wpbBUfGjhEQ9F6QkgGl4PA2I/CxlBLr7pVbqOSACOgNO/0Zoa/ynvw9gmgdQ1BpphkBG90VIDMgSL9IwADkMstf/lrb0BGR2X6RjQNRkGCm+pyksAdnx79E1AJ0Chu6LDBKAMoFFvIhiCBz54UhTe/g/Q9mzfo3KgCOmQFuzOgEeJkR131KraQjMmMAoXiTgc/nH+I98y2Nh9yRouSGreJG1ZWZtmlrb5jwvVnPJjZNbMG6dXVydP/yruvfRgdsmAAAAAElFTkSuQmCC"

DEFAULT_CONFIG = {
    "platform":           "epic",
    "username":           "",
    "statsapi_port":      49123,
    "overlay_mode":       "compact",
    "mmr_display_mode":   "both",
    "auto_skip_replay":   False,
    "auto_queue":         False,
    "auto_freeplay":      False,
    "skip_replay_key":    "key:k",
    "skip_replay_delay":  3.55,
    "queue_key":          "key:m",
    "queue_delay":        2.0,
    "freeplay_key":       "key:l",
    "freeplay_delay":     3.0,
    "players_overlay_key": "key:f7",
    "developer_accounts": "",
    "sound_developer_detected": True,
    "snd_file_developer_detected": "",
    "sound_goal_scored":   False,
    "sound_goal_conceded": False,
    "sound_crossbar":      False,
    "sound_demo_me":       False,
    "sound_demo_opponent": False,
    "sound_epic_save":     False,
    "sound_save":          False,
    "snd_file_goal_scored":   "",
    "snd_file_goal_conceded": "",
    "snd_file_crossbar":      "",
    "snd_file_demo_me":       "",
    "snd_file_demo_opponent": "",
    "snd_file_epic_save":     "",
    "snd_file_save":          "",
    "result_overlay_enabled": True,
    "result_overlay_theme":   "auto",
    "overlay_hotkey_type":           "key",
    "overlay_hotkey_key":            "key:tab",
    "overlay_hotkey_controller_btn": 0,
    "tab_rank_mode":                 "2v2",
    "tab_show_peak":                 True,
    "controller_overlay_enabled":    False,
    "controller_overlay_mode":       "with_bg",
    "controller_overlay_type":       "auto",
    "controller_overlay_width":      350,
    "streamer_mode":                 False,
    "streamer_mute_audio":           True,
    "auto_gg":                       False,
    "auto_gg_key":                   "key:t",
    "auto_gg_text":                  "gg",
    "auto_gg_delay":                 4.0,
    "obs_capture_mode":              False,
    "overlay_always_on_top":         True,   # pin : overlays toujours au premier plan
    "obs_ws_enabled":                False,
    "obs_ws_host":                   "localhost",
    "obs_ws_port":                   4455,
    "obs_ws_password":               "",
    "obs_scene_ingame":              "In-Game",
    "obs_scene_outgame":             "Lobby",
    "webhook_enabled":               False,
    "webhook_url":                   "",
    "ball_speed_decimals":           2,
    "ball_overlay_active":           False,
    "ball_overlay_font_size":        28,
    "pos_ball_overlay":              [],
    "smurf_detection_enabled":       True,
    "mmr_source":                    "rlapi",
    # API key of the Render server (header X-API-Key). Must match the
    # API_KEY environment variable of the server. Empty = no authentication.
    "render_api_key":                "vQUOCg9hDRci0dpE6VfHZgI2HhkTgDZfhyrw_zKD2Gs",
    "bot_refresh_token": "",
    "bot_account_id": "",
    "bot_account_name": "",
    "github_repo": "dataky/BakkyTrack",
    # ── Interface ────────────────────────────────────────────────────────
    "ui_theme":         "light",    # "dark" | "light"
    "ui_language":      "system",   # "system" | "en" | "de" | "fr"
    "titlebar_handle":  "@Dataky_",
    "launch_at_startup": False,
    # Installation folder for Rocket League. Empty = automatic detection
    # (Steam libraries, Epic manifests, the running game, or a drive scan).
    "rl_install_path":  "",
    # Account automatically recognized in play, reused at the next boot.
    # Deleted by the "Change Account" button.
    "last_detected_name":       "",
    "last_detected_primary_id": "",
}


class Config:
    """Load settings and persist changes to the user's configuration file."""
    
    _AUTOSAVE_DELAY = 2.0  # seconds
    # Sensitive keys that MUST be saved immediately.
    # Keep keys edited by textChanged out of this set to avoid writes per keystroke.
    _IMMEDIATE_SAVE_KEYS = set()

    def __init__(self):
        self._d = dict(DEFAULT_CONFIG)
        self._save_timer = None
        self._load()

    @staticmethod
    def _safe_print(msg: str):
        """Print safely when stdout is absent or cannot encode the text."""
        try:
            print(msg)
        except Exception:
            pass

    def _load(self):
        """Load the config from %LOCALAPPDATA%\\BakkyTrack\\config.json (or fallback from Program Files)."""
        loaded = None
        try:
            # A config saved by Notepad or PowerShell can contain a UTF-8 BOM.
            # Accept it so a valid config does not fall back to the defaults.
            with open(CONFIG_PATH, encoding="utf-8-sig") as f:
                loaded = json.load(f)
        except FileNotFoundError:
            pass
        except json.JSONDecodeError as e:
            self._safe_print(f"[Config] JSON error: {e}")
        except Exception as e:
            self._safe_print(f"[Config] Could not load settings: {e}")

        # Keep logging outside the loading try block so console errors cannot
        # trigger the template fallback and overwrite settings.
        if loaded is not None:
            self._d.update(loaded)
            self._safe_print(f"[Config] Loaded from {CONFIG_PATH}")
            if self._d.get("bot_account_name"):
                self._safe_print(f"[Config] Loaded bot account: {self._d['bot_account_name']}")
            return

        # Fallback: loading from the installed template (Program Files)
        try:
            with open(CONFIG_TEMPLATE, encoding="utf-8-sig") as f:
                loaded = json.load(f)
            self._d.update(loaded)
            self._safe_print(f"[Config] Loaded from the template at {CONFIG_TEMPLATE}")
            # Save a local copy for the next startup.
            self.save()
        except Exception:
            self._safe_print("[Config] Using default settings")

    def save(self, force=False) -> bool:
        """
        Instantly save config to disk in %LOCALAPPDATA%.
        
        Args:
            force: If True, do not wait for auto-save delay
        """
        # Cancel any pending auto-save since we're saving now
        if self._save_timer is not None:
            self._save_timer.cancel()
            self._save_timer = None
        try:
            os.makedirs(_CONFIG_DIR, exist_ok=True)
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self._d, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self._safe_print(f"[Config] Could not save settings: {e}")
            return False
        if self._d.get("bot_account_name"):
            self._safe_print(f"[Config] Saved bot account '{self._d['bot_account_name']}'")
        else:
            self._safe_print("[Config] Saved")
        return True

    def _schedule_save(self, key=None):
        """
        Self-save schedule with delay.
        Sensitive keys (bot_*) are saved immediately.
        """
        # If this is a sensitive key, save IMMEDIATELY
        if key in self._IMMEDIATE_SAVE_KEYS:
            self.save()
            return
        
        # Otherwise, use the auto-save delay
        if self._save_timer is not None:
            self._save_timer.cancel()
        self._save_timer = threading.Timer(self._AUTOSAVE_DELAY, self.save)
        self._save_timer.daemon = True
        self._save_timer.start()

    def __getitem__(self, k):
        return self._d[k]
    
    def __setitem__(self, k, v):
        """Set with sensitive key detection."""
        self._d[k] = v
        self._schedule_save(key=k)
    
    def get(self, k, d=None):
        return self._d.get(k, d)
    
    def update(self, other_dict):
        """Update the config from a dictionary."""
        self._d.update(other_dict)
        self.save()  # Immediate backup after update
