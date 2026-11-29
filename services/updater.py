from i18n import tr
import os
import sys
import time
import json
import urllib.request
import urllib.error
import threading
import subprocess
from config import BASE_DIR, SSL_CTX, SSL_CTX_NOVERIFY
from version import __version__

class UpdaterService:
    def __init__(self, config, signals):
        self.config = config
        self.signals = signals
        self._current_version = __version__.lstrip('v')
        self._check_thread = None
        self._download_thread = None

    def check_for_updates(self):
        """Launches the background update check."""
        repo = self.config.get("github_repo", "")
        if not repo:
            self.signals.log_event.emit(tr('[Updater] No GitHub repository configured for updates.'))
            return

        self._check_thread = threading.Thread(target=self._check_worker, args=(repo,), daemon=True)
        self._check_thread.start()

    def _check_worker(self, repo):
        url = f"https://api.github.com/repos/{repo}/releases/latest"
        headers = {"User-Agent": "BakkyTrack-Updater"}
        try:
            req = urllib.request.Request(url, headers=headers)
            ctx = SSL_CTX if SSL_CTX is not None else SSL_CTX_NOVERIFY
            with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            latest_tag = data.get("tag_name", "").lstrip('v')
            
            # Simplified version comparison
            if self._is_newer(latest_tag, self._current_version):
                assets = data.get("assets", [])
                setup_asset = None
                for asset in assets:
                    if asset.get("name", "").lower().startswith("setup_"):
                        setup_asset = asset
                        break
                
                if setup_asset:
                    download_url = setup_asset.get("browser_download_url")
                    notes = data.get("body", tr("Update available"))
                    self.signals.log_event.emit(tr('[Updater] Found version {version}.', version=latest_tag))
                    self.signals.update_available.emit(latest_tag, notes, download_url)
                else:
                    self.signals.log_event.emit(tr('[Updater] Version {version} has no installer.', version=latest_tag))
            else:
                self.signals.log_event.emit(tr('[Updater] The application is up to date.'))

        except Exception as e:
            self.signals.log_event.emit(tr('[Updater] Could not check for updates: {error}', error=e))

    def _is_newer(self, latest, current):
        """Compare two versions ex: '2.3.0' > '2.2.0'"""
        try:
            l_parts = [int(x) for x in latest.split('.')]
            c_parts = [int(x) for x in current.split('.')]
            # Pad with zeros if the lengths are different
            length = max(len(l_parts), len(c_parts))
            l_parts += [0] * (length - len(l_parts))
            c_parts += [0] * (length - len(c_parts))
            return l_parts > c_parts
        except Exception:
            return latest != current

    def download_update(self, download_url):
        """Launch the download of the update in the background."""
        if self._download_thread and self._download_thread.is_alive():
            return
        
        self._download_thread = threading.Thread(target=self._download_worker, args=(download_url,), daemon=True)
        self._download_thread.start()

    def _download_worker(self, url):
        try:
            headers = {"User-Agent": "BakkyTrack-Updater"}
            req = urllib.request.Request(url, headers=headers)
            ctx = SSL_CTX if SSL_CTX is not None else SSL_CTX_NOVERIFY
            
            # Determine the destination path
            # It is placed in %LOCALAPPDATA%/BakkyTrack/update/
            update_dir = os.path.join(os.environ.get('LOCALAPPDATA', BASE_DIR), "BakkyTrack", "update")
            os.makedirs(update_dir, exist_ok=True)
            dest_path = os.path.join(update_dir, "BakkyTrack_setup.exe")

            with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
                total_size = int(resp.getheader('Content-Length', 0))
                downloaded = 0
                chunk_size = 8192

                with open(dest_path, 'wb') as f:
                    while True:
                        chunk = resp.read(chunk_size)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total_size > 0:
                            percent = int((downloaded / total_size) * 100)
                            self.signals.update_download_progress.emit(percent)

            self.signals.log_event.emit(tr('[Updater] Download complete: {path}', path=dest_path))
            self.signals.update_downloaded.emit(dest_path)

        except Exception as e:
            self.signals.log_event.emit(tr('[Updater] Download failed: {error}', error=e))
            self.signals.update_error.emit(str(e))

    def apply_update_and_restart(self, new_exe_path):
        """
        Launches the Inno Setup setup in silent mode to install the update, then
        exits the application. Inno Setup manages the closure and reboot alone.
        """
        try:
            self.signals.log_event.emit(tr('[Updater] Starting the installer: {path}', path=new_exe_path))
            
            # --- FIX PYINSTALLER ---
            # Remove PyInstaller environment variables (_MEIPASS, _MEIPASS2).
            # Otherwise, the setup inherits these variables and transmits them to the new BakkyTrack.exe,
            # which will plant by searching for python311.dll in the old temp folder deleted.
            env = os.environ.copy()
            for k in list(env.keys()):
                if k.startswith("_MEI"):
                    env.pop(k, None)
            env.pop("TCL_LIBRARY", None)
            env.pop("TK_LIBRARY", None)

            subprocess.Popen(
                [new_exe_path, "/SILENT", "/SUPPRESSMSGBOXES"],
                env=env,
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            )

            # Leave the application to let the setup replace the files
            import PyQt6.QtWidgets
            import PyQt6.QtCore
            PyQt6.QtCore.QTimer.singleShot(500, PyQt6.QtWidgets.QApplication.instance().quit)
        except Exception as e:
            self.signals.log_event.emit(tr('[Updater] Could not apply the update: {error}', error=e))
            self.signals.update_error.emit(tr('Installation failed: {error}', error=e))