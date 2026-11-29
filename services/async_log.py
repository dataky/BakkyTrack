"""Bounded, asynchronous UTF-8 logging for the GUI and service threads."""
import queue
import threading
import time


class AsyncTeeLogger:
    """A stream whose callers never wait for disk or console I/O.

    ``flush()`` requests a flush without waiting. ``close()`` drains the queue
    at normal process exit, with a timeout in case a device stays blocked.
    A slow writer can only retain ``capacity`` messages of ``max_chars`` each.
    """

    encoding = "utf-8"
    errors = "backslashreplace"

    def __init__(self, log_path, stdout=None, *, capacity=1024,
                 max_chars=16384, flush_interval=1.0, close_timeout=2.0):
        self._log_path = log_path
        self._stdout = stdout
        self._queue = queue.Queue(maxsize=max(1, int(capacity)))
        self._max_chars = max(1, int(max_chars))
        self._flush_interval = max(0.01, float(flush_interval))
        self._close_timeout = max(0.0, float(close_timeout))
        self._state_lock = threading.Lock()
        self._stop = threading.Event()
        self._flush_requested = threading.Event()
        self._closed = False
        self._dropped_messages = 0
        self._dropped_chars = 0
        self._thread = threading.Thread(
            target=self._run, name="BakkyLogWriter", daemon=True)
        self._thread.start()

    @property
    def closed(self):
        return self._closed

    def write(self, text):
        if not isinstance(text, str):
            raise TypeError("write() argument must be str")
        size = len(text)
        if not text:
            return 0
        # Neither lock is ever held during I/O by the writer thread.
        with self._state_lock:
            if self._closed:
                return size
            entry = text[:self._max_chars]
            try:
                self._queue.put_nowait(entry)
            except queue.Full:
                self._dropped_messages += 1
                self._dropped_chars += size
            else:
                if size > self._max_chars:
                    self._dropped_messages += 1
                    self._dropped_chars += size - self._max_chars
        return size

    def flush(self):
        """Request a flush; safe for ``print(..., flush=True)`` on the GUI."""
        self._flush_requested.set()

    def close(self, timeout=None):
        """Drain accepted messages at shutdown; return whether it finished."""
        with self._state_lock:
            self._closed = True
            self._stop.set()
        self._flush_requested.set()
        if threading.current_thread() is self._thread:
            return False
        self._thread.join(self._close_timeout if timeout is None else max(0.0, timeout))
        return not self._thread.is_alive()

    def isatty(self):
        return False

    def writable(self):
        return not self._closed

    def _take_dropped(self):
        with self._state_lock:
            count, chars = self._dropped_messages, self._dropped_chars
            self._dropped_messages = self._dropped_chars = 0
        if count:
            return (f"\n[Logger] Queue full or message too long: "
                    f"{count} write(s) lost or truncated, "
                    f"{chars} character(s).\n")
        return ""

    def _write_console(self, text):
        if self._stdout is None:
            return
        try:
            self._stdout.write(text)
        except UnicodeEncodeError:
            # The file keeps the original Unicode; older Windows consoles
            # receive an escaped form of the unsupported characters.
            try:
                encoding = getattr(self._stdout, "encoding", None) or "ascii"
                self._stdout.write(text.encode(encoding, "backslashreplace").decode(encoding))
            except Exception:
                self._stdout = None
        except Exception:
            self._stdout = None

    def _run(self):
        log_file = None
        try:
            try:
                log_file = open(self._log_path, "w", encoding="utf-8")
            except Exception as exc:
                self._write_console(f"[Logger] Log file unavailable: {exc}\n")
            last_flush = time.monotonic()
            while True:
                try:
                    text = self._queue.get(timeout=0.1)
                except queue.Empty:
                    text = ""
                lost = self._take_dropped()
                if lost or text:
                    payload = lost + text
                    if log_file is not None:
                        try:
                            log_file.write(payload)
                        except Exception as exc:
                            self._write_console(f"[Logger] Log file write error: {exc}\n")
                            try:
                                log_file.close()
                            except Exception:
                                pass
                            log_file = None
                    self._write_console(payload)
                now = time.monotonic()
                if self._flush_requested.is_set() or now - last_flush >= self._flush_interval:
                    self._flush_requested.clear()
                    self._flush_outputs(log_file)
                    last_flush = now
                if self._stop.is_set() and self._queue.empty():
                    break
        finally:
            # close() stops producers before draining, so no accepted message
            # can arrive after the final flush.
            self._flush_outputs(log_file)
            if log_file is not None:
                try:
                    log_file.close()
                except Exception:
                    pass

    def _flush_outputs(self, log_file):
        for stream in (log_file, self._stdout):
            if stream is not None:
                try:
                    stream.flush()
                except Exception:
                    pass
