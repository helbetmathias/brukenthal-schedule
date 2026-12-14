import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import scraper


def part(days, score):
    return dict(days=set(days), score=[score], day_count=len(days))


class ScheduleTests(unittest.TestCase):
    def test_time_cleanup(self):
        self.assertTrue(scraper.is_time_slot("8:00 – 8:50"))
        self.assertEqual(scraper.normalize_time_text("8:00 – 8:50"), "8:00-8:50")

    def test_prefer_latest_complete_week(self):
        full = part(scraper.DAY_ORDER, 2)
        candidates = [part(scraper.DAY_ORDER, 1), full, part(["Luni"], 0)]
        self.assertEqual(scraper.choose_pdfs_for_kind(candidates), [full])

    def test_split_week_ignores_redundant_pdf(self):
        a = part(scraper.DAY_ORDER[:3], 1)
        b = part(scraper.DAY_ORDER[3:], 2)
        chosen = scraper.choose_pdfs_for_kind([a, b, part(["Luni"], 0)])
        self.assertCountEqual(chosen, [a, b])

    @patch.object(scraper, "notify_worker")
    @patch.object(scraper, "get_all_pdf_urls", return_value=[])
    def test_missing_source_preserves_last_file(self, discover, notify):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "timetable.json"
            output.write_bytes(b'{"schedule": {}}')
            with patch.object(scraper, "OUTPUT_FILE", output), self.assertRaises(ValueError):
                scraper.main()
            self.assertEqual(output.read_bytes(), b'{"schedule": {}}')
            notify.assert_not_called()

    @patch.object(scraper, "WORKER_AUTH_KEY", "synthetic")
    @patch.object(scraper.requests, "post")
    @patch("builtins.print")
    def test_worker_does_not_log_body_or_exception_details(self, log, post):
        post.return_value.status_code = 200
        post.return_value.text = "synthetic"
        scraper.notify_worker("test", "", {})
        post.side_effect = TimeoutError("synthetic")
        scraper.notify_worker("test", "", {})
        self.assertNotIn("synthetic", str(log.call_args_list))
