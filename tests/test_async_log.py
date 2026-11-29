import io
import pathlib
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from services.async_log import AsyncTeeLogger


class _BlockedFile:
    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()
        self.parts = []
        self.closed = False

    def write(self, text):
        self.entered.set()
        self.release.wait(5)
        self.parts.append(text)

    def flush(self):
        pass

    def close(self):
        self.closed = True


class AsyncTeeLoggerTests(unittest.TestCase):
    def test_normal_shutdown_preserves_unicode_and_final_message(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "app.log"
            console = io.StringIO()
            logger = AsyncTeeLogger(path, console)
            logger.write("Défaite → écran 🎮\n")
            logger.write("dernier message avant fermeture\n")
            self.assertTrue(logger.close())
            expected = "Défaite → écran 🎮\ndernier message avant fermeture\n"
            self.assertEqual(path.read_text(encoding="utf-8"), expected)
            self.assertEqual(console.getvalue(), expected)
            self.assertTrue(logger.closed)

    def test_slow_disk_never_blocks_producers_and_queue_is_bounded(self):
        blocked = _BlockedFile()
        with patch("services.async_log.open", return_value=blocked, create=True):
            logger = AsyncTeeLogger("unused.log", capacity=2, max_chars=32)
            try:
                logger.write("writer blocked\n")
                self.assertTrue(blocked.entered.wait(1))
                start = time.monotonic()
                for _ in range(2000):
                    logger.write("incoming message\n")
                logger.flush()
                elapsed = time.monotonic() - start
                self.assertLess(elapsed, 0.5)
                self.assertLessEqual(logger._queue.qsize(), 2)
                self.assertTrue(all(len(entry) <= 32 for entry in logger._queue.queue))
                start = time.monotonic()
                self.assertFalse(logger.close(timeout=0.01))
                self.assertLess(time.monotonic() - start, 0.5)
            finally:
                blocked.release.set()
                self.assertTrue(logger.close(timeout=2))
            output = "".join(blocked.parts)
            self.assertIn("[Logger]", output)
            self.assertIn("1998 write(s)", output)
            self.assertIn("writer blocked", output)
            self.assertTrue(blocked.closed)

    def test_slow_console_does_not_block_gui_write_or_flush(self):
        console = _BlockedFile()
        with tempfile.TemporaryDirectory() as folder:
            logger = AsyncTeeLogger(pathlib.Path(folder) / "app.log", console)
            try:
                logger.write("first\n")
                self.assertTrue(console.entered.wait(1))
                start = time.monotonic()
                logger.write("tail\n")
                logger.flush()
                self.assertLess(time.monotonic() - start, 0.5)
            finally:
                console.release.set()
                self.assertTrue(logger.close())
            self.assertEqual("".join(console.parts), "first\ntail\n")

    def test_legacy_console_escape_keeps_original_utf8_file(self):
        raw_console = io.BytesIO()
        console = io.TextIOWrapper(raw_console, encoding="cp1252")
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "app.log"
            logger = AsyncTeeLogger(path, console)
            text = "Résultat → victoire 🎮\n"
            logger.write(text)
            self.assertTrue(logger.close())
            self.assertEqual(path.read_text(encoding="utf-8"), text)
            encoded = raw_console.getvalue().decode("cp1252")
            self.assertIn("Résultat", encoded)
            self.assertIn("\\u2192", encoded)
            self.assertIn("\\U0001f3ae", encoded)
        console.detach()

    def test_concurrent_producers_preserve_all_accepted_messages(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "app.log"
            logger = AsyncTeeLogger(path, capacity=4096)
            expected = {f"worker {worker}: {n}" for worker in range(4) for n in range(100)}
            threads = [threading.Thread(target=lambda worker=worker: [
                logger.write(f"worker {worker}: {n}\n") for n in range(100)
            ]) for worker in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertTrue(logger.close())
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), len(expected))
            self.assertEqual(set(lines), expected)

    def test_oversized_message_is_bounded_and_loss_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "app.log"
            logger = AsyncTeeLogger(path, max_chars=16)
            self.assertEqual(logger.write("x" * 20000), 20000)
            self.assertTrue(logger.close())
            output = path.read_text(encoding="utf-8")
            self.assertIn("19984 character(s)", output)
            self.assertTrue(output.endswith("x" * 16))
            self.assertLess(len(output), 256)


if __name__ == "__main__":
    unittest.main()
