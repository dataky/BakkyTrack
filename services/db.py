import sqlite3
import os
import time
import threading
from config import BASE_DIR

class DatabaseService:
    """SQLite service with persistent connection (check_same_thread=False + lock)."""

    def __init__(self, db_path=None):
        db_dir = os.path.join(os.environ.get('LOCALAPPDATA', BASE_DIR), "BakkyTrack")
        os.makedirs(db_dir, exist_ok=True)
        self.db_path = db_path or os.path.join(db_dir, "historique.db")
        self._lock = threading.Lock()
        self._encounter_cache = {}
        self._encounter_cache_lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._init_db()

    def _init_db(self):
        with self._lock:
            c = self._conn.cursor()
            c.execute('''
                CREATE TABLE IF NOT EXISTS match_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL,
                    playlist TEXT,
                    result TEXT,
                    my_score INTEGER,
                    opp_score INTEGER,
                    mmr_start INTEGER,
                    mmr_end INTEGER,
                    mmr_change INTEGER
                )
            ''')
            c.execute('''
                CREATE TABLE IF NOT EXISTS player_encounters (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL,
                    player_name TEXT,
                    platform TEXT,
                    match_result TEXT,
                    team TEXT
                )
            ''')
            c.execute('CREATE INDEX IF NOT EXISTS idx_player_name ON player_encounters (player_name)')
            c.execute('CREATE INDEX IF NOT EXISTS idx_match_history_time ON match_history (timestamp DESC)')
            columns = {r[1] for r in c.execute('PRAGMA table_info(match_history)')}
            if 'match_guid' not in columns:
                c.execute('ALTER TABLE match_history ADD COLUMN match_guid TEXT')
            c.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_match_guid ON match_history (match_guid)')
            self._conn.commit()

    def add_match_report(self, report):
        """Saves results and encounters together, without depending on the MMR network."""
        names = []
        with self._lock, self._conn:
            cursor = self._conn.execute('''
                INSERT OR IGNORE INTO match_history
                (timestamp, playlist, result, my_score, opp_score, mmr_start, mmr_end, mmr_change, match_guid)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (report['ended_at'], report['playlist'], report['result'],
                  report['my_score'], report['opp_score'], report.get('mmr_start'),
                  None, None, report['report_id']))
            if cursor.rowcount == 0:
                return False
            for encounter in report.get('encounters', []):
                name, platform, role = encounter
                self._conn.execute('''
                    INSERT INTO player_encounters
                    (timestamp, player_name, platform, match_result, team)
                    VALUES (?, ?, ?, ?, ?)
                ''', (report['ended_at'], name, platform, report['result'], role))
                names.append(name)
        for name in names:
            self.invalidate_encounter_cache(name)
        return True

    def update_match_mmr(self, report_id, mmr_end, mmr_change):
        with self._lock, self._conn:
            self._conn.execute('''
                UPDATE match_history SET mmr_end = ?, mmr_change = ? WHERE match_guid = ?
            ''', (mmr_end, mmr_change, report_id))

    def get_cached_encounter_record(self, player_name):
        """Play memory alone, usable from a Qt paint/rebuild."""
        with self._encounter_cache_lock:
            return dict(self._encounter_cache.get(player_name, {}))

    def prefetch_encounters(self, player_names):
        names = list(dict.fromkeys(n for n in player_names if n))
        if not names:
            return
        records = {name: {'vs_wins': 0, 'vs_losses': 0, 'with_wins': 0, 'with_losses': 0}
                   for name in names}
        placeholders = ','.join('?' for _ in names)
        with self._lock:
            rows = self._conn.execute(f'''
                SELECT player_name, match_result, team, COUNT(*) FROM player_encounters
                WHERE player_name IN ({placeholders}) GROUP BY player_name, match_result, team
            ''', names).fetchall()
        for name, result, team, count in rows:
            if team in ('opponent', 'teammate') and result in ('win', 'loss'):
                key = ('vs_' if team == 'opponent' else 'with_') + ('wins' if result == 'win' else 'losses')
                records[name][key] = count
        with self._encounter_cache_lock:
            self._encounter_cache.update(records)

    def add_match(self, playlist: str, result: str, my_score: int, opp_score: int,
                  mmr_start: int, mmr_end: int, mmr_change: int):
        with self._lock:
            self._conn.execute('''
                INSERT INTO match_history (timestamp, playlist, result, my_score, opp_score, mmr_start, mmr_end, mmr_change)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (time.time(), playlist, result, my_score, opp_score, mmr_start, mmr_end, mmr_change))
            self._conn.commit()

    def get_history(self, limit=50):
        """Recent matches, or complete history if limit is None."""
        query = '''
                SELECT timestamp, playlist, result, my_score, opp_score, mmr_start, mmr_end, mmr_change
                FROM match_history
                ORDER BY timestamp DESC, id DESC
            '''
        params = ()
        if limit is not None:
            query += ' LIMIT ?'
            params = (max(0, int(limit)),)
        with self._lock:
            c = self._conn.execute(query, params)
            rows = c.fetchall()
        return [
            {
                "timestamp": r[0], "playlist": r[1], "result": r[2],
                "my_score": r[3], "opp_score": r[4],
                "mmr_start": r[5], "mmr_end": r[6], "mmr_change": r[7],
            }
            for r in rows
        ]

    def record_encounter(self, player_name: str, platform: str, match_result: str, team: str):
        try:
            with self._lock:
                self._conn.execute('''
                    INSERT INTO player_encounters (timestamp, player_name, platform, match_result, team)
                    VALUES (?, ?, ?, ?, ?)
                ''', (time.time(), player_name, platform, match_result, team))
                self._conn.commit()
            self.invalidate_encounter_cache(player_name)  # avoids obsolete cached data
        except Exception as e:
            print(f"[DB] Error recording encounter: {e}")

    def invalidate_encounter_cache(self, player_name: str):
        with self._encounter_cache_lock:
            self._encounter_cache.pop(player_name, None)

    def get_encounter_record(self, player_name: str) -> dict:
        with self._encounter_cache_lock:
            if player_name in self._encounter_cache:
                return self._encounter_cache[player_name]
        stats = {"vs_wins": 0, "vs_losses": 0, "with_wins": 0, "with_losses": 0}
        try:
            with self._lock:
                c = self._conn.execute(
                    '''SELECT match_result, team, COUNT(*)
                       FROM player_encounters WHERE player_name = ?
                       GROUP BY match_result, team''',
                    (player_name,))
                rows = c.fetchall()
            for res, team, count in rows:
                if team == "opponent":
                    if res == "win": stats["vs_wins"] += count
                    else: stats["vs_losses"] += count
                elif team == "teammate":
                    if res == "win": stats["with_wins"] += count
                    else: stats["with_losses"] += count
        except Exception as e:
            print(f"[DB] Error querying encounter: {e}")
        with self._encounter_cache_lock:
            self._encounter_cache[player_name] = stats
        return stats

    def close(self):
        """Release the base and its WAL journal when the app closes."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
