import unittest
from pathlib import Path

from src.schedule_lookup import parse_sections


class ScheduleLookupTests(unittest.TestCase):
    html = (Path(__file__).parent / "fixtures/acct_results.html").read_text()

    def test_section_numbers_and_meetings(self):
        timed, asynchronous = parse_sections(self.html, "2026 Fall Term", "ACCT", "BKL01", "Brooklyn College", "Undergraduate")
        self.assertEqual((timed.class_number, timed.section), ("41351", "EMW8-LEC Regular"))
        self.assertEqual(timed.catalog_number, "2001")
        self.assertEqual(timed.days_and_times, ["MoWe 8:00PM - 9:15PM"])
        self.assertEqual(asynchronous.days_and_times, ["TBA"])
        self.assertEqual(asynchronous.mode, "Online Asynchronous")

    def test_source_identifiers_survive_serialization(self):
        html = self.html.replace("41351", "041351").replace("2001", "02001W")
        row = parse_sections(html, "2026 Fall Term", "ACCT", "BKL01", "Brooklyn College", "Undergraduate")[0].model_dump()
        self.assertEqual(row["class_number"], "041351")
        self.assertEqual(row["catalog_number"], "02001W")

    def test_invalid_class_number(self):
        with self.assertRaisesRegex(ValueError, "class_number"):
            parse_sections(self.html.replace("41351", "TBA"), "2026 Fall Term", "ACCT", "BKL01", "Brooklyn College", "Undergraduate")

    def test_incomplete_or_wrong_term_results(self):
        with self.assertRaises(ValueError):
            parse_sections(self.html.replace("2 class section", "3 class section"), "2026 Fall Term", "ACCT", "BKL01", "Brooklyn College", "Undergraduate")
        with self.assertRaises(ValueError):
            parse_sections(self.html, "2027 Spring Term", "ACCT", "BKL01", "Brooklyn College", "Undergraduate")
