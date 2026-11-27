import unittest

from fastapi.testclient import TestClient

from src.main import app


class CourseApiTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def test_discover_and_retrieve_course_with_both_meeting_patterns(self):
        listing = self.client.get("/v1/courses", params={"subject": "acct"})
        self.assertEqual(listing.status_code, 200)
        course_id = listing.json()[0]["id"]
        response = self.client.get(f"/v1/courses/{course_id}")
        self.assertEqual(response.status_code, 200)
        course = response.json()
        self.assertEqual(course["catalog_number"], "2001")
        sections = {section["class_number"]: section for section in course["sections"]}
        self.assertEqual(sections["46916"]["meetings"], [
            {"days": ["Mon", "Wed"], "start": "14:15", "end": "15:30"}
        ])
        self.assertEqual(sections["7325"]["meetings"], [])

    def test_unknown_subject(self):
        response = self.client.get("/v1/courses", params={"subject": "unknown"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_unknown_course(self):
        response = self.client.get("/v1/courses/unknown")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Course not found"})
