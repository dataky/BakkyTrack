from PyQt6.QtCore import QObject, pyqtSignal

class AppSignals(QObject):
    """Application-wide signals."""
    log_event = pyqtSignal(str)
    status_changed = pyqtSignal(str, object)  # (state, translatable message)
    mmr_updated = pyqtSignal()
    mmr_error = pyqtSignal(str)
    match_result = pyqtSignal(str)  # 'win', 'loss', 'reset', '__auto__win', ...
    match_completed = pyqtSignal(dict)  # result and snapshot before destruction of the game
    own_mmr_fetched = pyqtSignal(dict)  # real account refreshment, excluding peak/joueurs
    history_updated = pyqtSignal(object, str)  # lines, possible error
    encounters_updated = pyqtSignal()
    player_detected = pyqtSignal(str, int)  # (name, team)
    player_detected_with_id = pyqtSignal(str, int, str)  # (name, team, primary_id) <-- NEW
    players_updated = pyqtSignal(list)
    ball_speed_updated = pyqtSignal(float)
    game_phase_changed = pyqtSignal(str)  # 'lobby', 'ingame'
    trigger_sound = pyqtSignal(str)      # 'goal_scored', 'demo_me', ...
    press_key_sig = pyqtSignal(str, float)  # (key_name, delay)
    toggle_players_overlay = pyqtSignal()
    overlay_hold_changed = pyqtSignal(bool)
    api_restart_required = pyqtSignal()
    
    # Updater signals
    update_available = pyqtSignal(str, str, str)  # (version, release_notes, download_url)
    update_download_progress = pyqtSignal(int)    # pourcentage (0-100)
    update_downloaded = pyqtSignal(str)           # (downloaded file path)
    update_error = pyqtSignal(str)                # (message_erreur)
