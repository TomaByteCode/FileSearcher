import os
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest
from unittest.mock import patch

from file_searcher import display_text, format_size, scan_files


class ScanFilesTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        nested = self.folder / "podsložka"
        nested.mkdir()
        (self.folder / "faktura 01.pdf").write_bytes(b"123")
        (nested / "FAKTURA 02.PDF").touch()
        (nested / "snímek_01.PNG").touch()
        (nested / "bez_přípony").touch()

    def scan(self, query="", extension="", stop=None, folder=None):
        messages = Queue()
        scan_files(str(folder or self.folder), query, extension, stop or Event(), messages)
        rows = []
        while True:
            kind, data = messages.get_nowait()
            if kind == "done":
                return rows, data
            rows.append(data)

    def test_recursive_case_insensitive_search_and_metadata(self):
        rows, (stopped, skipped, elapsed, error) = self.scan("FaKtUrA", ".PDF")
        self.assertCountEqual([row[0] for row in rows], ["faktura 01.pdf", "FAKTURA 02.PDF"])
        self.assertIn(("faktura 01.pdf", 3, ".pdf", str(self.folder / "faktura 01.pdf")), rows)
        self.assertTrue(all(os.path.isabs(row[3]) for row in rows))
        self.assertFalse(stopped)
        self.assertEqual(skipped, 0)
        self.assertGreaterEqual(elapsed, 0)
        self.assertEqual(error, "")

    def test_patterns_and_extension_filter(self):
        for query, extension, expected in (
            ("*.pdf", "", 2),
            ("SNÍMEK_??.png", "*.PNG", 1),
            ("", "png", 1),
            ("*.pdf", "png", 0),
            ("", "", 4),
        ):
            with self.subTest(query=query, extension=extension):
                self.assertEqual(len(self.scan(query, extension)[0]), expected)

    def test_reports_missing_root(self):
        rows, summary = self.scan(folder=self.folder / "neexistující")
        self.assertEqual(rows, [])
        self.assertTrue(summary[3])

    def test_skips_unreadable_subfolder_and_continues(self):
        real_scandir = os.scandir

        def scandir(path):
            if Path(path).name == "podsložka":
                raise PermissionError(13, "Přístup odepřen")
            return real_scandir(path)

        with patch("file_searcher.os.scandir", side_effect=scandir):
            rows, summary = self.scan()
        self.assertEqual([row[0] for row in rows], ["faktura 01.pdf"])
        self.assertEqual(summary[1], 1)
        self.assertEqual(summary[3], "")

    def test_cancellation_with_full_queue_keeps_partial_results(self):
        messages = Queue(maxsize=1)
        stop = Event()
        worker = Thread(target=scan_files, args=(str(self.folder), "", "", stop, messages),
                        daemon=True)
        worker.start()
        self.assertEqual(messages.get(timeout=2)[0], "file")
        stop.set()
        kind, data = messages.get(timeout=2)
        if kind == "file":
            kind, data = messages.get(timeout=2)
        self.assertEqual(kind, "done")
        self.assertTrue(data[0])
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())

    def test_display_size_and_non_utf8_filename(self):
        self.assertEqual(format_size(0), "0 B")
        self.assertEqual(format_size(1536), "1,5 KiB")
        self.assertEqual(display_text("soubor\udcff.txt"), "soubor?.txt")


if __name__ == "__main__":
    unittest.main()
