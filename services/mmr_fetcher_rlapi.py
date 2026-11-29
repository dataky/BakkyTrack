"""
services/mmr_fetcher_rlapi.py - MMR Recovery via BakkyTrack Render Server
Optimized: keep-alive connection, reduced timeout, singleton.
"""
from i18n import tr
import os
import sys
import json
import threading
import http.client
import urllib.parse
from typing import Dict, Optional, List

from config import PLAYLIST_ID_TO_KEY, PLAYLIST_KEY_TO_ID, RANKS
from signals import AppSignals

PLAYLIST_ID_MAP = PLAYLIST_ID_TO_KEY
RENDER_URL = "https://bakkytrack-server.onrender.com"
RENDER_HOST = urllib.parse.urlparse(RENDER_URL).netloc
RENDER_USE_HTTPS = urllib.parse.urlparse(RENDER_URL).scheme == "https"


class ConnectionPool:
    """Pool de connexions HTTP persistantes (keep-alive)."""
    
    def __init__(self, host: str, use_https: bool = True, max_connections: int = 4):
        self._host = host
        self._use_https = use_https
        self._lock = threading.Lock()
        self._connections: List[http.client.HTTPConnection] = []
        self._max_connections = max_connections
    
    def _create_connection(self) -> http.client.HTTPConnection:
        if self._use_https:
            conn = http.client.HTTPSConnection(self._host, timeout=8)
        else:
            conn = http.client.HTTPConnection(self._host, timeout=8)
        return conn
    
    def acquire(self) -> http.client.HTTPConnection:
        with self._lock:
            while self._connections:
                conn = self._connections.pop()
                if conn.sock is not None:   # socket still open → reusable
                    return conn
                try:
                    conn.close()
                except Exception:
                    pass
            return self._create_connection()
    
    def release(self, conn: http.client.HTTPConnection):
        with self._lock:
            if len(self._connections) < self._max_connections:
                self._connections.append(conn)
            else:
                try:
                    conn.close()
                except Exception:
                    pass


class RLAPIMmrFetcher:
    """
    Recovers the MMR via the Render server.
    Use a pool of persistent connections (keep-alive).
    No cache: every call will get the fresh data.
    """
    
    def __init__(self, config, signals: AppSignals):
        self.config = config
        self.signals = signals
        self._lock = threading.Lock()
        self._render_url = RENDER_URL
        self._timeout = 8  # seconds (reduced by 20 → 8)
        
        # Pool of persistent connections (shared between all instances)
        if not hasattr(RLAPIMmrFetcher, '_pool'):
            RLAPIMmrFetcher._pool = ConnectionPool(RENDER_HOST, RENDER_USE_HTTPS)
        self._pool = RLAPIMmrFetcher._pool

    def _headers(self, extra: Optional[Dict] = None) -> Dict:
        """Common headers, with X-API-Key if a key is configured."""
        headers = {
            "Accept": "application/json",
            "Connection": "keep-alive",
            "User-Agent": "BakkyTrack/1.0",
        }
        # An empty value in the user config falls on the embedded key
        from config import DEFAULT_CONFIG
        api_key = (self.config.get("render_api_key")
                   or DEFAULT_CONFIG.get("render_api_key") or "").strip()
        if api_key:
            headers["X-API-Key"] = api_key
        if extra:
            headers.update(extra)
        return headers

    def _api_call(self, epic_id: str) -> Optional[Dict]:
        """Call the Render server with a persistent connection (keep-alive).
        If the persistent connection fails (e.g., closed by the
        server), you automatically reset with a cool connection.
        """
        url = f"/mmr/{epic_id}"

        for attempt in range(2):  # max 2 tentatives
            conn = self._pool.acquire()
            conn_ok = True  # reset to zero each attempt
            try:
                conn.request("GET", url, headers=self._headers())
                resp = conn.getresponse()
                raw = resp.read().decode()
                data = json.loads(raw)

                if data.get("success"):
                    return data["mmr"]
                else:
                    # The service uses "error" and FastAPI uses "detail" (for example, an invalid API key).
                    err = data.get("error") or data.get("detail") or "inconnue"
                    self.signals.log_event.emit(tr('[Render] Request for {id} failed: {error}', id=epic_id, error=err))
                    return None
            except (http.client.HTTPException, ConnectionError, OSError) as e:
                # Close the suspect connection so it cannot return to the pool.
                conn_ok = False
                try: conn.close()
                except Exception: pass
                err_str = str(e).lower()
                if attempt == 0 and ("closed" in err_str or "reset" in err_str or "refused" in err_str):
                    self.signals.log_event.emit(
                        tr('[Render] Connection lost. Retrying…'))
                    continue
                self.signals.log_event.emit(tr('[Render] HTTP error for {id}: {error}', id=epic_id, error=e))
                return None
            except Exception as e:
                # Invalid response (JSON truncated, etc.): potentially
                # unsynchronized connection — do not reuse it
                conn_ok = False
                try: conn.close()
                except Exception: pass
                self.signals.log_event.emit(tr('[Render] Request for {id} failed: {error}', id=epic_id, error=e))
                return None
            finally:
                if conn_ok:
                    self._pool.release(conn)

        return None

    def _batch_api_call(self, epic_ids: List[str]) -> Dict:
        """Call the Render server for a MMR batch (with keep-alive)."""
        url = "/mmr/batch"
        body = json.dumps({"epic_ids": epic_ids}).encode()
        conn = self._pool.acquire()
        conn_ok = True
        try:
            conn.request("POST", url, body=body,
                         headers=self._headers({"Content-Type": "application/json"}))
            resp = conn.getresponse()
            raw = resp.read().decode()
            data = json.loads(raw)
            return data.get("results", {})
        except Exception as e:
            conn_ok = False
            try: conn.close()
            except Exception: pass
            self.signals.log_event.emit(tr('[Render] Batch request failed: {error}', error=e))
            return {}
        finally:
            if conn_ok:
                self._pool.release(conn)

    def fetch_sync(self, username: str, platform: str, user_id: Optional[str] = None) -> Dict[str, Dict]:
        """
        Recovers the MMR from a player.
        
        - username: pseudo ou Epic ID
        - platform: "epic" only supported
        - user_id: Epic ID (UUID 32 characters)
        """
        target_id = user_id or username
        if not target_id:
            raise Exception("No account ID provided")

        self.signals.log_event.emit(tr('[Render] Requesting MMR for {id}', id=target_id))
        data = self._api_call(target_id)
        
        if data is None:
            raise Exception(tr("Could not retrieve MMR from the Render server."))

        # Convert playlist keys to the numeric IDs BakkyTrack uses.
        result = {}
        for playlist_key, mmr_data in data.items():
            playlist_id = PLAYLIST_KEY_TO_ID.get(playlist_key)
            if playlist_id is not None:
                result[playlist_key] = mmr_data
        
        return result

    def fetch_players_batch_sync(self, epic_ids: List[str]) -> Dict[str, Dict]:
        """Recovers the MMR from multiple players in a single query."""
        if not epic_ids:
            return {}
        
        self.signals.log_event.emit(tr('[Render] Requesting MMR for %n player(s)', n=len(epic_ids)))
        results = self._batch_api_call(epic_ids)
        
        # Normalize data
        normalized = {}
        for epic_id, data in results.items():
            if data:
                normalized[epic_id] = data
        return normalized
