import io
import json
import os
import plistlib
import subprocess
import sys
from argparse import Namespace
from contextlib import redirect_stdout
from datetime import datetime, timezone
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from src.main import app
from src.refresh_lock import refresh_lock
from src.schedule_lookup import main as lookup, refresh
from src.storage import database, snapshots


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
        with patch("src.schedule_lookup.get_results", return_value=(code, name, "Philosophy", html)), patch.object(sys, "argv", args):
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

    def test_enrollment_filters_and_legacy_snapshot(self):
        fixture = (Path(__file__).parent / "fixtures/qns01_phil.html").read_text()
        marker = '<td data-label="DaysAndTimes">'
        html = fixture.replace(marker, '<td data-label="Status"><img alt="Open"></td>' + marker, 1)
        position = html.rindex(marker)
        html = html[:position] + '<td data-label="Status"><img alt="Closed"></td>' + html[position:]
        self.import_college("QNS01", "Queens College", html)
        filters = dict(mode="online asynchronous", status="open", career="undergraduate")
        self.assertEqual([r["class_number"] for r in self.sections(**filters)], ["28511"])
        self.assertEqual(self.sections(**{**filters, "mode": "In Person"}), [])
        self.assertEqual(self.sections(**{**filters, "career": "Graduate"}), [])
        self.assertEqual(self.sections(status="closed")[0]["class_number"], "29145")

        # Snapshots created before enrollment collection have no status key.
        legacy = self.sections()
        for row in legacy:
            del row["status"]
        with database().begin() as connection:
            connection.execute(snapshots.update().values(sections=legacy))
        self.assertEqual([r["status"] for r in self.sections()], [None, None])
        self.assertEqual(self.sections(**filters), [])

    def test_title_and_exact_catalog_number(self):
        fixture = (Path(__file__).parent / "fixtures/qns01_phil.html").read_text()
        open_row = fixture.replace("</tr>", '<td data-label="Status"><img alt="Open"></td></tr>', 1)
        self.import_college("QNS01", "Queens College", open_row)
        for number in ("1010", "0101W"):
            other = fixture.replace("101", number)
            self.import_college("TEST" + number, "Test College", other.replace("Queens College", "Test College"))

        self.assertEqual(len(self.sections(q="tRoDuCtIoN")), 6)
        self.assertEqual(len(self.sections(q="philosophy", institution="QNS01")), 2)
        self.assertEqual(self.sections(q="astronomy"), [])
        exact = self.sections(catalog_number="101")
        self.assertEqual([r["institution"] for r in exact], ["QNS01", "QNS01"])
        self.assertEqual(len(self.sections(catalog_number="0101W")), 2)
        self.assertEqual(self.sections(catalog_number="101W"), [])
        matches = self.sections(subject="PHIL", q="INTRO", catalog_number="101", status="open")
        self.assertEqual([r["class_number"] for r in matches], ["28511"])

    def test_batch_keeps_failures_and_publishes_verified_empty_coverage(self):
        name = "Brooklyn College"
        code = "BKL01"
        fixture = (Path(__file__).parent / "fixtures/bkl01_phil.html").read_text()
        self.import_college(code, name, fixture)
        previous_phil = self.client.get("/v1/coverage", params={"subject": "PHIL"}).json()
        previous_sections = self.sections(subject="PHIL")
        form = BeautifulSoup("""
          <select name="subject_name"><option value="PHIL">Philosophy</option>
          <option value="ART">Art</option><option value="MATH">Mathematics</option></select>
          <select name="courseCareer"><option value="UGRD">Undergraduate</option></select>
        """, "html.parser")
        empty = f"""
          <div class="display-error">The search returns no results that match the criteria specified.</div>
          <div class="shadowbox"><p>{name} | {self.term}</p></div>
          <select name="subject_name"><option value="ART" selected>Art</option></select>
          <select name="courseCareer"><option selected>Undergraduate</option></select>
        """
        args = Namespace(institution=name, term=self.term, career="Undergraduate", discover=False, subject=None)
        responses = [(code, name, "Philosophy", "<title>Session expired</title>"),
                     (code, name, "Art", empty),
                     (code, name, "Mathematics", fixture.replace("PHIL", "MATH"))]
        with patch("src.schedule_lookup.subject_form", return_value=(code, name, "", form)), \
             patch("src.schedule_lookup.get_results", side_effect=responses), patch("src.schedule_lookup.time.sleep"):
            report = refresh(None, args)
        self.assertEqual([r["status"] for r in report["results"]], ["failed", "empty", "imported"])
        self.assertEqual(report["status"], "partial_failure")
        self.assertEqual(report["subject_counts"], {"imported": 1, "empty": 1, "failed": 1})
        self.assertEqual(self.sections(subject="PHIL"), previous_sections)
        self.assertEqual(self.client.get("/v1/coverage", params={"subject": "PHIL"}).json(), previous_phil)
        rows = self.client.get("/v1/coverage", params={"institution": "bkl01", "term": self.term,
                                                      "career": "Undergraduate"}).json()
        self.assertEqual({r["subject"]: r["section_count"] for r in rows}, {"ART": 0, "MATH": 2, "PHIL": 2})
        self.assertTrue(all(r["imported_at"].endswith("Z") for r in rows))
        self.assertEqual(self.client.get("/v1/coverage", params={"subject": "BIO"}).json(), [])

    def test_overlapping_refresh_skips_then_releases(self):
        form = BeautifulSoup("""
          <select name="subject_name"><option value="ART">Art</option></select>
          <select name="courseCareer"><option value="UGRD">Undergraduate</option></select>
        """, "html.parser")
        args = Namespace(institution="Brooklyn College", term=self.term, career="Undergraduate",
                         discover=False, subject=None)
        with patch("src.schedule_lookup.subject_form", return_value=("BKL01", args.institution, "", form)), \
             patch("src.schedule_lookup.import_subjects", return_value=[]) as importer:
            with refresh_lock("BKL01", self.term) as acquired:
                self.assertTrue(acquired)
                self.assertEqual(refresh(None, args)["status"], "skipped_overlap")
                importer.assert_not_called()
            self.assertEqual(refresh(None, args)["status"], "success")
            importer.assert_called_once()

    def test_scheduled_cycle_refreshes_two_colleges_and_continues_after_failure(self):
        # Run the exact arguments launchd would pass, against local schedule results.
        root = Path(__file__).resolve().parents[1]
        other_term = "2027 Spring Term"
        generated = subprocess.check_output([
            sys.executable, str(root / "scripts/refresh_launch_agent.py"),
            "--institution", "BKL01", "--term", self.term,
            "--also-refresh", "MHC01", other_term, "Graduate",
        ])
        command = plistlib.loads(generated)["ProgramArguments"]
        self.assertEqual(command[:3], [sys.executable, "-m", "src.schedule_lookup"])
        brooklyn = (root / "tests/fixtures/bkl01_phil.html").read_text()
        macaulay = brooklyn.replace("Brooklyn College", "Macaulay Honors College").replace(
            self.term, other_term).replace("PHIL", "MAHC")
        colleges = {
            "BKL01": ("Brooklyn College", "PHIL", "Undergraduate"),
            "MHC01": ("Macaulay Honors College", "MAHC", "Graduate"),
        }
        pages = {"BKL01": brooklyn, "MHC01": macaulay}

        def discover(client, term, institution):
            name, subject, career = colleges[institution]
            form = BeautifulSoup(f"""
                <select name="subject_name"><option value="{subject}">{subject}</option></select>
                <select name="courseCareer"><option value="career">{career}</option></select>
            """, "html.parser")
            return institution, name, "", form

        def results(client, term, subject, institution, career):
            return institution, colleges[institution][0], subject, pages[institution]

        def cycle():
            with redirect_stdout(io.StringIO()) as output:
                exit_code = 0
                try:
                    lookup()
                except SystemExit as exc:
                    exit_code = exc.code
            reports = [json.loads(line) for line in output.getvalue().splitlines()]
            self.assertEqual([(r["institution"], r["term"], r["career"]) for r in reports],
                             [("BKL01", self.term, "Undergraduate"), ("MHC01", other_term, "Graduate")])
            return exit_code, [r["status"] for r in reports]

        def coverage():
            rows = self.client.get("/v1/coverage").json()
            return {row["institution"]: row["imported_at"] for row in rows}

        self.enterContext(patch.object(sys, "argv", command[2:]))
        self.enterContext(patch("src.schedule_lookup.subject_form", side_effect=discover))
        self.enterContext(patch("src.schedule_lookup.get_results", side_effect=results))
        self.enterContext(patch("src.schedule_lookup.time.sleep"))
        clock = self.enterContext(patch("src.storage.datetime", wraps=datetime))
        clock.now.return_value = datetime(2026, 11, 28, tzinfo=timezone.utc)
        self.assertEqual(cycle(), (0, ["success", "success"]))
        first = coverage()

        clock.now.return_value = datetime(2026, 11, 29, tzinfo=timezone.utc)
        self.assertEqual(cycle(), (0, ["success", "success"]))
        second = coverage()
        for institution in colleges:
            self.assertGreater(second[institution], first[institution])
        saved_sections = self.sections(institution="BKL01")
        self.assertEqual(len(saved_sections), 2)

        pages["BKL01"] = "<title>Session expired</title>"
        clock.now.return_value = datetime(2026, 11, 30, tzinfo=timezone.utc)
        self.assertEqual(cycle(), (1, ["failed", "success"]))
        third = coverage()
        self.assertEqual(third["BKL01"], second["BKL01"])
        self.assertEqual(self.sections(institution="BKL01"), saved_sections)
        self.assertGreater(third["MHC01"], second["MHC01"])

    def test_discovery_failure_is_reported(self):
        args = Namespace(institution="MHC01", term=self.term, career="Undergraduate",
                         discover=False, subject=None)
        with patch("src.schedule_lookup.subject_form", side_effect=ValueError("Unavailable term")):
            report = refresh(None, args)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["subject_counts"], {"imported": 0, "empty": 0, "failed": 0})
        self.assertEqual(report["error"], "Unavailable term")
        self.assertLessEqual(report["started_at"], report["finished_at"])
