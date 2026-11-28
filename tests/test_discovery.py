from argparse import Namespace
from unittest import TestCase
from urllib.parse import parse_qs

import httpx

from src.schedule_lookup import run


class DiscoveryTests(TestCase):
    def test_list_and_resolve_college_name_and_dynamic_choices(self):
        def serve(request):
            if request.method == "GET":
                return httpx.Response(200, text="""
                  <form name="searchform" action="next"><input name="inst_selection" id="q" value="QNS01">
                  <label for="q">Queens College</label><select name="term_value">
                  <option value=""></option><option value="1269">2026 Fall Term</option></select></form>""")
            data = parse_qs(request.content.decode())
            self.assertEqual(data["inst_selection"], ["QNS01"])
            self.assertEqual(data["term_value"], ["1269"])
            return httpx.Response(200, text="""
              <form name="class_search_form" action="search"><select name="subject_name">
              <option value="PHIL">Philosophy</option></select><select name="courseCareer">
              <option value="UGRD">Undergraduate</option></select></form>""")

        args = Namespace(discover=True, subject=None, term=None, institution="queens college")
        with httpx.Client(transport=httpx.MockTransport(serve)) as client:
            self.assertEqual(run(client, args), {"institutions": {"QNS01": "Queens College"},
                                                 "terms": {"1269": "2026 Fall Term"}})
            args.term = "2026 Fall Term"
            choices = run(client, args)
        self.assertEqual(choices["institution"], "QNS01")
        self.assertEqual(choices["subjects"], {"PHIL": "Philosophy"})
        self.assertEqual(choices["careers"], {"UGRD": "Undergraduate"})
