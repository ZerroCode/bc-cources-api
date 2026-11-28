import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.main import app
from src.schedule_lookup import main as lookup
from src.storage import database


class StoredSectionTests(unittest.TestCase):
    term = "2026 Fall Term"

    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"DATABASE_URL": f"sqlite:///{directory}/test.sqlite3"}))
        database.cache_clear()
        self.addCleanup(database.cache_clear)
        self.addCleanup(database().dispose)
        self.client = self.enterContext(TestClient(app))

    def import_college(self, code, name, html):
        args = ["lookup", "--institution", code, "--term", self.term, "--subject", "PHIL", "--save"]
        with patch("src.schedule_lookup.get_results", return_value=(name, html)), patch.object(sys, "argv", args):
            with patch("sys.stdout", new_callable=io.StringIO), patch("sys.stderr", new_callable=io.StringIO):
                lookup()

    def sections(self, **filters):
        response = self.client.get("/v1/sections", params=filters)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_independent_imports_refresh_and_filters(self):
        fixtures = Path(__file__).parent / "fixtures"
        brooklyn = (fixtures / "bkl01_phil.html").read_text()
        queens = (fixtures / "qns01_phil.html").read_text()
        self.assertEqual(self.sections(), [])
        self.import_college("BKL01", "Brooklyn College", brooklyn)
        self.import_college("QNS01", "Queens College", queens)
        self.import_college("BKL01", "Brooklyn College", brooklyn.replace("Online Synchronous", "In Person"))
        rows = self.sections(term=self.term, subject="phil")
        self.assertEqual([row["institution"] for row in rows], ["BKL01", "BKL01", "QNS01", "QNS01"])
        self.assertEqual(rows[0]["mode"], "In Person")
        self.assertEqual(self.sections(institution="qns01"), rows[2:])
        self.assertEqual(self.sections(term="2027 Spring Term"), [])
        self.assertEqual(self.sections(subject="MATH"), [])
        with self.assertRaises(SystemExit):
            self.import_college("QNS01", "Queens College", brooklyn)
        self.assertEqual(self.sections(), rows)
