import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from calendar_grid import dated_headers, mark_runs, row_cells
import scraper


def header(*labels):
    return SimpleNamespace(width=600, extract_words=lambda: [
        dict(text=word, x0=12, top=i * 7) for i, word in enumerate(labels)
    ])


class TableTests(unittest.TestCase):
    @patch("calendar_grid.PDFPageAggregator.render_char")
    @patch("calendar_grid.PDFPageInterpreter")
    def test_italic_glyph_uses_text_origin(self, interpreter, _render_char):
        matrix = (0.75, 0, 0.256515, 0.75, 317.16, 741.72)
        char = dict(matrix=matrix, x0=316.50, upright=True)
        page = SimpleNamespace(page_obj=object(), chars=[char])

        def paint(_):
            device = interpreter.call_args.args[1]
            device.run = 7
            device.render_char(matrix, None, 10, 1, 0, 65)

        interpreter.return_value.process_page.side_effect = paint
        mark_runs(page)
        self.assertEqual(char["run"], 7)
        # A different row at the same x coordinate must still fail.
        char["matrix"] = (*matrix[:5], 730)
        with self.assertRaises(ValueError):
            mark_runs(page)
        char.update(matrix=matrix, upright=False)
        with self.assertRaises(ValueError):
            mark_runs(page)

    def test_wrapped_and_repeated_headers(self):
        page = header("DONNERSTA", "G", "JOI", "17.12", "LUNI", "21.12", "LUNI", "28.12")
        days = dated_headers(page, date(2026, 12, 14))
        self.assertEqual([dt.day for dt, _ in days], [17, 21, 28])

    def test_year_boundary(self):
        zones = dated_headers(header("MONTAG", "04.01"), date(2026, 12, 30))
        self.assertEqual(zones[0][0], date(2027, 1, 4))

    def test_conflicting_weekday(self):
        with self.assertRaises(ValueError):
            dated_headers(header("LUNI", "17.12"), date(2026, 12, 14))

    def cells(self, walls, labels):
        edges = [dict(orientation="v", x0=x, top=0, bottom=10) for x in walls]
        chars = [dict(run=i, text=ch, x0=start+j*3, x1=start+j*3+3, top=1, bottom=9)
                 for i, (start, text) in enumerate(labels) for j, ch in enumerate(text)]
        crop = SimpleNamespace(chars=chars, edges=edges, width=100)
        return row_cells(crop, [0, 20, 50, 80], 0, 10, scraper.cell_text_from_chars)[1:]

    def test_overlapping_teacher_suffix(self):
        self.assertEqual(self.cells([20, 50, 80], [(25, "InfLb1-DD"), (51, "Ger-He")]),
                         ["InfLb1-DD", "Ger-He"])

    def test_merged_activity(self):
        self.assertEqual(self.cells([20, 80], [(39, "Proiect")]), ["Proiect", "Proiect"])

    @patch.object(scraper, "KIND_TO_CLASSES", {"liceu": ["9A"]})
    @patch.object(scraper, "parse_pdf")
    def test_two_mondays(self, parse):
        dates = [date(2026, 12, 14), date(2026, 12, 21)]
        parse.return_value = {dt: ({"9A": [f"8:00-8:50 | Demo {dt.day}"]}, {}) for dt in dates}
        item = dict(url="demo", tmp="demo", week_key="S14", days={dt.isoformat() for dt in dates})
        out = scraper.build_feed({"liceu": [item]}, {"demo": "abc"}, dates[0])
        self.assertEqual(out["schedule"]["9A"]["Luni"], ["8:00-8:50 | Demo 14"])
        self.assertEqual(out["calendar"]["9A"]["2026-12-21"]["lessons"], ["8:00-8:50 | Demo 21"])
        item["days"].add("2026-12-22")
        with self.assertRaises(ValueError):
            scraper.build_feed({"liceu": [item]}, {"demo": "abc"}, dates[0])

    def test_revision_and_shared_groups(self):
        full = dict(days={"Mon", "Tue"}, score=[1])
        part = dict(days={"Tue"}, score=[2])
        self.assertEqual(scraper.choose_pdfs_for_kind([full, part]), [part, full])
        self.assertEqual(scraper.targeted_label("Demo-AA-9A,C; Lab-BB-9A,B,C,D", "9B"), "Lab-BB")

    def test_previous_week_never_replaces_next_week(self):
        old = {"calendar": {"9A": {"2026-12-21": {"lessons": ["demo"]}}}}
        out = {"calendar": {"9A": {"2026-12-14": {"lessons": []}}}}
        with self.assertRaises(ValueError):
            scraper.preserve_week(out, old, date(2026, 12, 14))

    def test_short_revision_keeps_prior_days(self):
        old = {"calendar": {"9A": {"2026-12-14": {"lessons": ["demo"]}}}}
        out = {"calendar": {"9A": {"2026-12-17": {"lessons": ["new"]}}}}
        scraper.preserve_week(out, old, date(2026, 12, 16))
        self.assertEqual(out["calendar"]["9A"]["2026-12-14"]["lessons"], ["demo"])

    def test_midweek_revision_preserves_both_prior_days(self):
        old = {"calendar": {"7A": {f"2026-12-{day}": {"lessons": ["old"]}
                                   for day in (11, 14, 15, 16)}}}
        out = {"calendar": {"7A": {"2026-12-16": {"lessons": ["new"]}}}}
        scraper.preserve_week(out, old, date(2026, 12, 15))
        days = out["calendar"]["7A"]
        self.assertEqual(set(days), {"2026-12-14", "2026-12-15", "2026-12-16"})
        self.assertEqual(days["2026-12-16"]["lessons"], ["new"])
